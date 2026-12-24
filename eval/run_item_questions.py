#!/usr/bin/env python3
"""How well does "Frag den Rat" answer questions about ONE agenda item?

The gold runs (``scripts/eval_ask_gold.py``) ask the open question page. On the
page of an agenda item the reader asks about what is in front of them: the
template, its attachments, the motion. This runner asks through the same
endpoint the page uses — ``screen.refs`` with session and item — and keeps
everything needed to read the answers afterwards: text, cited sources, the
steps and the times.

The cases (``eval/cases_item_questions.json``) carry facts with a verbatim
quote from the item's own documents. Whether an answer contains them is judged
by reading, not by this script; it only counts what a machine can count: how
many answers cite one of the item's own documents, how many open with a gap.

    python scripts/messstand.py stand                                 # data ready?
    python eval/run_item_questions.py --label before --limit 1        # cost probe
    python eval/run_item_questions.py --label before
    python eval/run_item_questions.py --label x --suggestions         # what the page suggests
"""
from __future__ import annotations

import argparse
import json
import os
import re
import sqlite3
import sys
import time
import urllib.error
import urllib.parse
import urllib.request
from concurrent.futures import ThreadPoolExecutor
from datetime import UTC, datetime
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
sys.path.insert(0, str(ROOT / "scripts"))

import messstand  # noqa: E402

CASES = ROOT / "eval" / "cases_item_questions.json"
RESULTS = ROOT / "data" / "eval_gold"
#: An answer that opens by saying it found nothing.
GAP = re.compile(r"\b(?:nichts|keine?[nrs]?\b[^.\n]{0,80}) gefunden\b|\bgeht\b[^.\n]{0,80}\bnicht hervor\b"
                 r"|\bnicht (?:genannt|beziffert|aufgeführt|enthalten)\b", re.I)


def ask(basis: str, token: str, case: dict) -> dict:
    # A follow-up carries the round before it, the way the page sends it.
    earlier = case.get("history") or []
    body: dict = {"question": case["question"], "history": earlier}
    if earlier:
        body["previous_answer"] = earlier[-1]["answer"]
    # A case with `decision_id` asks from the page of that decision, one with
    # neither from the open question page.
    if case.get("decision_id"):
        body["screen"] = {"route": "/council/decision", "surface": "page",
                          "refs": {"decision_id": case["decision_id"]}}
    elif case.get("ksinr"):
        body["screen"] = {"route": "/council/punkt", "surface": "page",
                          "refs": {"ksinr": case["ksinr"], "item_number": case["item_number"]}}
    request = urllib.request.Request(
        f"{basis}/api/council/ask", data=json.dumps(body).encode(), method="POST",
        headers={"Authorization": f"Bearer {token}", "Content-Type": "application/json", "X-Client": "web"})
    started = time.monotonic()
    text, first, steps, sources, done = "", None, [], {}, {}
    with urllib.request.urlopen(request, timeout=300) as stream:
        for raw in stream:
            line = raw.decode("utf-8", "replace").strip()
            if not line.startswith("data:"):
                continue
            event = json.loads(line[5:])
            kind = event.get("type")
            if kind == "token":
                first = first or time.monotonic() - started
                text += event.get("text") or ""
            elif kind == "replace":
                text = event.get("text") or ""
            elif kind == "step" and event.get("text"):
                steps.append(event["text"])
            elif kind == "sources":
                sources = event
            elif kind == "done":
                done = event
            elif kind == "error":
                done = {"error": event.get("message")}
    marks = set(re.findall(r"\[A(\d+)\]", text))
    cited = [a for a in sources.get("attachments") or [] if str(a.get("nr") or a.get("number")) in marks]
    return {**case, "answer": text.strip(), "first_word_s": round(first or 0, 1),
            "total_s": round(time.monotonic() - started, 1), "steps": steps,
            "qtype": sources.get("qtype"), "searched": sources.get("question"),
            "cited_attachments": [{k: a.get(k) for k in ("nr", "label", "url", "template_number", "own")} for a in cited],
            "cited_decisions": done.get("cited") or [],
            "decisions": [{"id": s.get("id"), "title": s.get("title"), "date": s.get("session_date")}
                          for s in (sources.get("sources") or [])[:8]],
            "timings": done.get("timings") or done.get("zeiten"), "error": done.get("error")}


def suggestions(basis: str, token: str, cases: list[dict]) -> None:
    """Print what the page itself suggests for each item (generated once, then kept)."""
    for ksinr, nr in dict.fromkeys((c["ksinr"], c["item_number"]) for c in cases):
        url = f"{basis}/api/council/page-questions?ksinr={ksinr}&nr={urllib.parse.quote(nr)}"
        with urllib.request.urlopen(urllib.request.Request(
                url, headers={"Authorization": f"Bearer {token}"}), timeout=120) as r:
            print(f"{ksinr} {nr}: {json.dumps(json.loads(r.read())['questions'], ensure_ascii=False)}", flush=True)


def cost_since(ts: str) -> float:
    con = sqlite3.connect(f"file:{messstand.KONTEN}?mode=ro", uri=True)
    try:
        return float(con.execute(
            "SELECT COALESCE(SUM(cost_usd), 0) FROM llm_usage WHERE ts >= ?", (ts,)).fetchone()[0])
    except sqlite3.Error:
        return -1.0
    finally:
        con.close()


def main() -> int:
    ap = argparse.ArgumentParser(description=(__doc__ or "").split("\n")[0])
    ap.add_argument("--label", required=True)
    ap.add_argument("--cases", type=Path, default=CASES)
    ap.add_argument("--only", default="", help="case ids, separated by commas")
    ap.add_argument("--limit", type=int, default=0, help="only so many cases (cost probe)")
    ap.add_argument("--parallel", type=int, default=3)
    ap.add_argument("--flags", default="*", help="FEATURE_FLAGS of the local service; '*' as on dev")
    ap.add_argument("--suggestions", action="store_true", help="print the page's own suggestions, ask nothing")
    a = ap.parse_args()

    missing = messstand.pruefen()
    if missing:
        print("\n".join(missing), file=sys.stderr)
        return 1
    env = messstand.umgebung(a.flags)
    os.environ.update(env)
    import eval_ask_gold
    import rauchprobe
    basis = messstand.dienst(env)
    # The token lives five minutes: a fresh one for every question.
    token, info = rauchprobe.token_bauen(ROOT, messstand.KONTO)
    if not token:
        print(info, file=sys.stderr)
        return 1
    eval_ask_gold.befreien(basis, token, info)
    cases = json.loads(a.cases.read_text())["cases"]
    wanted = {x for x in a.only.split(",") if x}
    cases = [c for c in cases if not wanted or c["id"] in wanted][: a.limit or None]
    if a.suggestions:
        suggestions(basis, token, cases)
        return 0
    since = datetime.now(UTC).strftime("%Y-%m-%d %H:%M:%S")

    def one(case: dict) -> dict:
        try:
            r = ask(basis, rauchprobe.token_bauen(ROOT, messstand.KONTO)[0] or token, case)
        except (urllib.error.URLError, OSError, ValueError) as exc:
            r = {**case, "answer": "", "error": str(exc)}
        own = any(x.get("own") for x in r.get("cited_attachments") or [])
        print(f"{case['id']:<24} {r.get('total_s', 0):>5}s  own={'yes' if own else 'no '}  "
              f"gap={'yes' if GAP.search(r['answer'][:320]) else 'no'}", flush=True)
        return r

    with ThreadPoolExecutor(a.parallel) as pool:
        rows = list(pool.map(one, cases))
    RESULTS.mkdir(parents=True, exist_ok=True)
    first = sorted(r.get("first_word_s") or 0 for r in rows)
    summary = {"label": a.label, "cases": len(rows), "errors": sum(bool(r.get("error")) for r in rows),
               "with_marker": sum(bool(r.get("cited_attachments") or r.get("cited_decisions")) for r in rows),
               "opens_with_gap": sum(bool(GAP.search(r["answer"][:320])) for r in rows),
               "first_word_median_s": first[len(first) // 2] if first else None,
               "usd": round(cost_since(since), 4)}
    path = RESULTS / f"item-{a.label}.json"
    path.write_text(json.dumps({"summary": summary, "rows": rows}, ensure_ascii=False, indent=1))
    print(json.dumps(summary, ensure_ascii=False), path.relative_to(ROOT))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
