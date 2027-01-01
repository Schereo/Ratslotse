#!/usr/bin/env python3
"""„Lotti erklärt's einfach" (RL-904): Kurzfassungen für Beschlusstexte nachziehen.

Holt Beschlüsse ohne ``simple_summary`` (kind='decision', Beschlusstext
≥ 200 Zeichen or a template that carries the content, neueste zuerst), erzeugt
je Beschluss eine 2–3-Satz-Erklärung per LLM (Thread-Pool) und schreibt sie im
Main-Thread zurück (SQLite mag keine geteilten Verbindungen). Idempotent — ein
Re-Run ergänzt nur fehlende.

Usage::

    python scripts/generate_simple_summaries.py               # bis zu 500
    python scripts/generate_simple_summaries.py --limit 20    # smoke test
    python scripts/generate_simple_summaries.py --workers 8 --limit 2000

Once, for the stock from before 12/2026: short versions that tell a committee's
recommendation as decided („jetzt verbindlich“). An old text goes only when a
new one takes its place::

    python scripts/generate_simple_summaries.py --empfehlungen --limit 20            # old and new, writes nothing
    python scripts/generate_simple_summaries.py --empfehlungen --limit 0 --schreiben
"""
from __future__ import annotations

import argparse
import sys
from concurrent.futures import ThreadPoolExecutor, as_completed
from pathlib import Path

from dotenv import load_dotenv

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))
load_dotenv(ROOT / ".env")

from council import outcome_note, simple_summary  # noqa: E402
from council.store import CouncilStore  # noqa: E402

COUNCIL_DB = ROOT / "data" / "council.sqlite"
# Wochen-Budget des Enrich-Laufs: der Bestand (seit 2018) füllt sich über
# mehrere Wochen von neu nach alt auf, statt einen Riesen-Lauf zu riskieren.
DEFAULT_LIMIT = 500


def process(db_path, limit: int | None = DEFAULT_LIMIT, workers: int = 4) -> dict:
    store = CouncilStore(db_path)
    pending = store.decisions_needing_simple_summary(limit=limit)
    print(f"{len(pending)} Beschlüsse ohne Kurzfassung (Limit {limit}).")

    written = empty = failed = 0
    with ThreadPoolExecutor(max_workers=workers) as pool:
        futures = {pool.submit(simple_summary.generate_one, d): d for d in pending}
        for fut in as_completed(futures):
            d = futures[fut]
            text = fut.result()
            if text is None:
                failed += 1
            else:
                # "" is stored too: nothing to tell, do not ask again.
                store.save_simple_summary(d["id"], text)
                written += bool(text)
                empty += not text
            done = written + empty + failed
            if done % 25 == 0:
                print(f"  {done}/{len(pending)} …", flush=True)

    store.close()
    print(f"Fertig — {written} gespeichert, {empty} ohne Inhalt in der Vorlage, {failed} ohne Ergebnis.")
    return {"pending": len(pending), "written": written, "empty": empty, "failed": failed}


def rewrite_recommendations(db_path, limit: int | None, workers: int, write: bool) -> dict:
    store = CouncilStore(db_path)
    found = [d for d in store.recommendations_with_simple_summary()
             if outcome_note.tells_recommendation_as_final(d["simple_summary"])]
    todo = found[:limit]
    print(f"{len(found)} Kurzfassungen geben eine Empfehlung als Beschluss wieder, {len(todo)} in diesem Lauf.")
    written = kept = 0
    with ThreadPoolExecutor(max_workers=workers) as pool:
        futures = {pool.submit(simple_summary.generate_one, d): d for d in todo}
        for fut in as_completed(futures):
            d, text = futures[fut], fut.result()
            if not text or outcome_note.tells_recommendation_as_final(text):
                kept += 1
                print(f"  {d['id']}: bleibt, kein besserer Text ({text!r})")
                continue
            written += 1
            if write:
                store.save_simple_summary(d["id"], text)
            else:
                print(f"\n{d['id']} · {d['session_date']} · {d['committee']}\n  alt: {d['simple_summary']}\n  neu: {text}")
    store.close()
    print(f"Fertig — {written} {'neu geschrieben' if write else 'neue Texte, nichts gespeichert'}, {kept} unverändert.")
    return {"found": len(found), "written": written, "kept": kept}


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--limit", type=int, default=DEFAULT_LIMIT,
                    help=f"max. Beschlüsse pro Lauf (Default {DEFAULT_LIMIT}; 0 = alle)")
    ap.add_argument("--workers", type=int, default=4)
    ap.add_argument("--empfehlungen", action="store_true",
                    help="statt fehlender: Kurzfassungen, die eine Empfehlung als Beschluss wiedergeben")
    ap.add_argument("--schreiben", action="store_true", help="mit --empfehlungen: wirklich speichern")
    args = ap.parse_args()
    if args.empfehlungen:
        rewrite_recommendations(COUNCIL_DB, args.limit or None, args.workers, args.schreiben)
        return
    process(COUNCIL_DB, limit=(args.limit or None), workers=args.workers)


if __name__ == "__main__":
    main()
