#!/usr/bin/env python3
"""Put the wording of the minutes into the stored decisions.

The model that read the minutes shortened ``official_text``, and the decision
page called that "Amtlicher Wortlaut". Where the minutes print the decision
behind "Beschluss:", this script stores that text instead, with the same rule
new minutes go through (``council/decision_text.py``). For every other
decision it notes in ``official_text_exact`` whether its text stands in the
minutes word for word, and works out ``deviation`` again: "strong" had also
been counted where only the model had left something out.

Without ``--ausfuehren`` it only reports. The old texts go to a file next to
the database first. A second run finds nothing left to do.

    .venv/bin/python scripts/fix_decision_wording.py
    .venv/bin/python scripts/fix_decision_wording.py --beispiele 20
    .venv/bin/python scripts/fix_decision_wording.py --ausfuehren
"""
from __future__ import annotations

import argparse
import json
import random
import sys
from collections import Counter
from datetime import datetime
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))

from council import decision_text  # noqa: E402
from council.store import CouncilStore  # noqa: E402

COUNCIL_DB = ROOT / "data" / "council.sqlite"


def find_changes(store: CouncilStore) -> list[dict]:
    """Every decision whose text the minutes print more exactly."""
    conn = store._conn  # noqa: SLF001
    changes = []
    for (ksinr,) in conn.execute(
            "SELECT ksinr FROM council_protocols WHERE raw_text IS NOT NULL ORDER BY ksinr").fetchall():
        rows = [dict(r) for r in conn.execute(
            "SELECT id, item_number, title, outcome, official_text FROM council_decisions "
            "WHERE ksinr = ? AND official_text IS NOT NULL ORDER BY position", (ksinr,))]
        for old, new in zip(rows, decision_text.exact(rows, store.protocol_raw_text(ksinr) or ""), strict=True):
            if new["official_text"] != old["official_text"]:
                changes.append({**old, "ksinr": ksinr, "new": new["official_text"]})
    return changes


def deviations(store: CouncilStore) -> Counter:
    return Counter(dict(store._conn.execute(  # noqa: SLF001
        "SELECT COALESCE(deviation, '-'), COUNT(*) FROM council_decisions "
        "WHERE kind = 'decision' AND outcome = 'accepted' GROUP BY 1").fetchall()))


def main() -> int:
    ap = argparse.ArgumentParser(description="Put the wording of the minutes into the stored decisions")
    ap.add_argument("--db", type=Path, default=COUNCIL_DB)
    ap.add_argument("--beispiele", type=int, default=0, help="show this many random replacements")
    ap.add_argument("--ausfuehren", action="store_true", help="write (without: report only)")
    args = ap.parse_args()
    if not args.db.exists():
        print(f"{args.db} does not exist — nothing to do.")
        return 1

    store = CouncilStore(args.db)
    try:
        conn = store._conn  # noqa: SLF001
        changes = find_changes(store)
        print(f"{len(changes)} texts to replace: {dict(Counter(c['outcome'] for c in changes))}")
        for c in random.sample(changes, min(args.beispiele, len(changes))):
            print(f"\n{c['id']} · {c['ksinr']} · TOP {c['item_number']} · {c['title']}"
                  f"\n  old: {c['official_text']}\n  new: {c['new']}")
        if not args.ausfuehren:
            print("— Report only. --ausfuehren writes.")
            return 0

        before = deviations(store)
        if changes:
            backup = args.db.with_name(f"decision-wording-before-{datetime.now():%Y%m%d-%H%M%S}.json")
            backup.write_text(json.dumps(
                {c["id"]: c["official_text"] for c in changes}, ensure_ascii=False, indent=0), "utf-8")
            print(f"Old texts: {backup}")
            with conn:
                conn.executemany("UPDATE council_decisions SET official_text = ? WHERE id = ?",
                                 [(c["new"], c["id"]) for c in changes])
        for (ksinr,) in conn.execute(
                "SELECT ksinr FROM council_protocols WHERE raw_text IS NOT NULL").fetchall():
            store.refresh_official_text_exact(ksinr)
        store.refresh_abweichung()
        if changes:
            store.rebuild_fts()
        print("Verbatim:", dict(conn.execute(
            "SELECT official_text_exact, COUNT(*) FROM council_decisions "
            "WHERE official_text IS NOT NULL GROUP BY 1").fetchall()))
        print("Deviation before:", dict(before))
        print("Deviation after: ", dict(deviations(store)))
    finally:
        store.close()
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
