#!/usr/bin/env python3
"""The ledger of an improvement loop: budget, rounds, verdicts.

An improvement loop (``eval/SCHLEIFE.md``) measures several times in a row.
The cost brake of the measuring runs (``eval/kostenbremse.py``) caps one run;
nothing capped a loop, and Tim's rule is to ask from about one dollar. So a
loop starts with a budget he has approved, every measurement is booked here,
and ``darf`` refuses the next one when the budget would be exceeded.

The ledger is one JSON file per loop under ``eval/schleifen/`` and goes into
the pull request of an accepted change — it is the record of what was tried,
including what was dropped.

Usage::

    python eval/schleife.py start dez-suche --budget 5 --weg ask --ziel "Kontext-Recall der Fehlfälle"
    python eval/schleife.py darf dez-suche --kosten 0.6
    python eval/schleife.py runde dez-suche --aenderung "…" --zweig <branch> \\
        --basis a1.json a2.json --kandidat b1.json b2.json [--lesewert]
    python eval/schleife.py stand dez-suche
"""
from __future__ import annotations

import argparse
import json
import re
import subprocess
import sys
from datetime import datetime
from pathlib import Path
from typing import Any

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))

from eval import gold_urteil  # noqa: E402

LEDGERS = ROOT / "eval" / "schleifen"

#: What one answer of "Frag den Rat" costs besides the judge. The ask runner
#: only sees the judge's calls; the answer is written by the service. Measured
#: on the local stand over the loop of 19./20.12.2026: 3,282 answers with
#: analysis and follow-up search, 11.38 $ (``llm_usage``).
ASK_ANSWER_USD = 0.0035


def _path(name: str) -> Path:
    if not re.fullmatch(r"[a-z0-9-]{1,40}", name):
        raise SystemExit("Name der Schleife: Kleinbuchstaben, Ziffern, Bindestrich.")
    return LEDGERS / f"{name}.json"


def _read(name: str) -> dict[str, Any]:
    path = _path(name)
    if not path.exists():
        raise SystemExit(f"Keine Schleife „{name}“ — erst `start`.")
    return json.loads(path.read_text(encoding="utf-8"))


def _write(ledger: dict[str, Any]) -> None:
    LEDGERS.mkdir(parents=True, exist_ok=True)
    _path(ledger["name"]).write_text(json.dumps(ledger, ensure_ascii=False, indent=1) + "\n",
                                     encoding="utf-8")


def spent(ledger: dict[str, Any]) -> float:
    return round(sum(m["usd"] for m in ledger["measurements"]), 4)


def run_cost(path: Path) -> float:
    """What a result file cost: the booked sum of the run, plus the answers of
    "Frag den Rat", which the runner does not see."""
    loaded: Any = json.loads(path.read_text(encoding="utf-8"))
    cases = loaded if isinstance(loaded, list) else loaded["cases"]
    booked = 0.0 if isinstance(loaded, list) else float(loaded.get("kosten_usd") or 0.0)
    answers = sum(1 for c in cases if c.get("antwort")) * ASK_ANSWER_USD
    return round(booked + answers, 4)


def book(ledger: dict[str, Any], paths: list[Path]) -> float:
    """Book result files once each (a baseline is reused across rounds)."""
    known = {m["file"] for m in ledger["measurements"]}
    added = 0.0
    for path in paths:
        if path.name in known:
            continue
        usd = run_cost(path)
        ledger["measurements"].append({"file": path.name, "usd": usd})
        added += usd
    return round(added, 4)


def _commit() -> str | None:
    done = subprocess.run(["git", "rev-parse", "--short=9", "HEAD"], cwd=ROOT,
                          capture_output=True, text=True)
    return done.stdout.strip() or None


def start(name: str, budget: float, path_kind: str, goal: str) -> None:
    if _path(name).exists():
        raise SystemExit(f"Die Schleife „{name}“ gibt es schon.")
    _write({"name": name, "started": datetime.now().isoformat(timespec="seconds"),
            "budget_usd": budget, "weg": path_kind, "goal": goal,
            "measurements": [], "rounds": []})
    print(f"Schleife „{name}“: Budget {budget:.2f} $, Weg {path_kind}.")


def allowed(name: str, usd: float) -> bool:
    ledger = _read(name)
    left = ledger["budget_usd"] - spent(ledger)
    ok = usd <= left + 1e-9
    print(f"Schleife „{name}“: {spent(ledger):.2f} $ von {ledger['budget_usd']:.2f} $ gebucht, "
          f"{left:.2f} $ frei — die nächste Messung ({usd:.2f} $) "
          f"{'passt' if ok else 'passt NICHT: anhalten und Tim fragen'}.")
    return ok


def round_(name: str, change: str, branch: str | None, base: list[Path], cand: list[Path],
           with_reading_value: bool) -> None:
    ledger = _read(name)
    base_runs = [gold_urteil.load(p) for p in base]
    cand_runs = [gold_urteil.load(p) for p in cand]
    reading_base = gold_urteil.reading_values(base_runs) if with_reading_value else None
    reading_cand = gold_urteil.reading_values(cand_runs) if with_reading_value else None
    result = gold_urteil.compare(base_runs, cand_runs, gold_urteil.parts(),
                                    reading_base, reading_cand)
    print(gold_urteil.render(result))
    added = book(ledger, base + cand)
    if with_reading_value:
        # The reading-value judge is asked here, not in the runs (cached texts cost nothing).
        from kern import llm
        judge_usd = round(float(llm.session_cost().get("usd") or 0.0), 4)
        if judge_usd:
            ledger["measurements"].append({"file": f"lesewert-runde-{len(ledger['rounds']) + 1}",
                                           "usd": judge_usd})
            added = round(added + judge_usd, 4)
    ledger["rounds"].append({
        "n": len(ledger["rounds"]) + 1, "when": datetime.now().isoformat(timespec="seconds"),
        "change": change, "branch": branch, "commit": _commit(),
        "base": [p.name for p in base], "candidate": [p.name for p in cand],
        "verdict": result["verdict"], "reasons": result["reasons"],
        "measures": {part: {key: {k: (round(v, 4) if isinstance(v, float) else v)
                                  for k, v in m.items()}
                            for key, m in data["measures"].items()}
                     for part, data in result["parts"].items()},
        "usd": added,
    })
    _write(ledger)
    print(f"\nRunde {len(ledger['rounds'])} gebucht: {added:.2f} $ neu, "
          f"{spent(ledger):.2f} $ von {ledger['budget_usd']:.2f} $.")


def status(name: str) -> None:
    ledger = _read(name)
    print(f"Schleife „{name}“ ({ledger['weg']}) — {ledger['goal']}")
    print(f"Budget {ledger['budget_usd']:.2f} $, gebucht {spent(ledger):.2f} $, "
          f"{len(ledger['measurements'])} Messläufe")
    for r in ledger["rounds"]:
        print(f"  Runde {r['n']}: {r['verdict']:12s} {r['change']}  ({'; '.join(r['reasons'])})")


def main() -> None:
    ap = argparse.ArgumentParser(description=(__doc__ or "").split("\n")[0])
    sub = ap.add_subparsers(dest="command", required=True)
    s = sub.add_parser("start", help="eine Schleife mit freigegebenem Budget anlegen")
    s.add_argument("name")
    s.add_argument("--budget", type=float, required=True, help="von Tim freigegeben, in Dollar")
    s.add_argument("--weg", choices=("ask", "deep"), required=True)
    s.add_argument("--ziel", required=True)
    d = sub.add_parser("darf", help="passt die nächste Messung noch ins Budget? (Exit 1: nein)")
    d.add_argument("name")
    d.add_argument("--kosten", type=float, required=True)
    r = sub.add_parser("runde", help="Kandidat gegen Basis werten und die Runde buchen")
    r.add_argument("name")
    r.add_argument("--aenderung", required=True, help="die EINE Änderung dieser Runde, ein Satz")
    r.add_argument("--zweig")
    r.add_argument("--basis", nargs="+", type=Path, required=True)
    r.add_argument("--kandidat", nargs="+", type=Path, required=True)
    r.add_argument("--lesewert", action="store_true")
    t = sub.add_parser("stand", help="Budget und Runden zeigen")
    t.add_argument("name")
    args = ap.parse_args()
    if args.command == "start":
        start(args.name, args.budget, args.weg, args.ziel)
    elif args.command == "darf":
        sys.exit(0 if allowed(args.name, args.kosten) else 1)
    elif args.command == "runde":
        round_(args.name, args.aenderung, args.zweig, args.basis, args.kandidat, args.lesewert)
    else:
        status(args.name)


if __name__ == "__main__":
    main()
