#!/usr/bin/env python3
"""Themenseiten-Zuordnung: Misst, ob eine Frage im Frageblock einer Themenseite wirklich deren Thema meint.

Compares two paths against the hand-labelled cases in
``eval/cases_themenseite_zuordnung.json`` without needing a database (the
curated dossier registry lives in code, ``council/themenakten.py``):

- ``--weg entscheidung`` (default): OpenRouter's Decisions API via
  ``kern.llm.decide`` (default model ``typesafe/jev-1.16``).
- ``--weg llm``: the short LLM analysis alone, ``council.qa.analyse_topic_question(decide_first=False)``.
- ``--weg beides``: what the page does — the decision first, the LLM analysis where the
  decision passes (undecided, unclear, a party question, an error); reports the share of each.

Offline smoke run without network calls::

    .venv/bin/python eval/run_themenseite_zuordnung.py --stub
    .venv/bin/python eval/run_themenseite_zuordnung.py --weg llm --stub

This script never writes benchmark runs under ``eval/runs/``; pass
``--json <path>`` to save raw results.
"""
from __future__ import annotations

import argparse
import hashlib
import json
import math
import random
import sys
import time
from pathlib import Path
from typing import Any

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))

from dotenv import load_dotenv

load_dotenv()

from council import qa, themenakten  # noqa: E402
from council.themenakten_modell import Themenakte  # noqa: E402
from kern import llm, usage  # noqa: E402

CASES_PATH = Path(__file__).with_name("cases_themenseite_zuordnung.json")
DEFAULT_DECISION_MODEL = qa.TOPIC_DECISION_MODEL
DECISION_FEATURE = "qa_topic_decision"
LLM_FEATURE = "qa_analysis"
VALID_KINDS = ("money", "history", "party", "topic")


# --------------------------------------------------------------------------- #
# Decision state and questions: production's own wording
# --------------------------------------------------------------------------- #

def _dossier_parts(dossier: Themenakte) -> list[str]:
    """Chapter titles and subtopic labels — same order as ``themenakten.screen_summary``."""
    return list(dict.fromkeys(
        [ch.title for ch in dossier.chapters] + [st.label for st in dossier.subtopics]
    ))


def _dossier_topic_line(dossier: Themenakte) -> str:
    return " — ".join(t for t in (dossier.title, dossier.description) if t)


def build_decision_input(
    dossier: Themenakte,
    question: str,
    history: list[dict[str, Any]] | None = None,
) -> tuple[dict[str, Any], dict[str, dict[str, Any]]]:
    """Build ``(state, questions)`` for ``kern.llm.decide`` on a topic page.

    The wording lives in ``council.qa.topic_decision_request`` — the measurement
    asks exactly what production asks.
    """
    return qa.topic_decision_request(
        question, topic=_dossier_topic_line(dossier), parts=_dossier_parts(dossier), verlauf=history)


# --------------------------------------------------------------------------- #
# Loading, runners and offline stub
# --------------------------------------------------------------------------- #

def load_cases(
    path: Path = CASES_PATH,
    *,
    seite: str | None = None,
    limit: int | None = None,
) -> list[dict[str, Any]]:
    raw = json.loads(path.read_text(encoding="utf-8"))
    if not isinstance(raw, list):
        raise ValueError(f"{path}: expected a JSON array of cases")

    cases: list[dict[str, Any]] = []
    for item in raw:
        slug = str(item.get("slug") or "")
        if themenakten.get_dossier_by_page_slug(slug) is None:
            raise ValueError(f"{item.get('id')}: unknown page slug {slug!r}")
        if seite and slug != seite:
            continue
        cases.append(item)

    if seite and not cases:
        known = ", ".join(sorted(themenakten.THEMENAKTEN))
        raise ValueError(f"Unknown or empty --seite {seite!r} (known: {known})")

    if limit is not None:
        if limit < 1:
            raise ValueError("--limit must be at least 1")
        per_page: dict[str, int] = {}
        limited: list[dict[str, Any]] = []
        for item in cases:
            slug = str(item["slug"])
            seen = per_page.get(slug, 0)
            if seen < limit:
                limited.append(item)
                per_page[slug] = seen + 1
        cases = limited

    return cases


def _stub_answers(case: dict[str, Any]) -> dict[str, dict[str, Any]]:
    """Deterministic noisy answers from labels so ``--stub`` exercises every report section."""
    seed = int(hashlib.sha256(str(case["id"]).encode("utf-8")).hexdigest()[:8], 16)
    rng = random.Random(seed)
    on_topic = bool(case["on_topic"])
    borderline = bool(case.get("borderline"))
    unclear = bool(case.get("unclear"))

    if unclear:
        p_on = round(rng.uniform(0.08, 0.35), 3)
        p_unclear = round(rng.uniform(0.78, 0.96) if rng.random() > 0.2 else rng.uniform(0.32, 0.45), 3)
    elif borderline:
        # Borderline cases land across the undecided band and occasionally flip.
        p_on = round(rng.uniform(0.28, 0.78) if on_topic else rng.uniform(0.20, 0.72), 3)
        p_unclear = round(rng.uniform(0.01, 0.09), 3)
    elif on_topic:
        roll = rng.random()
        if roll < 0.04:
            p_on = round(rng.uniform(0.14, 0.24), 3)
        elif roll < 0.12:
            p_on = round(rng.uniform(0.32, 0.56), 3)
        else:
            p_on = round(rng.uniform(0.76, 0.98), 3)
        p_unclear = round(rng.uniform(0.55, 0.66) if rng.random() < 0.02 else rng.uniform(0.01, 0.08), 3)
    else:
        roll = rng.random()
        if roll < 0.04:
            p_on = round(rng.uniform(0.64, 0.78), 3)
        elif roll < 0.14:
            p_on = round(rng.uniform(0.28, 0.54), 3)
        else:
            p_on = round(rng.uniform(0.02, 0.22), 3)
        p_unclear = round(rng.uniform(0.01, 0.10), 3)

    expected_kind = case.get("kind")
    if isinstance(expected_kind, str) and expected_kind in VALID_KINDS:
        if rng.random() < 0.12:
            alternatives = [k for k in VALID_KINDS if k != expected_kind]
            pred_kind = rng.choice(alternatives)
        else:
            pred_kind = expected_kind
    else:
        pred_kind = rng.choice(VALID_KINDS)

    return {
        "zum_thema": {"type": "noul", "noul": p_on},
        "typ": {"type": "choice", "choice": pred_kind},
        "unklar": {"type": "noul", "noul": p_unclear},
    }


def _run_case_entscheidung(
    case: dict[str, Any],
    dossier: Themenakte,
    *,
    modell: str,
    schwelle: float,
    stub: bool,
) -> dict[str, Any]:
    state, questions = build_decision_input(dossier, case["question"], case.get("history"))
    t0 = time.perf_counter()
    error: str | None = None
    answers: dict[str, dict[str, Any]] = {}
    try:
        if stub:
            answers = _stub_answers(case)
        else:
            answers = llm.decide(
                model=modell,
                state=state,
                questions=questions,
                _feature=DECISION_FEATURE,
            )
    except llm.EntscheidungFehler as exc:
        error = str(exc)
    latency_ms = round((time.perf_counter() - t0) * 1000.0, 2)

    raw_on = (answers.get("zum_thema") or {}).get("noul")
    prob_on = float(raw_on) if isinstance(raw_on, (int, float)) else None
    raw_kind = (answers.get("typ") or {}).get("choice")
    pred_kind = str(raw_kind) if isinstance(raw_kind, str) and raw_kind else None
    raw_unklar = (answers.get("unklar") or {}).get("noul")
    prob_unklar = float(raw_unklar) if isinstance(raw_unklar, (int, float)) else None

    if error is None and prob_on is None:
        error = "missing zum_thema answer"

    pred_on = (prob_on >= schwelle) if prob_on is not None else None
    pred_unklar = (prob_unklar >= 0.5) if prob_unklar is not None else False

    return {
        "id": case["id"],
        "slug": case["slug"],
        "question": case["question"],
        "on_topic": bool(case["on_topic"]),
        "kind": case.get("kind"),
        "borderline": bool(case.get("borderline")),
        "unclear": bool(case.get("unclear")),
        "pred_on_topic": pred_on,
        "prob_on_topic": prob_on,
        "pred_kind": pred_kind,
        "pred_unklar": pred_unklar,
        "prob_unklar": prob_unklar,
        "latency_ms": latency_ms,
        "failed": error is not None,
        "error": error,
    }


def _run_case_llm(
    case: dict[str, Any],
    dossier: Themenakte,
    *,
    modell: str,
    stub: bool,
    decide_first: bool = False,
) -> dict[str, Any]:
    topic = _dossier_topic_line(dossier)
    parts = _dossier_parts(dossier)
    history = case.get("history") or []
    t0 = time.perf_counter()
    error: str | None = None
    result: dict[str, Any] | None = None
    if stub:
        ans = _stub_answers(case)
        prob_on = float(ans["zum_thema"]["noul"])
        prob_unklar = float(ans["unklar"]["noul"])
        result = {
            "on_topic": prob_on >= 0.5,
            "kind": ans["typ"]["choice"],
            "unklar": prob_unklar >= 0.5,
        }
    else:
        result = qa.analyse_topic_question(
            case["question"],
            topic=topic,
            parts=parts,
            verlauf=history,
            model=modell,
            decide_first=decide_first,
        )
        if result is None:
            error = "analyse_topic_question returned None"
    latency_ms = round((time.perf_counter() - t0) * 1000.0, 2)

    pred_on = bool(result.get("on_topic")) if result is not None else None
    pred_kind = str(result.get("kind")) if result is not None and result.get("kind") else None
    pred_unklar = bool(result.get("unklar")) if result is not None else False

    return {
        "id": case["id"],
        "slug": case["slug"],
        "question": case["question"],
        "on_topic": bool(case["on_topic"]),
        "kind": case.get("kind"),
        "borderline": bool(case.get("borderline")),
        "unclear": bool(case.get("unclear")),
        "pred_on_topic": pred_on,
        "prob_on_topic": None,
        "pred_kind": pred_kind,
        "pred_unklar": pred_unklar,
        "prob_unklar": None,
        "weg": (result or {}).get("weg"),
        "latency_ms": latency_ms,
        "failed": error is not None,
        "error": error,
    }


# --------------------------------------------------------------------------- #
# Aggregation and reporting
# --------------------------------------------------------------------------- #

def _percentile(values: list[float], pct: float) -> float | None:
    if not values:
        return None
    ordered = sorted(values)
    if len(ordered) == 1:
        return ordered[0]
    rank = (pct / 100.0) * (len(ordered) - 1)
    lo = math.floor(rank)
    hi = math.ceil(rank)
    if lo == hi:
        return ordered[lo]
    frac = rank - lo
    return ordered[lo] + frac * (ordered[hi] - ordered[lo])


def _summarize_group(
    rows: list[dict[str, Any]],
    *,
    weg: str,
    unten: float,
    oben: float,
) -> dict[str, Any]:
    clear_rows = [r for r in rows if not r["unclear"] and not r["borderline"]]
    border_rows = [r for r in rows if not r["unclear"] and r["borderline"]]

    def _on_topic_stats(subset: list[dict[str, Any]]) -> dict[str, Any]:
        right = sum(
            1 for r in subset
            if not r["failed"] and r["pred_on_topic"] is r["on_topic"]
        )
        wrong = len(subset) - right
        return {"n": len(subset), "right": right, "wrong": wrong}

    on_topic_rows = [r for r in rows if r["on_topic"] and not r["unclear"]]
    kind_right = sum(
        1 for r in on_topic_rows
        if not r["failed"] and r["pred_kind"] == r["kind"]
    )
    kind_wrong = len(on_topic_rows) - kind_right

    unclear_rows = [r for r in rows if r["unclear"]]
    other_rows = [r for r in rows if not r["unclear"]]
    unclear_caught = sum(1 for r in unclear_rows if not r["failed"] and r["pred_unklar"])
    unclear_fp = sum(1 for r in other_rows if not r["failed"] and r["pred_unklar"])

    latencies = [float(r["latency_ms"]) for r in rows]
    failed = sum(1 for r in rows if r["failed"])

    bands: dict[str, Any] | None = None
    if weg == "entscheidung":
        eval_rows = [r for r in rows if not r["unclear"]]
        off_band: list[dict[str, Any]] = []
        mid_band: list[dict[str, Any]] = []
        on_band: list[dict[str, Any]] = []
        missing = 0
        for r in eval_rows:
            p = r["prob_on_topic"]
            if r["failed"] or p is None:
                missing += 1
            elif p < unten:
                off_band.append(r)
            elif p >= oben:
                on_band.append(r)
            else:
                mid_band.append(r)
        off_wrong = sum(1 for r in off_band if r["on_topic"])
        on_wrong = sum(1 for r in on_band if not r["on_topic"])
        decided = len(off_band) + len(on_band)
        decided_wrong = off_wrong + on_wrong
        decided_clear_wrong = (
            sum(1 for r in off_band if r["on_topic"] and not r["borderline"])
            + sum(1 for r in on_band if not r["on_topic"] and not r["borderline"])
        )
        bands = {
            "n": len(eval_rows),
            "off": len(off_band),
            "off_wrong": off_wrong,
            "undecided": len(mid_band),
            "on": len(on_band),
            "on_wrong": on_wrong,
            "missing": missing,
            "decided": decided,
            "decided_wrong": decided_wrong,
            "decided_clear_wrong": decided_clear_wrong,
        }

    return {
        "n": len(rows),
        "clear": _on_topic_stats(clear_rows),
        "borderline": _on_topic_stats(border_rows),
        "kind": {"n": len(on_topic_rows), "right": kind_right, "wrong": kind_wrong},
        "unklar": {
            "n_unclear": len(unclear_rows),
            "caught": unclear_caught,
            "n_other": len(other_rows),
            "false_positives": unclear_fp,
        },
        "bands": bands,
        "latency_ms": {
            "p50": round(_percentile(latencies, 50) or 0.0, 2),
            "p90": round(_percentile(latencies, 90) or 0.0, 2),
            "max": round(max(latencies), 2) if latencies else 0.0,
        },
        "failed": failed,
    }


def _pct(num: int, den: int) -> str:
    return f"{num / den:6.1%}" if den else "    — "


def _print_report(report: dict[str, Any]) -> None:
    meta = report["meta"]
    stub_tag = " [STUB]" if meta["stub"] else ""
    print(f"Themenseiten-Zuordnung — Weg: {meta['weg']}{stub_tag}, Modell: {meta['modell']}")
    header = f"Fälle: {meta['cases']}"
    if meta["weg"] == "entscheidung":
        header += (
            f"  |  Schwelle: {meta['schwelle']:.2f}"
            f"  |  Bänder: <{meta['unten']:.2f} / {meta['unten']:.2f}–{meta['oben']:.2f} / ≥{meta['oben']:.2f}"
        )
    print(header)
    print()

    pages = list(report["by_page"].items())
    sections = [*pages, ("GESAMT", report["total"])]

    print("1) Zum Thema (ohne unklare Eingaben):")
    print(f"  {'Seite':<30} {'Klar (✓/✗)':>22}   {'Grenzfall (✓/✗)':>22}")
    for name, s in sections:
        cl = s["clear"]
        bl = s["borderline"]
        if name == "GESAMT":
            print("  " + "-" * 79)
        print(
            f"  {name:<30} "
            f"{cl['right']:>3}✓ {cl['wrong']:>2}✗ ({_pct(cl['right'], cl['n'])})   "
            f"{bl['right']:>3}✓ {bl['wrong']:>2}✗ ({_pct(bl['right'], bl['n'])})"
        )

    wrong_rows = [
        r for r in report["rows"]
        if not r["unclear"] and (r["failed"] or r["pred_on_topic"] is not r["on_topic"])
    ]
    print(f"\n   Falsche Einordnungen ({len(wrong_rows)}):")
    if not wrong_rows:
        print("   (keine)")
    else:
        for r in wrong_rows:
            tag = "[Grenzfall] " if r["borderline"] else ""
            label = "on" if r["on_topic"] else "off"
            if r["failed"]:
                prob_txt = f"FEHLER: {r['error']}"
            elif r["prob_on_topic"] is not None:
                prob_txt = f"p={r['prob_on_topic']:.3f}"
            else:
                prob_txt = f"pred={'on' if r['pred_on_topic'] else 'off'}"
            print(f"   - {r['id']:<15} label={label:<3} {prob_txt:<9} {tag}{r['question']}")

    if meta["weg"] == "entscheidung":
        print(
            f"\n2) Schwellen-Bänder (< {meta['unten']:.2f} fremd | dazwischen offen → LLM "
            f"| ≥ {meta['oben']:.2f} zum Thema):"
        )
        print(
            f"  {'Seite':<30} {'Fremd':>9} {'Offen':>7} {'Thema':>9} "
            f"{'Entsch. falsch':>19} {'davon klar':>12}"
        )
        for name, s in sections:
            b = s["bands"]
            assert b is not None
            if name == "GESAMT":
                print("  " + "-" * 90)
            print(
                f"  {name:<30} "
                f"{b['off']:>3} ({b['off_wrong']}✗) "
                f"{b['undecided']:>5}   "
                f"{b['on']:>3} ({b['on_wrong']}✗) "
                f"{b['decided_wrong']:>4}/{b['decided']:<3} ({_pct(b['decided_wrong'], b['decided'])}) "
                f"{b['decided_clear_wrong']:>10}"
            )

    sec_num = 3 if meta["weg"] == "entscheidung" else 2
    print(f"\n{sec_num}) Fragetyp (kind, nur on-topic) & Unklar:")
    print(f"  {'Seite':<30} {'kind (✓/✗)':>22}   {'unklar erkannt':>15} {'unklar Fehlalarm':>18}")
    for name, s in sections:
        k = s["kind"]
        u = s["unklar"]
        if name == "GESAMT":
            print("  " + "-" * 90)
        print(
            f"  {name:<30} "
            f"{k['right']:>3}✓ {k['wrong']:>2}✗ ({_pct(k['right'], k['n'])})   "
            f"{u['caught']:>6}/{u['n_unclear']:<3}      "
            f"{u['false_positives']:>6}/{u['n_other']:<3}"
        )

    print(f"\n{sec_num + 1}) Latenz (ms), Ausfälle & Kosten:")
    print(f"  {'Seite':<30} {'p50':>8} {'p90':>8} {'max':>8} {'Ausfälle':>10}")
    for name, s in sections:
        lat = s["latency_ms"]
        if name == "GESAMT":
            print("  " + "-" * 68)
        print(
            f"  {name:<30} {lat['p50']:>8.1f} {lat['p90']:>8.1f} {lat['max']:>8.1f} {s['failed']:>10}"
        )

    wege = [r.get("weg") for r in report["rows"] if r.get("weg")]
    if wege:
        print("  Weg: " + ", ".join(f"{w} {wege.count(w)}" for w in dict.fromkeys(wege)))
    cost = report["cost"]
    if cost is None:
        print("  Kosten: — (nicht gemeldet)")
    else:
        suffix = f" (Untergrenze, {cost['ohne_kosten']} Aufrufe ohne Kostenangabe)" if cost["ohne_kosten"] else ""
        print(
            f"  Kosten: ${cost['cost_usd']:.6f} ({cost['cost_usd'] * 100:.4f} ct) "
            f"über {cost['calls']} Aufrufe{suffix}"
        )


def run(
    cases: list[dict[str, Any]],
    *,
    weg: str,
    modell: str,
    schwelle: float,
    unten: float,
    oben: float,
    stub: bool,
) -> dict[str, Any]:
    if weg != "entscheidung" and not stub:
        qa._ANALYSE_CACHE.clear()  # noqa: SLF001

    marke = usage.jetzt_utc() if not stub else None
    rows: list[dict[str, Any]] = []
    for case in cases:
        dossier = themenakten.get_dossier_by_page_slug(case["slug"])
        assert dossier is not None
        if weg == "entscheidung":
            row = _run_case_entscheidung(
                case, dossier, modell=modell, schwelle=schwelle, stub=stub
            )
        else:
            row = _run_case_llm(case, dossier, modell=modell, stub=stub, decide_first=weg == "beides")
        rows.append(row)

    cost: dict[str, Any] | None = None
    if marke is not None:
        features = {"entscheidung": (DECISION_FEATURE,), "llm": (LLM_FEATURE,)}.get(weg, (DECISION_FEATURE, LLM_FEATURE))
        teile = [usage.seit(f, marke) for f in features]
        rec = {k: sum(t[k] for t in teile) for k in ("calls", "cost_usd", "ohne_kosten", "prompt_tokens", "completion_tokens")}
        if rec["calls"] > 0 and (rec["cost_usd"] > 0 or rec["ohne_kosten"] < rec["calls"]):
            cost = {
                "calls": rec["calls"],
                "cost_usd": round(float(rec["cost_usd"]), 8),
                "ohne_kosten": rec["ohne_kosten"],
                "prompt_tokens": rec["prompt_tokens"],
                "completion_tokens": rec["completion_tokens"],
            }

    slugs = list(dict.fromkeys(r["slug"] for r in rows))
    by_page = {
        slug: _summarize_group(
            [r for r in rows if r["slug"] == slug],
            weg=weg, unten=unten, oben=oben,
        )
        for slug in slugs
    }
    total = _summarize_group(rows, weg=weg, unten=unten, oben=oben)

    return {
        "meta": {
            "weg": weg,
            "modell": modell,
            "stub": stub,
            "cases": len(rows),
            "schwelle": schwelle,
            "unten": unten,
            "oben": oben,
        },
        "by_page": by_page,
        "total": total,
        "cost": cost,
        "rows": rows,
    }


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(
        description="Misst die Themenseiten-Zuordnung (Entscheidungsmodell vs. LLM-Baseline)."
    )
    ap.add_argument(
        "--weg", choices=("entscheidung", "llm", "beides"), default="entscheidung",
        help="Auswertungsweg (Vorgabe: entscheidung)",
    )
    ap.add_argument(
        "--modell", default=None,
        help=f"Modellname (Vorgabe: {DEFAULT_DECISION_MODEL} für entscheidung, {qa.EXPAND_MODEL} für llm)",
    )
    ap.add_argument(
        "--schwelle", type=float, default=0.5,
        help="Schwelle für on-topic beim Entscheidungsweg (Vorgabe: 0.5)",
    )
    ap.add_argument(
        "--unten", type=float, default=0.25,
        help="Untere Grenze der Schwellen-Bänder: darunter = fremdes Thema (Vorgabe: 0.25)",
    )
    ap.add_argument(
        "--oben", type=float, default=0.6,
        help="Obere Grenze der Schwellen-Bänder: ab hier = zum Thema (Vorgabe: 0.6)",
    )
    ap.add_argument("--limit", type=int, default=None, help="Erste N Fälle je Seite")
    ap.add_argument("--seite", default=None, help="Nur eine Themenseite (Slug)")
    ap.add_argument("--json", dest="json_out", type=Path, default=None,
                    help="Rohergebnis zusätzlich als JSON schreiben")
    ap.add_argument("--stub", action="store_true",
                    help="Ohne Netz mit deterministischem Test-Stub ausführen")
    args = ap.parse_args(argv)

    if args.unten > args.oben:
        ap.error("--unten darf nicht größer als --oben sein")

    modell = args.modell or (DEFAULT_DECISION_MODEL if args.weg == "entscheidung" else qa.EXPAND_MODEL)
    cases = load_cases(CASES_PATH, seite=args.seite, limit=args.limit)
    report = run(
        cases,
        weg=args.weg,
        modell=modell,
        schwelle=args.schwelle,
        unten=args.unten,
        oben=args.oben,
        stub=args.stub,
    )
    _print_report(report)
    if args.json_out is not None:
        args.json_out.parent.mkdir(parents=True, exist_ok=True)
        args.json_out.write_text(
            json.dumps(report, ensure_ascii=False, indent=2) + "\n",
            encoding="utf-8",
        )
        print(f"\nRohergebnis geschrieben → {args.json_out}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
