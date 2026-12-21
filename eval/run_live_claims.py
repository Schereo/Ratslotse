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
import json
import math
import os
import re
import sys
import time
from concurrent.futures import ThreadPoolExecutor
from datetime import datetime
from pathlib import Path
from typing import Any

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from dotenv import load_dotenv  # noqa: E402

load_dotenv(ROOT / ".env")

from council import claim_check, item_brief, livetracker  # noqa: E402
from council.store import CouncilStore  # noqa: E402
from kern import llm  # noqa: E402

CASES_FILE = ROOT / "eval" / "cases_live_claims.json"
GATE_MEASURE_THRESHOLDS: tuple[float, ...] = (0.3, 0.5, 0.7)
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


def build_windows(entries: list[dict[str, Any]], window_seconds: int) -> list[dict[str, Any]]:
    """Group consecutive transcript lines into windows of about ``window_seconds``."""
    windows: list[dict[str, Any]] = []
    i = 0
    n = len(entries)
    while i < n:
        start_t = entries[i]["at_seconds"]
        j = i + 1
        while j < n and entries[j]["at_seconds"] - start_t < window_seconds:
            j += 1
        chunk = entries[i:j]
        ctx = entries[max(0, i - 2):i]
        windows.append({
            "clock": chunk[0]["clock"],
            "clock_s": chunk[0]["clock_s"],
            "t_from": chunk[0]["at_seconds"],
            "t_to": chunk[-1]["at_seconds"],
            "text": "\n".join(e["text"] for e in chunk),
            "context_before": "\n".join(e["text"] for e in ctx),
        })
        i = j
    return windows


def state_at(events: list[dict[str, Any]], t: int) -> tuple[str | None, str | None, str | None]:
    """Return ``(item_number, speaker, party)`` active at second ``t`` since recording start."""
    top_events = [e for e in events if e.get("kind") == "top" and int(e.get("at_seconds") or 0) <= t]
    if not top_events:
        return None, None, None
    current = top_events[-1]
    item = livetracker.norm_top(current.get("item_number"))
    item_started = int(current.get("at_seconds") or 0)
    # Walk back over consecutive duplicate top events for the same item so a repeated
    # call event does not hide a speaker who already took the floor.
    for ev in reversed(top_events[:-1]):
        if livetracker.norm_top(ev.get("item_number")) == item:
            item_started = int(ev.get("at_seconds") or 0)
        else:
            break

    speaker: str | None = None
    party: str | None = None
    for ev in events:
        at = int(ev.get("at_seconds") or 0)
        if at > t:
            break
        if ev.get("kind") == "speaker" and at >= item_started and ev.get("speaker"):
            speaker = ev.get("speaker")
            party = ev.get("party")
    return item, speaker, party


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
        f"- Zeit bis zum Urteil (ms): p50={summary['verdict_latency_ms']['p50']}, "
        f"p90={summary['verdict_latency_ms']['p90']}",
        f"- Modellkosten (USD): {summary['cost'].get('usd', 0.0):.4f} "
        f"({summary['cost'].get('calls_mit', 0)} Aufrufe mit Preis, "
        f"{summary['cost'].get('calls_ohne', 0)} ohne)",
    ]
    if lat_by_verdict:
        lines.append("- Latenz je Urteil (ms):")
        for v in VERDICT_ORDER:
            if v not in lat_by_verdict:
                continue
            lv = lat_by_verdict[v]
            lines.append(
                f"  - `{v}` (n={lv['count']}): Check p50={lv['check_ms']['p50']} / p90={lv['check_ms']['p90']}, "
                f"bis Urteil p50={lv['verdict_ms']['p50']} / p90={lv['verdict_ms']['p90']}"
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
        lines.extend([
            f"- Gold-Abgleich (`eval/cases_live_claims.json`, {ev['session_cases']} Fälle):",
            f"  - Fehlkorrekturen (`false_corrections`): **{len(false_corrs)}**",
            f"  - Bestätigte wahre Fälle (`confirmed_true`): "
            f"{ct.get('confirmed', 0)}/{ct.get('matched_true', 0)} gematchte "
            f"(gesamt {ct.get('total_true', 0)})",
            f"  - Falsche Bestätigungen (`wrong_confirmations`): {len(wrong_confs)}",
            f"  - Verpasste Fälle (`missed`): {len(missed)}",
            f"  - Unbewertete Behauptungen (`unlabelled`): {len(unlabelled)}",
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


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(
        description=__doc__,
        formatter_class=argparse.RawDescriptionHelpFormatter,
    )
    parser.add_argument("transcript", type=Path, help="Path to transcript text file")
    parser.add_argument("--from", dest="time_from", help="Start clock time (HH:MM or HH:MM:SS)")
    parser.add_argument("--to", dest="time_to", help="End clock time (HH:MM or HH:MM:SS)")
    parser.add_argument("--limit", type=int, default=20, help="Max windows sent to detect (default: 20)")
    parser.add_argument("--window", type=int, default=30, help="Target window size in seconds (default: 30)")
    parser.add_argument("--dry", action="store_true", help="Report windows, candidates, items and briefs without model calls")
    parser.add_argument("--detect-model", default=claim_check.DETECT_MODEL, help="Model for claim detection")
    parser.add_argument("--check-model", default=claim_check.CHECK_MODEL, help="Model for claim checking")
    parser.add_argument("--check-effort", default=claim_check.CHECK_EFFORT, help="Reasoning effort for check (none, low, default, …)")
    parser.add_argument("--confirm-model", default=claim_check.CONFIRM_MODEL, help="Second-opinion model for differs")
    parser.add_argument("--confirm-effort", default=claim_check.CONFIRM_EFFORT, help="Reasoning effort for confirm (none, low, default, …)")
    parser.add_argument("--gate", choices=("off", "measure", "on"), default="off", help="Decisions-API gate mode before detect (default: off)")
    parser.add_argument("--gate-threshold", type=float, default=0.5, help="Minimum gate score in --gate on mode (default: 0.5)")
    parser.add_argument("--gate-model", default=claim_check.GATE_MODEL, help="Model for Decisions-API gate")
    parser.add_argument("--out", type=Path, help="Output directory (default: ~/.cache/ratslotse/live-claims/<ksinr>-<ts>/)")
    args = parser.parse_args(argv)

    meta, entries = parse_transcript(args.transcript)
    ksinr = meta["ksinr"]
    start_s = meta["start_seconds"]

    all_windows = build_windows(entries, max(1, args.window))
    from_s = parse_clock(args.time_from) if args.time_from else None
    to_s = parse_clock(args.time_to) if args.time_to else None
    if from_s is not None and from_s < start_s:
        from_s += 86400
    if to_s is not None and to_s < start_s:
        to_s += 86400

    windows = [
        w for w in all_windows
        if (from_s is None or w["clock_s"] >= from_s)
        and (to_s is None or w["clock_s"] <= to_s)
    ]

    db_path = Path(os.environ.get("COUNCIL_DB") or ROOT / "data" / "council.sqlite")
    store = CouncilStore(db_path, einmal=True)
    try:
        t0 = time.perf_counter()
        briefs = item_brief.build_session(store, ksinr)
        brief_ms = round((time.perf_counter() - t0) * 1000)
        events = store.live_events(ksinr)
    finally:
        store.close()

    assignments: list[dict[str, Any]] = []
    for w in windows:
        item, speaker, party = state_at(events, w["t_from"])
        brief = briefs.get(item) if item else None
        assignments.append({
            "window": w,
            "item": item,
            "speaker": speaker,
            "party": party,
            "brief": brief,
            "brief_chars": _brief_chars(brief) if brief else 0,
            "candidate": claim_check.is_candidate(w["text"]),
        })

    if args.dry:
        _print_dry_report(meta, briefs, brief_ms, windows, assignments, args.limit)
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
        if not a["candidate"] or a["item"] is None:
            continue
        if detect_calls >= args.limit:
            break
        w = a["window"]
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
            if args.gate == "on" and gate_score is not None and gate_score < args.gate_threshold:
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
                checked_rows.append({
                    "clock": w["clock"],
                    "item": a["item"],
                    "speaker": a["speaker"],
                    "party": a["party"],
                    "quote": claim["quote"],
                    "statement": claim["statement"],
                    "kind": claim["kind"],
                    "verdict": res["verdict"],
                    "guard": res["guard"],
                    "source": res["source"],
                    "note": res["note"],
                    "raw": res["raw"],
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

    eval_result = evaluate_cases(ksinr, checked_rows, load_cases())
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
    if eval_result["session_cases"]:
        ct = eval_result["confirmed_true"]
        print(
            f"Eval ({eval_result['session_cases']} cases): "
            f"false_corrections={len(eval_result['false_corrections'])}, "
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
