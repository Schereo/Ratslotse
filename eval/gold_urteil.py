#!/usr/bin/env python3
"""Is a candidate better than the baseline on the gold cases — or can't we tell?

The gold runners (``scripts/eval_ask_gold.py``, ``scripts/eval_deep_gold.py``)
write one result file per run. Until 19.12.2026 "better" was decided by reading
two such files side by side. An improvement loop needs that decision as one
command with a fixed rule, because a loop that judges its own change by eye
accepts noise: the same code gave 51 % and 45 % coverage (17.10.2026), single
cases swing by up to 30 points (``docs/gold-messbuch.md``).

**The rule** (``verdict``):

1. *Hard gate.* The candidate must not make more forbidden claims than the
   baseline, in either part. With two baseline runs their difference is
   allowed as slack; with one run there is none.
2. *Nothing gets worse.* No measure may be clearly worse, in the optimisation
   part or in the holdout.
3. *Something gets better.* At least one measure is clearly better in the
   optimisation part: context recall, core facts, coverage or reading value.

Otherwise the result is "nicht lesbar" — run a second pair or drop the change.

**"Clearly"** means: the mean difference per case is larger than ``SIGMA``
standard errors of that difference. The comparison is paired (same case on
both sides), so the spread between easy and hard cases drops out and only the
run-to-run noise is left. Several runs per side are averaged per case first.
With two standard errors and four measures, roughly one accepted change in
ten is still noise — which is why a person reads the answers before a merge
(``eval/SCHLEIFE.md``).

**Two parts.** Cases marked ``"teil": "holdout"`` in
``eval/cases_deep_gold.json`` are held back: the loop derives its changes
from the failures of the other cases only (``fehlfaelle`` prints no holdout
case), and the holdout shows whether a gain carries over. Twelve cases are
too few to prove a gain there, so the holdout only has to *not get worse*.

Usage::

    python eval/gold_urteil.py vergleich --basis a1.json a2.json --kandidat b1.json b2.json
    python eval/gold_urteil.py vergleich --basis a.json --kandidat b.json --lesewert
    python eval/gold_urteil.py fehlfaelle b1.json b2.json

``scripts/gold_vergleich.py`` (10/2026) stays what it is: the view per case
with ranges and the causes of missed facts. It shows; this module decides.

``--lesewert`` asks the reading-value judge (``eval/lesewert.py``, about
0.3 ct per text, cached) — the gold runners do not compute it themselves.
"""
from __future__ import annotations

import argparse
import json
import math
import statistics
import sys
from pathlib import Path
from typing import Any

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))

CASES = ROOT / "eval" / "cases_deep_gold.json"

OPTIMISATION = "optimierung"
HOLDOUT = "holdout"
PARTS = (OPTIMISATION, HOLDOUT)

#: The measures compared per case, in the order they are shown. All are
#: "higher is better" and lie between 0 and 1.
MEASURES = (
    ("recall", "Kontext-Recall"),
    ("kern", "Kernfakten"),
    ("abdeckung", "Abdeckung"),
    ("lesewert", "Lesewert"),
)

#: A mean difference counts once it exceeds this many standard errors.
SIGMA = 2.0
#: Below this many paired cases no measure is called better or worse.
MIN_CASES = 6
#: A coverage gain that comes with this much more text gets a remark: the
#: fact judge rewards length (Tim, 06.12.2026).
LONGER = 1.25

BETTER, WORSE, OPEN = "besser", "schlechter", "offen"
ACCEPT, REJECT, UNREADABLE = "annehmen", "verwerfen", "nicht lesbar"


def parts(path: Path | None = None) -> dict[str, str]:
    """Case id → part. A case without ``teil`` belongs to the optimisation part.

    Without a path: the core set, the wide set (``cases_gold_breit.json``) and
    the reader set (``cases_gold_nutzer.json``)."""
    paths = [path] if path else [p for p in (CASES, CASES.with_name("cases_gold_breit.json"),
                                             CASES.with_name("cases_gold_nutzer.json"))
                                 if p.exists()]
    return {c["id"]: c.get("teil", OPTIMISATION)
            for p in paths for c in json.loads(p.read_text(encoding="utf-8"))}


def load(path: Path) -> list[dict[str, Any]]:
    loaded: Any = json.loads(path.read_text(encoding="utf-8"))
    return loaded if isinstance(loaded, list) else loaded["cases"]


def text_of(case: dict[str, Any]) -> str:
    """The answer ("Frag den Rat") or the report (Gründliche Recherche)."""
    return case.get("antwort") or case.get("bericht") or ""


def _recall(case: dict[str, Any]) -> float | None:
    found_total = case.get("kontext_recall")
    if not found_total:
        material = case.get("material") or []
        found_total = [sum(1 for m in material if m.get("vorhanden")), len(material)]
    return found_total[0] / found_total[1] if found_total[1] else None


def measures(case: dict[str, Any], reading_value: float | None = None) -> dict[str, float | None]:
    """One case of one run as numbers. A run without the judge (``urteil`` empty)
    carries only the context recall."""
    wertung = case.get("wertung") or {}
    judged = bool(case.get("urteil"))
    return {
        "recall": _recall(case),
        "kern": wertung.get("kern") if judged else None,
        "abdeckung": wertung.get("abdeckung") if judged else None,
        "lesewert": reading_value,
        "verstoesse": float(len(wertung.get("verstoesse") or [])) if judged else None,
        "bestanden": float(bool(wertung.get("bestanden"))) if judged else None,
        "woerter": float(len(text_of(case).split())) if text_of(case) else None,
    }


def _mean(values: list[float | None]) -> float | None:
    known = [v for v in values if v is not None]
    return sum(known) / len(known) if known else None


def side(runs: list[list[dict[str, Any]]],
         reading: list[dict[str, float]] | None = None) -> dict[str, dict[str, float | None]]:
    """Several runs of one side → per case the mean of each measure.

    A case counts only if every run of the side has it: a partial run next to
    a full one would otherwise shift the mean by its choice of cases.
    """
    per_run = [{c["id"]: measures(c, (reading[i] if reading else {}).get(c["id"]))
                for c in run} for i, run in enumerate(runs)]
    shared = set(per_run[0]).intersection(*per_run[1:]) if per_run else set()
    return {case_id: {key: _mean([run[case_id][key] for run in per_run])
                      for key in per_run[0][case_id]}
            for case_id in shared}


def paired(base: dict[str, dict[str, float | None]], cand: dict[str, dict[str, float | None]],
           ids: list[str], key: str) -> dict[str, Any]:
    """Mean difference per case (candidate minus baseline) and whether it is clear."""
    pairs = [(base[i][key], cand[i][key]) for i in ids if i in base and i in cand]
    known = [(b, c) for b, c in pairs if b is not None and c is not None]
    if not known:
        return {"n": 0, "base": None, "cand": None, "diff": None, "margin": None, "signal": OPEN}
    diffs = [c - b for b, c in known]
    n = len(diffs)
    diff = sum(diffs) / n
    se = statistics.stdev(diffs) / math.sqrt(n) if n > 1 else 0.0
    margin = SIGMA * se
    if n < MIN_CASES or diff == 0:
        signal = OPEN
    elif abs(diff) > margin:
        signal = BETTER if diff > 0 else WORSE
    else:
        signal = OPEN
    return {"n": n, "base": sum(b for b, _ in known) / n, "cand": sum(c for _, c in known) / n,
            "diff": diff, "margin": margin, "signal": signal}


def _total(run: list[dict[str, Any]], ids: set[str], key: str) -> float | None:
    values = [measures(c)[key] for c in run if c["id"] in ids]
    known = [v for v in values if v is not None]
    return sum(known) if known else None


def violations(base_runs: list[list[dict[str, Any]]], cand_runs: list[list[dict[str, Any]]],
               ids: set[str]) -> dict[str, Any]:
    """Forbidden claims per run. ``slack`` is the difference between the baseline runs."""
    base = [t for t in (_total(r, ids, "verstoesse") for r in base_runs) if t is not None]
    cand = [t for t in (_total(r, ids, "verstoesse") for r in cand_runs) if t is not None]
    if not base or not cand:
        return {"base": None, "cand": None, "slack": 0.0, "ok": True}
    slack = max(base) - min(base)
    b, c = sum(base) / len(base), sum(cand) / len(cand)
    return {"base": b, "cand": c, "slack": slack, "ok": c <= b + slack}


def compare(base_runs: list[list[dict[str, Any]]], cand_runs: list[list[dict[str, Any]]],
            part_of: dict[str, str],
            reading_base: list[dict[str, float]] | None = None,
            reading_cand: list[dict[str, float]] | None = None) -> dict[str, Any]:
    """Everything the verdict needs, per part."""
    base, cand = side(base_runs, reading_base), side(cand_runs, reading_cand)
    shared = sorted(set(base) & set(cand))
    out: dict[str, Any] = {"runs": {"base": len(base_runs), "cand": len(cand_runs)}, "parts": {}}
    for part in PARTS:
        ids = [i for i in shared if part_of.get(i, OPTIMISATION) == part]
        words = {name: _mean([rows[i]["woerter"] for i in ids]) for name, rows in
                 (("base", base), ("cand", cand))}
        out["parts"][part] = {
            "cases": len(ids),
            "measures": {key: paired(base, cand, ids, key) for key, _ in MEASURES},
            "violations": violations(base_runs, cand_runs, set(ids)),
            "passed": {name: _mean([rows[i]["bestanden"] for i in ids]) for name, rows in
                       (("base", base), ("cand", cand))},
            "words": words,
        }
    out["verdict"], out["reasons"] = verdict(out)
    return out


def verdict(result: dict[str, Any]) -> tuple[str, list[str]]:
    """The rule from the module docstring, with the reasons in German."""
    labels = dict(MEASURES)
    names = {OPTIMISATION: "Optimierung", HOLDOUT: "Holdout"}
    against: list[str] = []
    for part in PARTS:
        data = result["parts"][part]
        v = data["violations"]
        if not v["ok"]:
            against.append(f"{names[part]}: Verstöße {v['base']:.1f} → {v['cand']:.1f} je Lauf")
        against += [f"{names[part]}: {labels[key]} schlechter ({m['diff'] * 100:+.0f} Pp)"
                    for key, m in data["measures"].items() if m["signal"] == WORSE]
    if against:
        return REJECT, against
    optimisation = result["parts"][OPTIMISATION]
    gains = [f"{labels[key]} besser ({m['diff'] * 100:+.0f} Pp, Schwelle {m['margin'] * 100:.0f} Pp)"
             for key, m in optimisation["measures"].items() if m["signal"] == BETTER]
    if not gains:
        return UNREADABLE, ["kein Maß liegt über der Streuung"]
    words = optimisation["words"]
    longer = (words["base"] and words["cand"] and words["cand"] > LONGER * words["base"])
    if longer and not any(optimisation["measures"][k]["signal"] == BETTER for k in ("recall", "lesewert")):
        gains.append(f"Achtung: {words['base']:.0f} → {words['cand']:.0f} Wörter — "
                     "der Fakten-Richter belohnt Länge")
    return ACCEPT, gains


def reading_values(runs: list[list[dict[str, Any]]], model: str | None = None,
                   max_usd: float = 1.0) -> list[dict[str, float]]:
    """Reading value per case for each run — asks the judge (cached)."""
    from eval import lesewert
    model = model or lesewert.JUDGE_MODEL
    out: list[dict[str, float]] = []
    for run in runs:
        items = [{"id": c["id"], "question": c["question"], "text": text_of(c),
                  "blocks": [b.get("typ") for b in c.get("bausteine") or []] or None}
                 for c in run if text_of(c)]
        estimate = lesewert.estimate_usd(items, model)
        if estimate is not None and estimate > max_usd:
            raise SystemExit(f"Lesewert für {len(items)} Texte kostet geschätzt {estimate:.2f} $ "
                             f"— über der Grenze von {max_usd:.2f} $ (--max-kosten).")
        out.append({item["id"]: verdict_["reading_value"]
                    for item, verdict_ in zip(items, lesewert.judge_many(items, model))})
    return out


def _pct(value: float | None) -> str:
    return "   –  " if value is None else f"{value * 100:5.0f} %"


def render(result: dict[str, Any]) -> str:
    names = {OPTIMISATION: "OPTIMIERUNG", HOLDOUT: "HOLDOUT"}
    lines = [f"Gold-Vergleich · Basis {result['runs']['base']} Lauf/Läufe · "
             f"Kandidat {result['runs']['cand']} Lauf/Läufe"]
    for part in PARTS:
        data = result["parts"][part]
        lines.append(f"\n{names[part] + ' (' + str(data['cases']) + ' Fälle)':26s}  Basis  Kandidat   "
                     "Differenz   Schwelle   Signal")
        for key, label in MEASURES:
            m = data["measures"][key]
            if not m["n"]:
                lines.append(f"  {label:24s}    –        –    (nicht gemessen)")
                continue
            lines.append(f"  {label:24s} {_pct(m['base'])}  {_pct(m['cand'])}   "
                         f"{m['diff'] * 100:+6.1f} Pp   {m['margin'] * 100:5.1f} Pp   {m['signal']}")
        v = data["violations"]
        if v["base"] is not None:
            lines.append(f"  {'Verstöße je Lauf':24s} {v['base']:6.1f}   {v['cand']:6.1f}   "
                         f"{'':24s}{'ok' if v['ok'] else 'GESTIEGEN'}")
        p = data["passed"]
        if p["base"] is not None and p["cand"] is not None:
            lines.append(f"  {'Bestanden':24s} {_pct(p['base'])}  {_pct(p['cand'])}   (nur zur Ansicht)")
        w = data["words"]
        if w["base"] and w["cand"]:
            lines.append(f"  {'Wörter (Mittel)':24s} {w['base']:6.0f}   {w['cand']:6.0f}")
    lines.append(f"\nURTEIL: {result['verdict']} — " + "; ".join(result["reasons"]))
    return "\n".join(lines)


def failures(runs: list[list[dict[str, Any]]], part_of: dict[str, str]) -> str:
    """The failed cases of the optimisation part, worst first — the material a
    change is derived from. Holdout cases appear as a count only."""
    rows = side(runs)
    by_id = {c["id"]: c for c in runs[-1]}
    hidden = [i for i in rows if part_of.get(i, OPTIMISATION) == HOLDOUT]
    shown = sorted((i for i in rows if part_of.get(i, OPTIMISATION) == OPTIMISATION
                    and (rows[i]["bestanden"] or 0) < 1),
                   key=lambda i: (rows[i]["abdeckung"] or 0, rows[i]["recall"] or 0))
    lines = [f"Fehlfälle der Optimierungsmenge ({len(shown)} von "
             f"{len(rows) - len(hidden)}; Mittel über {len(runs)} Lauf/Läufe, Einzelheiten aus dem letzten)"]
    for case_id in shown:
        case, row = by_id[case_id], rows[case_id]
        wertung = case.get("wertung") or {}
        causes = case.get("ursachen") or {}
        missed = ", ".join(f"{f} ({causes.get(f, '?')})" for f in wertung.get("verfehlt") or [])
        lines.append(f"\n- {case_id}: Abdeckung {_pct(row['abdeckung']).strip()}, "
                     f"Kernfakten {_pct(row['kern']).strip()}, Kontext-Recall {_pct(row['recall']).strip()}")
        lines.append(f"  Frage: {case.get('question', '')}")
        if missed:
            lines.append(f"  verfehlt: {missed}")
        if wertung.get("verstoesse"):
            lines.append(f"  Verstöße: {', '.join(wertung['verstoesse'])}")
        absent = [m["id"] for m in case.get("material") or [] if not m.get("vorhanden")]
        if absent:
            lines.append(f"  Material nicht im Prompt: {', '.join(absent)}")
    if hidden:
        failed = sum(1 for i in hidden if (rows[i]["bestanden"] or 0) < 1)
        lines.append(f"\nHoldout: {failed} von {len(hidden)} nicht bestanden — "
                     "Einzelheiten bewusst nicht gezeigt.")
    return "\n".join(lines)


def main() -> None:
    ap = argparse.ArgumentParser(description=(__doc__ or "").split("\n")[0])
    sub = ap.add_subparsers(dest="command", required=True)
    v = sub.add_parser("vergleich", help="Kandidat gegen Basis: annehmen, verwerfen oder nicht lesbar")
    v.add_argument("--basis", nargs="+", type=Path, required=True)
    v.add_argument("--kandidat", nargs="+", type=Path, required=True)
    v.add_argument("--lesewert", action="store_true", help="den Lesewert-Richter fragen (≈ 0,3 ct je Text)")
    v.add_argument("--max-kosten", type=float, default=1.0)
    v.add_argument("--json", type=Path, help="das Ergebnis zusätzlich als JSON ablegen")
    f = sub.add_parser("fehlfaelle", help="Fehlfälle der Optimierungsmenge, schlechteste zuerst")
    f.add_argument("dateien", nargs="+", type=Path)
    args = ap.parse_args()
    part_of = parts()
    if args.command == "fehlfaelle":
        print(failures([load(p) for p in args.dateien], part_of))
        return
    base_runs, cand_runs = [load(p) for p in args.basis], [load(p) for p in args.kandidat]
    reading_base = reading_values(base_runs, max_usd=args.max_kosten) if args.lesewert else None
    reading_cand = reading_values(cand_runs, max_usd=args.max_kosten) if args.lesewert else None
    result = compare(base_runs, cand_runs, part_of, reading_base, reading_cand)
    print(render(result))
    if args.json:
        args.json.write_text(json.dumps(result, ensure_ascii=False, indent=1) + "\n", encoding="utf-8")


if __name__ == "__main__":
    main()
