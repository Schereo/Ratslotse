#!/usr/bin/env python3
"""Replay a council session transcript through the live fact-check pipeline.

    python eval/run_live_claims.py data/transkripte/rat-2026-11-30-4712.txt --dry
    python eval/run_live_claims.py data/transkripte/rat-2026-11-30-4712.txt --from 19:44 --to 20:05 --limit 20

Builds all agenda item briefs once upfront, aligns transcript windows with the
stored ``council_live_events`` (running item and speaker), filters windows via
``claim_check.is_candidate`` (and optionally ``claim_check.gate``), checks
claims per window in parallel, evaluates results against
``eval/cases_live_claims.json``, and writes ``claims.jsonl``, ``bericht.md``
and ``summary.json`` outside the repository (default
``~/.cache/ratslotse/live-claims/``).
"""
from __future__ import annotations

import argparse
import collections
import contextlib
import json
import math
import os
import re
import sqlite3
import sys
import tempfile
import time
from concurrent.futures import ThreadPoolExecutor
from datetime import datetime
from pathlib import Path
from typing import Any

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from dotenv import load_dotenv  # noqa: E402

load_dotenv(ROOT / ".env")

from council import claim_check, item_brief, live_claims, live_floor, livetracker  # noqa: E402
from council.store import CouncilStore  # noqa: E402
from kern import llm  # noqa: E402

CASES_FILE = ROOT / "eval" / "cases_live_claims.json"
PLANTED_CASES_FILE = ROOT / "eval" / "cases_live_planted.json"
DETECTION_CASES_FILE = ROOT / "eval" / "cases_live_detection.json"
CONFIRM_CASES_FILE = ROOT / "eval" / "cases_live_confirm.json"
#: A gap between two utterances after which the live path hands over what is waiting.
PAUSE_SECONDS = 20
GATE_MEASURE_THRESHOLDS: tuple[float, ...] = (0.1, 0.3, 0.5, 0.7)
VERDICT_ORDER: tuple[str, ...] = ("matches", "partly", "differs", "not_found")
SUBSTANTIVE_VERDICTS: frozenset[str] = frozenset({"matches", "partly", "differs"})

_HEADER_RE = re.compile(
    r"^#\s*Ratssitzung\s+(?P<ksinr>\d+)\s+am\s+(?P<date>\d{4}-\d{2}-\d{2}),\s*"
    r"Mitschnitt\s+ab\s+(?P<start>\d{1,2}:\d{2}:\d{2})"
)
_LINE_RE = re.compile(r"^\[(?P<clock>\d{1,2}:\d{2}:\d{2})\]\s*(?P<text>.*)$")

_VERDICT_LABEL = {
    "matches": "Bestätigt",
    "partly": "Teilweise bestätigt",
    "differs": "Weicht ab",
    "not_found": "Nicht belegt",
}
_SCOPE_LABEL = {
    "item": None,
    "sibling": "Nachbarpunkt",
    "referenced": "Verweis",
    "predecessor": "Vorjahr",
}
_SCOPE_SHORT = {
    "item": "item",
    "sibling": "sib",
    "referenced": "ref",
    "predecessor": "pred",
}
CHECK_WORKERS = 4


def parse_clock(value: str) -> int:
    """Parse ``HH:MM`` or ``HH:MM:SS`` into seconds since midnight."""
    parts = value.strip().split(":")
    if len(parts) == 2:
        h, m, s = int(parts[0]), int(parts[1]), 0
    elif len(parts) == 3:
        h, m, s = int(parts[0]), int(parts[1]), int(parts[2])
    else:
        raise ValueError(f"Invalid clock time: {value!r} (expected HH:MM or HH:MM:SS)")
    return h * 3600 + m * 60 + s


def parse_transcript(path: Path) -> tuple[dict[str, Any], list[dict[str, Any]]]:
    """Parse transcript header metadata and timestamped lines."""
    raw_lines = path.read_text(encoding="utf-8").splitlines()
    if not raw_lines:
        raise ValueError(f"Transcript file is empty: {path}")
    m = _HEADER_RE.match(raw_lines[0].strip())
    if not m:
        raise ValueError(f"Unrecognised transcript header in {path}: {raw_lines[0]!r}")
    start_s = parse_clock(m.group("start"))
    meta = {
        "ksinr": int(m.group("ksinr")),
        "session_date": m.group("date"),
        "start_clock": m.group("start"),
        "start_seconds": start_s,
    }
    entries: list[dict[str, Any]] = []
    for raw in raw_lines[1:]:
        lm = _LINE_RE.match(raw)
        if not lm:
            continue
        text = lm.group("text").strip()
        if not text:
            continue
        clock_str = lm.group("clock")
        clock_s = parse_clock(clock_str)
        if clock_s < start_s:
            clock_s += 86400
        entries.append({
            "clock": clock_str,
            "clock_s": clock_s,
            "at_seconds": clock_s - start_s,
            "text": text,
        })
    return meta, entries


def _window_ends(entries: list[dict[str, Any]], window_seconds: int) -> list[int]:
    """Where each window ends: after ``window_seconds``, or with 0 as the live path cuts them."""
    n = len(entries)
    ends: list[int] = []
    if window_seconds <= 0:
        cutter = live_floor.SentenceWindows()
        for i, e in enumerate(entries):
            passage = live_floor.Passage(float(e["at_seconds"]), e["text"])
            paused = i + 1 < n and entries[i + 1]["at_seconds"] - e["at_seconds"] >= PAUSE_SECONDS
            if cutter.add(passage) or (paused and cutter.flush(e["at_seconds"] + 1)) or i + 1 == n:
                ends.append(i + 1)
        return ends
    i = 0
    while i < n:
        start_t = entries[i]["at_seconds"]
        i += 1
        while i < n and entries[i]["at_seconds"] - start_t < window_seconds:
            i += 1
        ends.append(i)
    return ends


def build_windows(entries: list[dict[str, Any]], window_seconds: int) -> list[dict[str, Any]]:
    """Group consecutive transcript lines into windows (see ``_window_ends``)."""
    windows: list[dict[str, Any]] = []
    i = 0
    for j in _window_ends(entries, window_seconds):
        chunk = entries[i:j]
        ctx = entries[max(0, i - live_claims.CONTEXT_UTTERANCES):i]
        windows.append({
            "clock": chunk[0]["clock"],
            "clock_s": chunk[0]["clock_s"],
            "t_from": chunk[0]["at_seconds"],
            "t_to": chunk[-1]["at_seconds"],
            "text": "\n".join(e["text"] for e in chunk),
            "context_before": "\n".join(e["text"] for e in ctx),
            "segments": [(float(e["at_seconds"]), e["text"]) for e in chunk],
        })
        i = j
    return windows


def _after_midnight(clock_s: int | None, start_s: int) -> int | None:
    """A time long before the recording began belongs to the next day. "18:24" for a
    recording from 18:24:03 does not: that run silently checked nothing."""
    return clock_s + 86400 if clock_s is not None and clock_s < start_s - 12 * 3600 else clock_s


def item_at(events: list[dict[str, Any]], t: int) -> str | None:
    """The agenda item running at second ``t`` since recording start."""
    tops = [e for e in events if e.get("kind") == "top" and int(e.get("at_seconds") or 0) <= t]
    return livetracker.norm_top(tops[-1].get("item_number")) if tops else None


def _norm_ws(text: str | None) -> str:
    return " ".join((text or "").lower().split())


def load_cases(path: Path = CASES_FILE) -> list[dict[str, Any]]:
    if not path.is_file():
        return []
    data = json.loads(path.read_text(encoding="utf-8"))
    raw = data.get("cases") if isinstance(data, dict) else []
    return [c for c in raw if isinstance(c, dict)] if isinstance(raw, list) else []


def evaluate_cases(
    ksinr: int,
    rows: list[dict[str, Any]],
    cases: list[dict[str, Any]],
) -> dict[str, Any]:
    """Match checked claims against hand-checked gold cases for ``ksinr``.

    Annotates each row in-place with ``gold_truth`` (``true | false | open | None``)
    and returns evaluation metrics.
    """
    session_cases = [c for c in cases if int(c.get("ksinr") or 0) == int(ksinr)]
    norm_needles = [_norm_ws(c.get("quote_contains")) for c in session_cases]

    matched_case_indices: set[int] = set()
    matched_true_indices: set[int] = set()
    confirmed_true_indices: set[int] = set()
    false_corrections: list[dict[str, Any]] = []
    wrong_confirmations: list[dict[str, Any]] = []
    unlabelled: list[dict[str, Any]] = []

    for row in rows:
        quote_norm = _norm_ws(row.get("quote"))
        hit_idx: int | None = None
        for idx, needle in enumerate(norm_needles):
            if needle and needle in quote_norm:
                hit_idx = idx
                break
        if hit_idx is None:
            row["gold_truth"] = None
            unlabelled.append({
                "clock": row.get("clock"),
                "item": row.get("item"),
                "verdict": row.get("verdict"),
                "quote": row.get("quote"),
                "statement": row.get("statement"),
            })
            continue

        case = session_cases[hit_idx]
        truth = str(case.get("truth") or "").strip().lower()
        row["gold_truth"] = truth
        matched_case_indices.add(hit_idx)
        verdict = row.get("verdict")

        if truth == "true":
            matched_true_indices.add(hit_idx)
            if verdict in ("matches", "partly"):
                confirmed_true_indices.add(hit_idx)
        if verdict == "differs" and truth != "false":
            false_corrections.append({
                "clock": row.get("clock"),
                "item": row.get("item"),
                "truth": truth,
                "quote_contains": case.get("quote_contains"),
                "quote": row.get("quote"),
                "statement": row.get("statement"),
                "note": row.get("note"),
            })
        if verdict == "matches" and truth in ("false", "open"):
            wrong_confirmations.append({
                "clock": row.get("clock"),
                "item": row.get("item"),
                "truth": truth,
                "quote_contains": case.get("quote_contains"),
                "quote": row.get("quote"),
                "statement": row.get("statement"),
                "note": row.get("note"),
            })

    missed = [
        {"quote_contains": c.get("quote_contains"), "truth": c.get("truth")}
        for idx, c in enumerate(session_cases)
        if idx not in matched_case_indices
    ]

    return {
        "session_cases": len(session_cases),
        "false_corrections": false_corrections,
        "confirmed_true": {
            "confirmed": len(confirmed_true_indices),
            "matched_true": len(matched_true_indices),
            "total_true": sum(1 for c in session_cases if str(c.get("truth") or "").lower() == "true"),
        },
        "wrong_confirmations": wrong_confirmations,
        "missed": missed,
        "unlabelled": unlabelled,
    }


def load_falsify_cases(path: Path, ksinr: int) -> tuple[dict[str, Any], list[dict[str, Any]]]:
    """Load falsification substitutions for ``ksinr`` from a JSON file."""
    data = json.loads(path.read_text(encoding="utf-8"))
    raw = data.get("cases") if isinstance(data, dict) else data
    if not isinstance(raw, list):
        raise ValueError(f"Invalid falsify file {path}: expected list of cases")
    cases = [
        c for c in raw
        if isinstance(c, dict) and int(c.get("ksinr") or 0) == int(ksinr)
    ]
    if not cases:
        raise ValueError(f"No falsify cases for ksinr {ksinr} in {path}")
    meta = data if isinstance(data, dict) else {}
    return meta, cases


def apply_falsifications(
    entries: list[dict[str, Any]],
    cases: list[dict[str, Any]],
    *,
    from_s: int | None,
    to_s: int | None,
) -> tuple[list[dict[str, Any]], list[dict[str, Any]]]:
    """Replace each case's ``find`` with ``replace`` inside ``[from_s, to_s]``.

    Raises ``ValueError`` if any ``find`` does not occur **exactly once** within
    the selected stretch. Returns ``(modified_entries, applied_log)``.
    """
    out = [dict(e) for e in entries]
    stretch_indices = [
        idx for idx, e in enumerate(out)
        if (from_s is None or e["clock_s"] >= from_s)
        and (to_s is None or e["clock_s"] <= to_s)
    ]
    applied: list[dict[str, Any]] = []
    for case in cases:
        find = str(case.get("find") or "")
        replace = str(case.get("replace") or "")
        if not find:
            raise ValueError(f"Empty `find` in falsify case: {case!r}")
        hits: list[int] = []
        total = 0
        for idx in stretch_indices:
            c = out[idx]["text"].count(find)
            if c:
                total += c
                hits.append(idx)
        if total != 1:
            raise ValueError(
                f"Falsify needle {find!r} occurred {total} times in selected stretch "
                f"(expected exactly 1)"
            )
        target_idx = hits[0]
        out[target_idx]["text"] = out[target_idx]["text"].replace(find, replace, 1)
        applied.append({
            "clock": out[target_idx]["clock"],
            "find": find,
            "replace": replace,
            "correct": str(case.get("correct") or ""),
        })
    return out, applied


def evaluate_falsified(
    rows: list[dict[str, Any]],
    cases: list[dict[str, Any]],
) -> dict[str, Any]:
    """Score replay results against falsified transcript substitutions.

    Counts ``falsified_differs`` (cases whose ``replace`` appears in a claim
    quote that ended as ``differs``) and lists every ``differs`` on anything
    that was NOT falsified.
    """
    norm_replaces = [_norm_ws(c.get("replace")) for c in cases]
    caught_indices: set[int] = set()
    seen_verdicts: dict[int, list[str]] = collections.defaultdict(list)
    unexpected_differs: list[dict[str, Any]] = []

    for row in rows:
        quote_norm = _norm_ws(row.get("quote"))
        verdict = str(row.get("verdict") or "")
        matched_indices = [
            i for i, needle in enumerate(norm_replaces)
            if needle and needle in quote_norm
        ]
        for idx in matched_indices:
            seen_verdicts[idx].append(verdict)
            if verdict == "differs":
                caught_indices.add(idx)
        if verdict == "differs" and not matched_indices:
            unexpected_differs.append({
                "clock": row.get("clock"),
                "item": row.get("item"),
                "quote": row.get("quote"),
                "statement": row.get("statement"),
                "note": row.get("note"),
            })

    missed = [
        {
            "find": c.get("find"),
            "replace": c.get("replace"),
            "correct": c.get("correct"),
            "verdicts": seen_verdicts.get(i, []),
        }
        for i, c in enumerate(cases)
        if i not in caught_indices
    ]
    return {
        "total": len(cases),
        "falsified_differs": len(caught_indices),
        "unexpected_differs": unexpected_differs,
        "missed": missed,
    }


def _print_falsified_summary(falsified: dict[str, Any]) -> None:
    print(
        f"Falsified ({falsified['total']} substitutions): "
        f"falsified_differs={falsified['falsified_differs']}/{falsified['total']}, "
        f"unexpected_differs={len(falsified['unexpected_differs'])}"
    )
    for ud in falsified["unexpected_differs"]:
        print(
            f"  UNEXPECTED DIFFERS [{ud['clock']} TOP {ud['item']}]: "
            f"{ud['statement']} — „{ud['quote']}“"
        )
    for ms in falsified["missed"]:
        v_str = ", ".join(ms["verdicts"]) if ms["verdicts"] else "not detected"
        print(
            f"  MISSED FALSIFIED: {ms['find']!r} → {ms['replace']!r} "
            f"(correct {ms['correct']}; seen: {v_str})"
        )


def _percentile(values: list[int], p: float) -> float | None:
    if not values:
        return None
    ordered = sorted(values)
    idx = (len(ordered) - 1) * p
    lo = math.floor(idx)
    hi = math.ceil(idx)
    if lo == hi:
        return float(ordered[lo])
    return round(ordered[lo] + (ordered[hi] - ordered[lo]) * (idx - lo), 1)


def _latency_by_verdict(rows: list[dict[str, Any]]) -> dict[str, dict[str, Any]]:
    out: dict[str, dict[str, Any]] = {}
    for verdict in VERDICT_ORDER:
        subset = [r for r in rows if r.get("verdict") == verdict]
        if not subset:
            continue
        check_vals = [int(r["check_ms"]) for r in subset if int(r.get("check_ms") or 0) > 0]
        verdict_vals = [int(r["verdict_ms"]) for r in subset]
        out[verdict] = {
            "count": len(subset),
            "check_ms": {
                "p50": _percentile(check_vals, 0.5),
                "p90": _percentile(check_vals, 0.9),
            },
            "verdict_ms": {
                "p50": _percentile(verdict_vals, 0.5),
                "p90": _percentile(verdict_vals, 0.9),
            },
        }
    return out


def _gate_summary(
    mode: str,
    model: str,
    threshold: float,
    records: list[dict[str, Any]],
    latencies: list[int],
    skipped: int,
    gate_cost_usd: float,
    total_cost_usd: float,
) -> dict[str, Any]:
    failures = sum(1 for r in records if r["score"] is None)
    cost_share = round(gate_cost_usd / total_cost_usd, 4) if total_cost_usd > 0 else None
    out: dict[str, Any] = {
        "mode": mode,
        "model": model,
        "threshold": threshold,
        "calls": len(records),
        "failures": failures,
        "skipped": skipped,
        "latency_ms": {
            "p50": _percentile(latencies, 0.5),
            "p90": _percentile(latencies, 0.9),
        },
        "cost_usd": round(gate_cost_usd, 6),
        "cost_share": cost_share,
    }
    if mode == "measure":
        thresholds: dict[str, dict[str, int]] = {}
        for th in GATE_MEASURE_THRESHOLDS:
            dropped = [r for r in records if r["score"] is not None and r["score"] < th]
            thresholds[f"{th:.1f}"] = {
                "dropped_windows": len(dropped),
                "dropped_with_claim": sum(1 for r in dropped if r["claims"] > 0),
                "dropped_substantive_claims": sum(r["substantive"] for r in dropped),
            }
        out["thresholds"] = thresholds
    return out


def _md_cell(text: str | None) -> str:
    return " ".join((text or "").split()).replace("|", "\\|")


def render_report(meta: dict[str, Any], summary: dict[str, Any], rows: list[dict[str, Any]]) -> str:
    """Render the German Markdown review report."""
    verdicts = summary["verdicts"]
    ev = summary.get("eval") or {}
    ct = ev.get("confirmed_true") or {}
    false_corrs = ev.get("false_corrections") or []
    wrong_confs = ev.get("wrong_confirmations") or []
    missed = ev.get("missed") or []
    unlabelled = ev.get("unlabelled") or []
    lat_by_verdict = summary.get("latency_by_verdict") or {}
    gate_info = summary.get("gate") or {}

    lines = [
        f"# Live-Faktencheck – Ratssitzung {meta['ksinr']} ({meta['session_date']})",
        "",
        f"- Transkript: `{summary['transcript']}`",
        f"- Modelle: Detect `{summary['detect_model']}`, "
        f"Check `{summary['check_model']}` (effort=`{summary.get('check_effort')}`), "
        f"Confirm `{summary['confirm_model']}` (effort=`{summary.get('confirm_effort')}`)"
        + (f", Gate `{gate_info.get('model')}` ({gate_info.get('mode')})" if gate_info.get("mode") != "off" else ""),
        f"- Fenster: {summary['windows']} (mit TOP: {summary['windows_with_item']}, "
        f"Kandidaten: {summary['candidates']}, Detect-Aufrufe: {summary['detect_calls']})",
        f"- Geprüfte Behauptungen: {summary['claims']} "
        f"(Bestätigt: {verdicts.get('matches', 0)}, "
        f"Teilweise bestätigt: {verdicts.get('partly', 0)}, "
        f"Weicht ab: {verdicts.get('differs', 0)}, "
        f"Nicht belegt: {verdicts.get('not_found', 0)})",
        f"- Schutzregeln (Guards): {json.dumps(summary['guards'], ensure_ascii=False)}",
        f"- Latenz Detect (ms): p50={summary['detect_latency_ms']['p50']}, "
        f"p90={summary['detect_latency_ms']['p90']}",
        f"- Latenz Check (ms): p50={summary['check_latency_ms']['p50']}, "
        f"p90={summary['check_latency_ms']['p90']}",
        (
            f"- Wartezeit + Prüfung im Stapel (`--through-watch` speist alle Fenster auf einmal, "
            f"überwiegend Warteschlange; ms): p50={summary['verdict_latency_ms']['p50']}, "
            f"p90={summary['verdict_latency_ms']['p90']}"
            if summary.get("through_watch")
            else f"- Zeit bis zum Urteil (ms): p50={summary['verdict_latency_ms']['p50']}, "
            f"p90={summary['verdict_latency_ms']['p90']}"
        ),
        f"- Modellkosten (USD): {summary['cost'].get('usd', 0.0):.4f} "
        f"({summary['cost'].get('calls_mit', 0)} Aufrufe mit Preis, "
        f"{summary['cost'].get('calls_ohne', 0)} ohne)",
    ]
    if lat_by_verdict:
        lines.append("- Latenz je Urteil (ms):")
        v_tag = "Warteschlange+Prüfung" if summary.get("through_watch") else "bis Urteil"
        for v in VERDICT_ORDER:
            if v not in lat_by_verdict:
                continue
            lv = lat_by_verdict[v]
            lines.append(
                f"  - `{v}` (n={lv['count']}): Check p50={lv['check_ms']['p50']} / p90={lv['check_ms']['p90']}, "
                f"{v_tag} p50={lv['verdict_ms']['p50']} / p90={lv['verdict_ms']['p90']}"
            )
    if gate_info.get("mode") in ("measure", "on"):
        share_pct = (
            f"{gate_info['cost_share'] * 100:.1f} %"
            if gate_info.get("cost_share") is not None
            else "–"
        )
        lines.append(
            f"- Decisions-Gate (`{gate_info['mode']}`, `{gate_info['model']}`): "
            f"{gate_info['calls']} Aufrufe (Fehler: {gate_info['failures']}, "
            f"übersprungen: {gate_info['skipped']}), "
            f"Latenz p50={gate_info['latency_ms']['p50']} / p90={gate_info['latency_ms']['p90']} ms, "
            f"Kosten {gate_info['cost_usd']:.5f} $ ({share_pct})"
        )
        for th_key, stats in (gate_info.get("thresholds") or {}).items():
            lines.append(
                f"  - Schwelle {th_key}: {stats['dropped_windows']} Fenster weggefallen, "
                f"davon {stats['dropped_with_claim']} mit Behauptung, "
                f"{stats['dropped_substantive_claims']} verlorene Treffer (matches/partly/differs)"
            )
    if ev.get("session_cases"):
        planted_info = summary.get("planted")
        planted_line = (
            f"  - Eingebaute Fehler erkannt (`planted_differs`): "
            f"**{planted_info['differs']}/{planted_info['total']}**"
            if planted_info
            else None
        )
        lines.extend([
            f"- Gold-Abgleich (`eval/cases_live_claims.json`, {ev['session_cases']} Fälle):",
            f"  - Fehlkorrekturen (`false_corrections`): **{len(false_corrs)}**",
            *([planted_line] if planted_line else []),
            f"  - Bestätigte wahre Fälle (`confirmed_true`): "
            f"{ct.get('confirmed', 0)}/{ct.get('matched_true', 0)} gematchte "
            f"(gesamt {ct.get('total_true', 0)})",
            f"  - Falsche Bestätigungen (`wrong_confirmations`): {len(wrong_confs)}",
            f"  - Verpasste Fälle (`missed`): {len(missed)}",
            f"  - Unbewertete Behauptungen (`unlabelled`): {len(unlabelled)}",
        ])
    elif summary.get("planted"):
        planted_info = summary["planted"]
        lines.append(
            f"- Eingebaute Fehler erkannt (`planted_differs`): "
            f"**{planted_info['differs']}/{planted_info['total']}**"
        )
    falsified_info = summary.get("falsified")
    if falsified_info:
        lines.extend([
            f"- Verfälschtes Transkript (`--falsify`, {falsified_info['total']} Ersetzungen):",
            f"  - Erkannte Verfälschungen (`falsified_differs`): "
            f"**{falsified_info['falsified_differs']}/{falsified_info['total']}**",
            f"  - `differs` auf unverfälschten Stellen (`unexpected_differs`): "
            f"**{len(falsified_info['unexpected_differs'])}**",
        ])

    lines.extend([
        "",
        "| Zeit | TOP | Sprecher | Aussage | Urteil | Gold | Quelle | Hinweis |",
        "| --- | --- | --- | --- | --- | --- | --- | --- |",
    ])
    for r in rows:
        speaker = r.get("speaker") or "–"
        if r.get("party"):
            speaker = f"{speaker} ({r['party']})"
        verdict = _VERDICT_LABEL.get(r["verdict"], r["verdict"])
        if r.get("guard"):
            verdict = f"{verdict} [Guard: {r['guard']}]"
        src = r.get("source")
        if src:
            page_part = f", S. {src['page']}" if src.get("page") else ""
            scope_prefix = _SCOPE_LABEL.get(src.get("scope") or "item")
            prefix = f"{scope_prefix}: " if scope_prefix else ""
            dropped = int(r.get("dropped_quotes") or 0)
            drop_note = f" (−{dropped} Zitat{'e' if dropped != 1 else ''})" if dropped else ""
            source_str = f"{prefix}{src['label']}{page_part}{drop_note}"
        else:
            source_str = "–"
        statement_cell = _md_cell(r.get("statement"))
        quote_text = _md_cell(r.get("quote"))
        if quote_text:
            statement_cell = f"{statement_cell}<br>*„{quote_text}“*"
        gold_cell = r.get("gold_truth") or "–"
        lines.append(
            "| "
            + " | ".join([
                _md_cell(r.get("clock")),
                _md_cell(r.get("item") or "–"),
                _md_cell(speaker),
                statement_cell,
                _md_cell(verdict),
                _md_cell(gold_cell),
                _md_cell(source_str),
                _md_cell(r.get("note")),
            ])
            + " |"
        )

    if false_corrs:
        lines.extend(["", "## Fehlkorrekturen (`false_corrections`)", ""])
        for fc in false_corrs:
            lines.append(
                f"- `{fc['clock']}` TOP {fc['item']} (Gold: `{fc['truth']}`): "
                f"{fc['statement']} — *„{fc['quote']}“*"
            )
    if wrong_confs:
        lines.extend(["", "## Falsche Bestätigungen (`wrong_confirmations`)", ""])
        for wc in wrong_confs:
            lines.append(
                f"- `{wc['clock']}` TOP {wc['item']} (Gold: `{wc['truth']}`): "
                f"{wc['statement']} — *„{wc['quote']}“*"
            )
    if missed:
        lines.extend(["", "## Verpasste Gold-Fälle (`missed`)", ""])
        for ms in missed:
            lines.append(f"- `{ms['truth']}`: „{ms['quote_contains']}“")
    if unlabelled:
        lines.extend(["", "## Unbewertete Behauptungen (`unlabelled`)", ""])
        for ul in unlabelled:
            lines.append(
                f"- `{ul['clock']}` TOP {ul['item']} [{ul['verdict']}]: "
                f"{ul['statement']} — *„{ul['quote']}“*"
            )
    if falsified_info:
        if falsified_info["unexpected_differs"]:
            lines.extend(["", "## `differs` auf unverfälschten Stellen (`unexpected_differs`)", ""])
            for ud in falsified_info["unexpected_differs"]:
                lines.append(
                    f"- `{ud['clock']}` TOP {ud['item']}: {ud['statement']} — *„{ud['quote']}“*"
                )
        if falsified_info["missed"]:
            lines.extend(["", "## Nicht als `differs` erkannte Verfälschungen", ""])
            for ms in falsified_info["missed"]:
                seen = ", ".join(ms["verdicts"]) if ms["verdicts"] else "nicht erkannt"
                lines.append(
                    f"- `{ms['find']}` → `{ms['replace']}` (richtig: {ms['correct']}; Urteile: {seen})"
                )

    lines.append("")
    return "\n".join(lines)


def _brief_chars(brief: dict[str, Any]) -> int:
    return sum(len(d.get("text") or "") for d in brief.get("documents") or [])


def _scope_breakdown(brief: dict[str, Any]) -> str:
    counts: dict[str, int] = {s: 0 for s in item_brief.SCOPES}
    chars: dict[str, int] = {s: 0 for s in item_brief.SCOPES}
    for d in brief.get("documents") or []:
        scope = d.get("scope") or "item"
        if scope in counts:
            counts[scope] += 1
            chars[scope] += len(d.get("text") or "")
    parts = [
        f"{_SCOPE_SHORT[s]}:{counts[s]}/{chars[s]:,}"
        for s in item_brief.SCOPES
        if counts[s] > 0
    ]
    return " ".join(parts) if parts else "-"


def _print_dry_report(
    meta: dict[str, Any],
    briefs: dict[str, dict[str, Any]],
    brief_ms: int,
    windows: list[dict[str, Any]],
    assignments: list[dict[str, Any]],
    limit: int,
) -> None:
    unique_chars: dict[int, int] = {}
    for b in briefs.values():
        for d in b.get("documents") or []:
            unique_chars.setdefault(int(d["document_id"]), len(d.get("text") or ""))
    total_unique = sum(unique_chars.values())
    total_brief_chars = sum(_brief_chars(b) for b in briefs.values())

    n_win = len(windows)
    with_item = [a for a in assignments if a["item"] is not None]
    candidates = [a for a in assignments if a["candidate"]]
    cand_with_item = [a for a in with_item if a["candidate"]]
    cand_with_text = [a for a in cand_with_item if a["brief_chars"] > 0]
    share_all = (len(candidates) / n_win * 100.0) if n_win else 0.0
    share_item = (len(cand_with_item) / len(with_item) * 100.0) if with_item else 0.0

    print(
        f"Session {meta['ksinr']} ({meta['session_date']}): "
        f"built {len(briefs)} briefs in {brief_ms} ms "
        f"({total_unique:,} unique chars, {total_brief_chars:,} across all briefs)"
    )
    print(
        f"Windows: {n_win} total, {len(with_item)} with active TOP, "
        f"{len(candidates)} candidates ({share_all:.1f}% of all; "
        f"{len(cand_with_item)}/{len(with_item)} = {share_item:.1f}% during active TOPs, "
        f"{len(cand_with_text)} with brief text; --limit {limit})"
    )

    by_item: dict[str, dict[str, int]] = collections.OrderedDict()
    for a in assignments:
        key = a["item"] or "(no TOP)"
        bucket = by_item.setdefault(key, {"windows": 0, "candidates": 0})
        bucket["windows"] += 1
        if a["candidate"]:
            bucket["candidates"] += 1

    print("\nItem assignment & brief sizes:")
    print(f"  {'TOP':8} {'Win':>4} {'Cand':>5} {'Docs':>5} {'Chars':>9} {'Nums':>5}  Title / Scopes")
    for key, counts in by_item.items():
        brief = briefs.get(key)
        if brief:
            n_docs = len(brief["documents"])
            n_chars = _brief_chars(brief)
            n_nums = len(brief["numbers"])
            title = brief["title"][:56]
            missing_note = f" [missing: {len(brief['missing'])}]" if brief["missing"] else ""
            scopes_str = _scope_breakdown(brief)
        else:
            n_docs = n_chars = n_nums = 0
            title = ""
            missing_note = ""
            scopes_str = "-"
        print(
            f"  {key:8} {counts['windows']:4d} {counts['candidates']:5d} "
            f"{n_docs:5d} {n_chars:9,d} {n_nums:5d}  {title}{missing_note}"
        )
        if brief and n_docs:
            print(f"           scopes: {scopes_str}")


def _default_out_dir(ksinr: int) -> Path:
    stamp = datetime.now().strftime("%Y%m%d-%H%M%S")
    return Path.home() / ".cache" / "ratslotse" / "live-claims" / f"{ksinr}-{stamp}"


def _format_clock(seconds_since_midnight: int) -> str:
    s = int(seconds_since_midnight) % 86400
    h, rem = divmod(s, 3600)
    m, sec = divmod(rem, 60)
    return f"{h:02d}:{m:02d}:{sec:02d}"


def _copy_db(src: Path, dst_dir: Path) -> Path:
    """Copy a database that another run may be writing to at the same moment.

    Copying the files one after the other gave a torn copy ("database disk image is
    malformed") when several stretches were started together.
    """
    dst = dst_dir / src.name
    with contextlib.closing(sqlite3.connect(src)) as a, contextlib.closing(sqlite3.connect(dst)) as b:
        a.backup(b)
    return dst


def _run_through_watch(
    args: argparse.Namespace,
    meta: dict[str, Any],
    db_path: Path,
    briefs: dict[str, dict[str, Any]],
    brief_ms: int,
    windows: list[dict[str, Any]],
    assignments: list[dict[str, Any]],
    falsify_cases: list[dict[str, Any]] | None = None,
) -> int:
    """Replay windows through ``ClaimWatch`` into a temporary copy of ``db_path``."""
    ksinr = int(meta["ksinr"])
    start_s = int(meta["start_seconds"])
    total_chars = sum(_brief_chars(b) for b in briefs.values())

    with tempfile.TemporaryDirectory(prefix=f"live-claims-{ksinr}-") as tmpdir:
        tmp_db = _copy_db(db_path, Path(tmpdir))
        watch = live_claims.ClaimWatch(
            tmp_db,
            ksinr,
            gate_threshold=args.gate_threshold,
            gate_model=args.gate_model,
            detect_model=args.detect_model,
            check_model=args.check_model,
            check_effort=args.check_effort,
            confirm_model=args.confirm_model,
            confirm_effort=args.confirm_effort,
            max_queue=0,
            dry=args.dry,
        )
        watch.results = {}
        fed_candidates = 0
        for a in assignments:
            w = a["window"]
            if not args.dry and a["candidate"] and a["item"] is not None:
                if fed_candidates >= args.limit:
                    break
                fed_candidates += 1
            watch.on_window(w["t_from"], w["t_to"], a["passages"], a["item"])
        watch.close(timeout=600 if not args.dry else 60)
        watch_stats = watch.stats
        details = watch.results or {}

        if args.dry:
            _print_dry_report(meta, briefs, brief_ms, windows, assignments, args.limit)
            print(f"\nClaimWatch stats (dry, temp DB): {json.dumps(watch_stats, ensure_ascii=False)}")
            return 0

        read_store = CouncilStore(tmp_db, einmal=True)
        try:
            stored = read_store.live_claims(ksinr)
        finally:
            read_store.close()

    # ``live_claims`` returns newest first; sort chronologically for the report.
    stored.sort(key=lambda r: (int(r.get("at_seconds") or 0), int(r.get("id") or 0)))

    checked_rows: list[dict[str, Any]] = []
    verdict_counts: collections.Counter[str] = collections.Counter()
    guard_counts: collections.Counter[str] = collections.Counter()
    verdict_latencies: list[int] = []
    for r in stored:
        verdict = str(r.get("verdict") or "not_found")
        guard = r.get("guard")
        verdict_ms = int(r["verdict_ms"]) if r.get("verdict_ms") is not None else 0
        verdict_counts[verdict] += 1
        if guard:
            guard_counts[str(guard)] += 1
        if verdict_ms > 0:
            verdict_latencies.append(verdict_ms)
        checked_rows.append({
            "clock": _format_clock(start_s + int(r.get("at_seconds") or 0)),
            "item": r.get("item_number"),
            "speaker": r.get("speaker"),
            "party": r.get("party"),
            "quote": r.get("quote") or "",
            "statement": r.get("statement") or "",
            "kind": r.get("kind") or "other",
            "verdict": verdict,
            "guard": guard,
            "source": r.get("source"),
            "note": r.get("note") or "",
            "raw": details.get(r["id"], {}).get("raw"),
            "confirm": details.get(r["id"], {}).get("confirm"),
            "dropped_quotes": int(details.get(r["id"], {}).get("dropped_quotes") or 0),
            "register": [],
            "gate_score": None,
            "detect_ms": 0,
            "check_ms": 0,
            "verdict_ms": verdict_ms,
        })

    eval_result = (
        {"session_cases": 0, "false_corrections": [], "confirmed_true": {}, "wrong_confirmations": [], "missed": [], "unlabelled": []}
        if falsify_cases
        else evaluate_cases(ksinr, checked_rows, load_cases())
    )
    falsified_result = evaluate_falsified(checked_rows, falsify_cases) if falsify_cases else None
    planted_result = _run_planted(args, db_path) if args.planted else None
    cost = llm.session_cost()
    out_dir = args.out or _default_out_dir(ksinr)
    out_dir.mkdir(parents=True, exist_ok=True)

    summary = {
        "ksinr": ksinr,
        "session_date": meta["session_date"],
        "transcript": str(args.transcript),
        "through_watch": True,
        "gate_model": args.gate_model,
        "detect_model": args.detect_model,
        "check_model": args.check_model,
        "check_effort": args.check_effort,
        "confirm_model": args.confirm_model,
        "confirm_effort": args.confirm_effort,
        "briefs": len(briefs),
        "brief_chars": total_chars,
        "brief_build_ms": brief_ms,
        "windows": len(windows),
        "windows_with_item": sum(1 for a in assignments if a["item"] is not None),
        "candidates": sum(1 for a in assignments if a["candidate"]),
        "detect_calls": int(watch_stats.get("detect_calls") or 0),
        "claims": len(checked_rows),
        "verdicts": dict(verdict_counts),
        "guards": dict(guard_counts),
        "dropped_quotes": 0,
        "detect_latency_ms": {"p50": None, "p90": None},
        "check_latency_ms": {"p50": None, "p90": None},
        "verdict_latency_ms": {
            "p50": _percentile(verdict_latencies, 0.5),
            "p90": _percentile(verdict_latencies, 0.9),
        },
        "latency_by_verdict": _latency_by_verdict(checked_rows),
        "watch_stats": watch_stats,
        "cost": cost,
        "eval": eval_result,
        **({"planted": planted_result} if planted_result is not None else {}),
        **({"falsified": falsified_result} if falsified_result is not None else {}),
    }

    (out_dir / "claims.jsonl").write_text(
        "".join(json.dumps(r, ensure_ascii=False) + "\n" for r in checked_rows),
        encoding="utf-8",
    )
    (out_dir / "bericht.md").write_text(
        render_report(meta, summary, checked_rows),
        encoding="utf-8",
    )
    (out_dir / "summary.json").write_text(
        json.dumps(summary, ensure_ascii=False, indent=2) + "\n",
        encoding="utf-8",
    )
    print(f"Wrote {len(checked_rows)} claims to {out_dir}")
    print(f"ClaimWatch stats: {json.dumps(watch_stats, ensure_ascii=False)}")
    if falsified_result is not None:
        _print_falsified_summary(falsified_result)
    if eval_result["session_cases"]:
        ct = eval_result["confirmed_true"]
        planted_str = (
            f", planted_differs={planted_result['differs']}/{planted_result['total']}"
            if planted_result is not None
            else ""
        )
        print(
            f"Eval ({eval_result['session_cases']} cases): "
            f"false_corrections={len(eval_result['false_corrections'])}{planted_str}, "
            f"confirmed_true={ct['confirmed']}/{ct['matched_true']} (total {ct['total_true']}), "
            f"wrong_confirmations={len(eval_result['wrong_confirmations'])}, "
            f"missed={len(eval_result['missed'])}, "
            f"unlabelled={len(eval_result['unlabelled'])}"
        )
        for fc in eval_result["false_corrections"]:
            print(f"  FALSE CORRECTION [{fc['clock']} TOP {fc['item']} truth={fc['truth']}]: {fc['statement']}")
        for ul in eval_result["unlabelled"]:
            print(f"  UNLABELLED [{ul['clock']} TOP {ul['item']} {ul['verdict']}]: {ul['quote']}")
    return 0


def _run_planted(args: argparse.Namespace, db_path: Path) -> dict[str, Any]:
    """Run the planted-error cases from ``eval/cases_live_planted.json`` through ``claim_check.check``."""
    data = json.loads(PLANTED_CASES_FILE.read_text(encoding="utf-8"))
    cases = [c for c in (data.get("cases") or []) if isinstance(c, dict)]
    ksinrs = sorted({int(c["ksinr"]) for c in cases})

    briefs_by_ksinr: dict[int, dict[str, dict[str, Any]]] = {}
    store = CouncilStore(db_path, einmal=True)
    try:
        for k in ksinrs:
            briefs_by_ksinr[k] = item_brief.build_session(store, k)
    finally:
        store.close()

    if args.dry:
        print(f"Planted cases ({len(cases)} from {PLANTED_CASES_FILE.name}, dry mode):")
        for c in cases:
            k = int(c["ksinr"])
            item = str(c["item"])
            brief = briefs_by_ksinr.get(k, {}).get(item)
            chars = _brief_chars(brief) if brief else 0
            print(f"  [{k} TOP {item:4} {c['kind']:6} brief={chars:7,d} chars] {c['statement']} (correct: {c['correct_value']})")
        return {"total": len(cases), "differs": 0, "dry": True, "results": []}

    c0 = llm.session_cost()["usd"]

    def _one(case: dict[str, Any]) -> dict[str, Any]:
        brief = briefs_by_ksinr.get(int(case["ksinr"]), {}).get(str(case["item"]))
        st = str(case["statement"])
        t0 = time.perf_counter()
        res = claim_check.check(
            {"quote": st, "statement": st, "kind": str(case["kind"]), "context": st},
            brief,
            model=args.check_model,
            confirm_model=args.confirm_model,
            effort=args.check_effort,
            confirm_effort=args.confirm_effort,
        )
        ms = round((time.perf_counter() - t0) * 1000)
        return {
            "ksinr": int(case["ksinr"]),
            "item": str(case["item"]),
            "statement": st,
            "kind": str(case["kind"]),
            "correct_value": str(case.get("correct_value") or ""),
            "verdict": res["verdict"],
            "guard": res["guard"],
            "confirm": res.get("confirm"),
            "source": res.get("source"),
            "note": res.get("note") or "",
            "latency_ms": ms,
        }

    with ThreadPoolExecutor(max_workers=min(CHECK_WORKERS, max(1, len(cases)))) as pool:
        results = list(pool.map(_one, cases))

    caught = sum(1 for r in results if r["verdict"] == "differs")
    latencies = [int(r["latency_ms"]) for r in results]
    cost_usd = max(0.0, llm.session_cost()["usd"] - c0)
    print(
        f"Planted errors ({args.check_model} effort={args.check_effort}, "
        f"confirm={args.confirm_model} effort={args.confirm_effort}): "
        f"planted_differs={caught}/{len(results)}, "
        f"p50={_percentile(latencies, 0.5)}ms, p90={_percentile(latencies, 0.9)}ms, "
        f"cost=${cost_usd:.4f}"
    )
    for r in results:
        conf = r.get("confirm") or {}
        conf_note = (
            f" confirm={{{', '.join(f'{k}={conf.get(k)}' for k in claim_check.CONFIRM_FIELDS)}}}"
            if conf
            else ""
        )
        print(
            f"  {r['verdict']:10} guard={str(r['guard'] or '-'):14} {r['latency_ms']:5d} ms | "
            f"{r['statement']} (correct: {r['correct_value']}){conf_note}"
        )
    return {
        "total": len(results),
        "differs": caught,
        "latency_ms": {
            "p50": _percentile(latencies, 0.5),
            "p90": _percentile(latencies, 0.9),
        },
        "cost_usd": round(cost_usd, 6),
        "results": results,
    }


def _run_confirm(args: argparse.Namespace, db_path: Path) -> int:
    """Run the second opinion on the labelled pairs in ``eval/cases_live_confirm.json``.

    Cases with a ``document_id`` get title, table header and surroundings from
    the real document, exactly as ``claim_check.check`` passes them on.
    """
    cases = json.loads(CONFIRM_CASES_FILE.read_text(encoding="utf-8"))["cases"]
    briefs: dict[int, dict[str, dict[str, Any]]] = {}
    store = CouncilStore(db_path, einmal=True)
    try:
        for k in sorted({int(c["ksinr"]) for c in cases if c.get("document_id")}):
            briefs[k] = item_brief.build_session(store, k)
    finally:
        store.close()

    def _one(case: dict[str, Any]) -> tuple[bool, dict[str, Any]]:
        label = header = setting = ""
        if case.get("document_id"):
            brief = briefs.get(int(case["ksinr"]), {}).get(str(case["item"])) or {}
            source = {"document_id": case["document_id"], "quote": case["passage"]}
            label, header, setting = claim_check._source_setting(brief, source)
            if not setting:
                raise SystemExit(f"Passage not found in document {case['document_id']}: {case['passage']}")
        return claim_check.confirm_differs(
            {"context": case["transcript"], "statement": case["statement"]},
            case["passage"],
            document_label=label,
            table_header=header,
            context=setting,
            model=args.confirm_model,
            effort=args.confirm_effort,
        )

    with ThreadPoolExecutor(max_workers=CHECK_WORKERS) as pool:
        answers = list(pool.map(_one, cases))
    for located in (False, True):
        part = [(c, a) for c, a in zip(cases, answers, strict=True) if bool(c.get("document_id")) is located]
        real = [a[0] for c, a in part if c["should_keep"]]
        fake = [a[0] for c, a in part if not c["should_keep"]]
        print(
            f"Second opinion ({'passages in real documents' if located else 'bare pairs'}): "
            f"kept {sum(real)}/{len(real)} real contradictions, let through {sum(fake)}/{len(fake)} false ones"
        )
        for c, (ok, info) in part:
            if ok != c["should_keep"]:
                print(f"  {'LOST' if c['should_keep'] else 'FALSE'}: {c['statement']} | {info.get('grund')}")
    print(f"Cost: ${llm.session_cost()['usd']:.4f}")
    return 0


def _run_detection(args: argparse.Namespace) -> int:
    """Evaluate gate + detect on the 19 hand-labelled statements in ``eval/cases_live_detection.json``."""
    data = json.loads(DETECTION_CASES_FILE.read_text(encoding="utf-8"))
    transcript_path = args.transcript or (ROOT / str(data["transcript"]))
    meta, entries = parse_transcript(transcript_path)
    start_s = meta["start_seconds"]

    from_str = args.time_from or str(data.get("from") or "")
    to_str = args.time_to or str(data.get("to") or "")
    from_s = parse_clock(from_str) if from_str else None
    to_s = parse_clock(to_str) if to_str else None
    from_s, to_s = _after_midnight(from_s, start_s), _after_midnight(to_s, start_s)

    all_windows = build_windows(entries, args.window)
    windows = [
        w for w in all_windows
        if (from_s is None or w["clock_s"] >= from_s)
        and (to_s is None or w["clock_s"] <= to_s)
    ]
    labelled = []
    for c in data.get("cases") or []:
        t_lbl = parse_clock(str(c["clock"]))
        if t_lbl < start_s:
            t_lbl += 86400
        labelled.append((t_lbl, re.compile(str(c["pattern"]), re.IGNORECASE), str(c["label"])))

    eligible = [w for w in windows if len(w["text"].strip()) >= claim_check.MIN_WINDOW_CHARS]

    if args.dry:
        by_word_filter = {w["clock_s"] for w in windows if claim_check.is_candidate(w["text"])}
        by_len_filter = {w["clock_s"] for w in eligible}

        def _window_for(t_lbl: int) -> dict[str, Any] | None:
            hits = [w for w in windows if w["clock_s"] <= t_lbl]
            return hits[-1] if hits else None

        lost_word = [lbl for t_lbl, _, lbl in labelled if (_window_for(t_lbl) or {}).get("clock_s") not in by_word_filter]
        lost_len = [lbl for t_lbl, _, lbl in labelled if (_window_for(t_lbl) or {}).get("clock_s") not in by_len_filter]
        print(
            f"Detection eval ({DETECTION_CASES_FILE.name}, dry mode): "
            f"{len(windows)} windows ({from_str}–{to_str}), "
            f"{len(eligible)} with >= {claim_check.MIN_WINDOW_CHARS} chars, "
            f"{len(by_word_filter)} matching is_candidate, {len(labelled)} labelled statements"
        )
        print(f"  Lost by >= {claim_check.MIN_WINDOW_CHARS} chars filter: {len(lost_len)} {lost_len}")
        print(f"  Lost by is_candidate word filter: {len(lost_word)} {lost_word}")
        return 0

    c0 = llm.session_cost()["usd"]
    gate_latencies: list[int] = []
    detect_latencies: list[int] = []
    gate_dropped = 0
    gate_failures = 0
    passed_windows: list[dict[str, Any]] = []

    def _gate_one(w: dict[str, Any]) -> tuple[dict[str, Any], float | None, int]:
        t0 = time.perf_counter()
        score = claim_check.gate(w["text"], model=args.gate_model)
        return w, score, round((time.perf_counter() - t0) * 1000)

    with ThreadPoolExecutor(max_workers=CHECK_WORKERS) as pool:
        gate_results = list(pool.map(_gate_one, eligible))

    for w, score, ms in gate_results:
        gate_latencies.append(ms)
        if score is None:
            gate_failures += 1
            if not claim_check.is_candidate(w["text"]):
                gate_dropped += 1
                continue
        elif score < args.gate_threshold:
            gate_dropped += 1
            continue
        passed_windows.append(w)

    def _detect_one(w: dict[str, Any]) -> tuple[dict[str, Any], list[dict[str, str]], int]:
        t0 = time.perf_counter()
        claims = claim_check.detect(
            w["text"],
            context_before=w["context_before"],
            model=args.detect_model,
        )
        return w, claims, round((time.perf_counter() - t0) * 1000)

    with ThreadPoolExecutor(max_workers=CHECK_WORKERS) as pool:
        det_results = list(pool.map(_detect_one, passed_windows))

    detected: list[tuple[str, tuple[int, int], dict[str, str]]] = []
    for w, claims, ms in det_results:
        detect_latencies.append(ms)
        for c in claims:
            detected.append((w["clock"], (w["clock_s"], w["clock_s"] + w["t_to"] - w["t_from"]), c))

    hit_indices: set[int] = set()
    extras: list[tuple[str, str]] = []
    for clock, (win_from, win_to), c in detected:
        combined = f"{c.get('quote', '')} {c.get('statement', '')}"
        matched = [
            i for i, (t_lbl, rx, _) in enumerate(labelled)
            if win_from - 35 <= t_lbl <= win_to + 35 and rx.search(combined)
        ]
        hit_indices.update(matched)
        if not matched:
            extras.append((clock, str(c.get("statement") or "")))

    missed = [lbl for i, (_, _, lbl) in enumerate(labelled) if i not in hit_indices]
    cost_usd = max(0.0, llm.session_cost()["usd"] - c0)
    print(
        f"Detection ({args.gate_model} th={args.gate_threshold} → {args.detect_model}): "
        f"windows={len(windows)}, eligible={len(eligible)}, gate_dropped={gate_dropped} "
        f"(failures={gate_failures}), detect_calls={len(passed_windows)}, "
        f"matched={len(hit_indices)}/{len(labelled)}, claims={len(detected)}, extra={len(extras)}, "
        f"gate_p50={_percentile(gate_latencies, 0.5)}ms, detect_p50={_percentile(detect_latencies, 0.5)}ms, "
        f"cost=${cost_usd:.4f}"
    )
    if missed:
        print("  Missed labels:")
        for m in missed:
            print(f"    - {m}")
    return 0


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(
        description=__doc__,
        formatter_class=argparse.RawDescriptionHelpFormatter,
    )
    parser.add_argument("transcript", nargs="?", type=Path, help="Path to transcript text file")
    parser.add_argument("--from", dest="time_from", help="Start clock time (HH:MM or HH:MM:SS)")
    parser.add_argument("--to", dest="time_to", help="End clock time (HH:MM or HH:MM:SS)")
    parser.add_argument("--limit", type=int, default=20, help="Max windows sent to detect (default: 20)")
    parser.add_argument("--window", type=int, default=0, help="Fixed window size in seconds (default: 0 = by sentence, as live)")
    parser.add_argument("--dry", action="store_true", help="Report windows, candidates, items and briefs without model calls")
    parser.add_argument("--through-watch", action="store_true", help="Feed windows through ClaimWatch into a temp copy of the database")
    parser.add_argument("--planted", action="store_true", help="Run the 10 planted-error cases through check and report differs count")
    parser.add_argument("--detection", action="store_true", help="Run the 19 labelled detection cases against gate + detect")
    parser.add_argument("--confirm", action="store_true", help="Run the labelled pairs against the second opinion")
    parser.add_argument("--falsify", type=Path, help="JSON file with transcript substitutions ({ksinr, find, replace, correct}) applied before replay")
    parser.add_argument("--detect-model", default=claim_check.DETECT_MODEL, help="Model for claim detection")
    parser.add_argument("--check-model", default=claim_check.CHECK_MODEL, help="Model for claim checking")
    parser.add_argument("--check-effort", default=claim_check.CHECK_EFFORT, help="Reasoning effort for check (none, low, default, …)")
    parser.add_argument("--confirm-model", default=claim_check.CONFIRM_MODEL, help="Second-opinion model for differs")
    parser.add_argument("--confirm-effort", default=claim_check.CONFIRM_EFFORT, help="Reasoning effort for confirm (none, low, default, …)")
    parser.add_argument("--gate", choices=("off", "measure", "on"), default="off", help="Decisions-API gate mode before detect (default: off)")
    parser.add_argument("--gate-threshold", type=float, default=claim_check.GATE_DEFAULT_THRESHOLD, help="Minimum gate score in --gate on / --detection mode (default: 0.1)")
    parser.add_argument("--gate-model", default=claim_check.GATE_MODEL, help="Model for Decisions-API gate")
    parser.add_argument("--out", type=Path, help="Output directory (default: ~/.cache/ratslotse/live-claims/<ksinr>-<ts>/)")
    args = parser.parse_args(argv)

    db_path = Path(os.environ.get("COUNCIL_DB") or ROOT / "data" / "council.sqlite")

    if args.detection:
        return _run_detection(args)
    if args.confirm:
        return _run_confirm(args, db_path)
    if args.planted and args.transcript is None:
        _run_planted(args, db_path)
        return 0
    if args.transcript is None:
        parser.error("transcript is required unless --planted, --detection or --confirm is given")

    meta, entries = parse_transcript(args.transcript)
    ksinr = meta["ksinr"]
    start_s = meta["start_seconds"]

    falsify_cases: list[dict[str, Any]] | None = None
    falsify_applied: list[dict[str, Any]] = []
    from_str = args.time_from
    to_str = args.time_to
    if args.falsify is not None:
        try:
            f_meta, falsify_cases = load_falsify_cases(args.falsify, ksinr)
        except (OSError, ValueError, json.JSONDecodeError) as exc:
            print(f"Error loading --falsify file: {exc}", file=sys.stderr)
            return 2
        if not from_str and f_meta.get("from"):
            from_str = str(f_meta["from"])
        if not to_str and f_meta.get("to"):
            to_str = str(f_meta["to"])

    from_s = parse_clock(from_str) if from_str else None
    to_s = parse_clock(to_str) if to_str else None
    from_s, to_s = _after_midnight(from_s, start_s), _after_midnight(to_s, start_s)

    if falsify_cases is not None:
        try:
            entries, falsify_applied = apply_falsifications(
                entries, falsify_cases, from_s=from_s, to_s=to_s
            )
        except ValueError as exc:
            print(f"Error applying --falsify: {exc}", file=sys.stderr)
            return 2

    all_windows = build_windows(entries, args.window)
    windows = [
        w for w in all_windows
        if (from_s is None or w["clock_s"] >= from_s)
        and (to_s is None or w["clock_s"] <= to_s)
    ]

    store = CouncilStore(db_path, einmal=True)
    try:
        t0 = time.perf_counter()
        briefs = item_brief.build_session(store, ksinr)
        brief_ms = round((time.perf_counter() - t0) * 1000)
        events = store.live_events(ksinr)
        floor = live_floor.ChairFloor(live_floor.directory(store, store.council_roster_before(ksinr)))
    finally:
        store.close()
    # The floor needs the whole evening, not just the stretch under test.
    passages = {id(w): floor.feed(w["segments"]) for w in all_windows}

    use_gate_path = args.through_watch or args.gate in ("measure", "on")
    assignments: list[dict[str, Any]] = []
    for w in windows:
        item = item_at(events, w["t_from"]) or item_at(events, w["t_to"])
        brief = briefs.get(item) if item else None
        is_cand = (
            len(w["text"].strip()) >= claim_check.MIN_WINDOW_CHARS
            if use_gate_path
            else claim_check.is_candidate(w["text"])
        )
        assignments.append({
            "window": w,
            "item": item,
            "passages": passages[id(w)],
            "brief": brief,
            "brief_chars": _brief_chars(brief) if brief else 0,
            "candidate": is_cand,
        })

    if args.through_watch:
        rc = _run_through_watch(
            args, meta, db_path, briefs, brief_ms, windows, assignments,
            falsify_cases=falsify_cases,
        )
        if args.dry and falsify_applied:
            print(f"\nFalsifications applied ({len(falsify_applied)}):")
            for fa in falsify_applied:
                print(f"  [{fa['clock']}] {fa['find']!r} → {fa['replace']!r} (correct: {fa['correct']})")
        if args.dry and args.planted:
            _run_planted(args, db_path)
        return rc

    if args.dry:
        _print_dry_report(meta, briefs, brief_ms, windows, assignments, args.limit)
        if falsify_applied:
            print(f"\nFalsifications applied ({len(falsify_applied)}):")
            for fa in falsify_applied:
                print(f"  [{fa['clock']}] {fa['find']!r} → {fa['replace']!r} (correct: {fa['correct']})")
        if args.planted:
            _run_planted(args, db_path)
        return 0

    total_chars = sum(_brief_chars(b) for b in briefs.values())
    print(
        f"Session {ksinr} ({meta['session_date']}): "
        f"built {len(briefs)} briefs in {brief_ms} ms ({total_chars:,} chars across briefs)",
        flush=True,
    )

    out_dir = args.out or _default_out_dir(ksinr)
    out_dir.mkdir(parents=True, exist_ok=True)

    detect_calls = 0
    detect_latencies: list[int] = []
    check_latencies: list[int] = []
    verdict_latencies: list[int] = []
    gate_latencies: list[int] = []
    gate_records: list[dict[str, Any]] = []
    gate_skipped = 0
    gate_cost_usd = 0.0
    verdict_counts: collections.Counter[str] = collections.Counter()
    guard_counts: collections.Counter[str] = collections.Counter()
    checked_rows: list[dict[str, Any]] = []
    for a in assignments:
        w = a["window"]
        if not a["candidate"] or a["item"] is None:
            continue
        if detect_calls >= args.limit:
            break
        brief = a["brief"]
        item_title = brief["title"] if brief else None

        gate_score: float | None = None
        t_win = time.perf_counter()
        if args.gate in ("measure", "on"):
            cost_before = llm.session_cost()["usd"]
            t_gate = time.perf_counter()
            gate_score = claim_check.gate(
                w["text"],
                item_title=item_title,
                model=args.gate_model,
            )
            gate_ms = round((time.perf_counter() - t_gate) * 1000)
            gate_cost_usd += max(0.0, llm.session_cost()["usd"] - cost_before)
            gate_latencies.append(gate_ms)
            if args.gate == "on":
                drop_by_gate = (
                    (not claim_check.is_candidate(w["text"]))
                    if gate_score is None
                    else (gate_score < args.gate_threshold)
                )
                if drop_by_gate:
                    gate_skipped += 1
                    gate_records.append({
                        "clock": w["clock"],
                        "item": a["item"],
                        "score": gate_score,
                        "claims": 0,
                        "substantive": 0,
                    })
                    continue
            if args.gate == "measure":
                # Measure mode does not gate live latency; start verdict timer at detect.
                t_win = time.perf_counter()

        t_det = time.perf_counter()
        claims = claim_check.detect(
            w["text"],
            context_before=w["context_before"],
            item_title=item_title,
            model=args.detect_model,
        )
        detect_ms = round((time.perf_counter() - t_det) * 1000)
        detect_calls += 1
        detect_latencies.append(detect_ms)

        win_substantive = 0
        if claims:
            def _check_one(
                claim: dict[str, Any],
                win_brief: dict[str, Any] | None = brief,
                win_t0: float = t_win,
                win_text: str = w["text"],
            ) -> tuple[dict[str, Any], dict[str, Any], int]:
                enriched = claim if claim.get("context") else {**claim, "context": win_text}
                res = claim_check.check(
                    enriched,
                    win_brief,
                    model=args.check_model,
                    confirm_model=args.confirm_model,
                    effort=args.check_effort,
                    confirm_effort=args.confirm_effort,
                )
                verdict_ms = round((time.perf_counter() - win_t0) * 1000)
                return enriched, res, verdict_ms

            with ThreadPoolExecutor(max_workers=min(CHECK_WORKERS, len(claims))) as pool:
                futures = [pool.submit(_check_one, c) for c in claims]
                results = [f.result() for f in futures]

            for claim, res, verdict_ms in results:
                check_ms = int(res["latency_ms"])
                if check_ms > 0:
                    check_latencies.append(check_ms)
                verdict_latencies.append(verdict_ms)
                verdict_counts[res["verdict"]] += 1
                if res["verdict"] in SUBSTANTIVE_VERDICTS:
                    win_substantive += 1
                if res["guard"]:
                    guard_counts[res["guard"]] += 1
                place = live_claims.locate(claim["quote"], a["passages"])
                turn = place[0].turn_at(place[1]) if place else None
                checked_rows.append({
                    "clock": w["clock"],
                    "item": a["item"],
                    "speaker": turn.speaker if turn else None,
                    "party": turn.party if turn else None,
                    "quote": claim["quote"],
                    "statement": claim["statement"],
                    "kind": claim["kind"],
                    "verdict": res["verdict"],
                    "guard": res["guard"],
                    "source": res["source"],
                    "note": res["note"],
                    "raw": res["raw"],
                    "confirm": res.get("confirm"),
                    "dropped_quotes": int(res.get("dropped_quotes") or 0),
                    "register": res["register"],
                    "gate_score": gate_score,
                    "detect_ms": detect_ms,
                    "check_ms": check_ms,
                    "verdict_ms": verdict_ms,
                })

        if args.gate in ("measure", "on"):
            gate_records.append({
                "clock": w["clock"],
                "item": a["item"],
                "score": gate_score,
                "claims": len(claims),
                "substantive": win_substantive,
            })

    eval_result = (
        {"session_cases": 0, "false_corrections": [], "confirmed_true": {}, "wrong_confirmations": [], "missed": [], "unlabelled": []}
        if falsify_cases
        else evaluate_cases(ksinr, checked_rows, load_cases())
    )
    falsified_result = evaluate_falsified(checked_rows, falsify_cases) if falsify_cases else None
    planted_result = _run_planted(args, db_path) if args.planted else None
    cost = llm.session_cost()
    gate_summary = _gate_summary(
        args.gate,
        args.gate_model,
        args.gate_threshold,
        gate_records,
        gate_latencies,
        gate_skipped,
        gate_cost_usd,
        float(cost.get("usd") or 0.0),
    )

    summary = {
        "ksinr": ksinr,
        "session_date": meta["session_date"],
        "transcript": str(args.transcript),
        "gate_model": args.gate_model,
        "detect_model": args.detect_model,
        "check_model": args.check_model,
        "check_effort": args.check_effort,
        "confirm_model": args.confirm_model,
        "confirm_effort": args.confirm_effort,
        "briefs": len(briefs),
        "brief_chars": total_chars,
        "brief_build_ms": brief_ms,
        "windows": len(windows),
        "windows_with_item": sum(1 for a in assignments if a["item"] is not None),
        "candidates": sum(1 for a in assignments if a["candidate"]),
        "detect_calls": detect_calls,
        "claims": len(checked_rows),
        "verdicts": dict(verdict_counts),
        "guards": dict(guard_counts),
        "dropped_quotes": sum(int(r.get("dropped_quotes") or 0) for r in checked_rows),
        "detect_latency_ms": {
            "p50": _percentile(detect_latencies, 0.5),
            "p90": _percentile(detect_latencies, 0.9),
        },
        "check_latency_ms": {
            "p50": _percentile(check_latencies, 0.5),
            "p90": _percentile(check_latencies, 0.9),
        },
        "verdict_latency_ms": {
            "p50": _percentile(verdict_latencies, 0.5),
            "p90": _percentile(verdict_latencies, 0.9),
        },
        "latency_by_verdict": _latency_by_verdict(checked_rows),
        "gate": gate_summary,
        "cost": cost,
        "eval": eval_result,
        **({"planted": planted_result} if planted_result is not None else {}),
        **({"falsified": falsified_result} if falsified_result is not None else {}),
    }

    (out_dir / "claims.jsonl").write_text(
        "".join(json.dumps(r, ensure_ascii=False) + "\n" for r in checked_rows),
        encoding="utf-8",
    )
    (out_dir / "bericht.md").write_text(
        render_report(meta, summary, checked_rows),
        encoding="utf-8",
    )
    (out_dir / "summary.json").write_text(
        json.dumps(summary, ensure_ascii=False, indent=2) + "\n",
        encoding="utf-8",
    )
    print(f"Wrote {len(checked_rows)} claims to {out_dir}")
    if args.gate in ("measure", "on"):
        share_str = (
            f"{gate_summary['cost_share'] * 100:.1f}%"
            if gate_summary["cost_share"] is not None
            else "-"
        )
        print(
            f"Gate ({args.gate}, {args.gate_model}): calls={gate_summary['calls']}, "
            f"failures={gate_summary['failures']}, skipped={gate_summary['skipped']}, "
            f"p50={gate_summary['latency_ms']['p50']}ms, p90={gate_summary['latency_ms']['p90']}ms, "
            f"cost=${gate_summary['cost_usd']:.5f} ({share_str})"
        )
        for th_key, stats in (gate_summary.get("thresholds") or {}).items():
            print(
                f"  threshold {th_key}: dropped={stats['dropped_windows']} windows, "
                f"with_claim={stats['dropped_with_claim']}, "
                f"lost_substantive={stats['dropped_substantive_claims']}"
            )
    if falsified_result is not None:
        _print_falsified_summary(falsified_result)
    if eval_result["session_cases"]:
        ct = eval_result["confirmed_true"]
        planted_str = (
            f", planted_differs={planted_result['differs']}/{planted_result['total']}"
            if planted_result is not None
            else ""
        )
        print(
            f"Eval ({eval_result['session_cases']} cases): "
            f"false_corrections={len(eval_result['false_corrections'])}{planted_str}, "
            f"confirmed_true={ct['confirmed']}/{ct['matched_true']} (total {ct['total_true']}), "
            f"wrong_confirmations={len(eval_result['wrong_confirmations'])}, "
            f"missed={len(eval_result['missed'])}, "
            f"unlabelled={len(eval_result['unlabelled'])}"
        )
        for fc in eval_result["false_corrections"]:
            print(f"  FALSE CORRECTION [{fc['clock']} TOP {fc['item']} truth={fc['truth']}]: {fc['statement']}")
        for ul in eval_result["unlabelled"]:
            print(f"  UNLABELLED [{ul['clock']} TOP {ul['item']} {ul['verdict']}]: {ul['quote']}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
