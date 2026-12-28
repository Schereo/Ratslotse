#!/usr/bin/env python3
"""Give the decision ids that vanished in December 2026 their successor.

Reading minutes again used to hand out new ids. ``save_protocol`` keeps them
since then (``council/decision_ids.py``); this script makes up for the 64 ids
lost before that, once:

1. It enters them in ``council_decision_redirects``. The pairs were compared
   title by title with the backup of 23.12.2026.
2. It deletes the rows that still hang on a decision that no longer exists, in
   any table with a ``decision_id``. ``council_daily_finds`` moves to the
   successor where there is one.

Reports by default; ``--write`` changes the database. A second run finds
nothing. An id that exists again, or a successor that does not exist, stops it.
The accounts database needs nothing: bookmarks follow the redirect, and
``match_topics_decisions.py`` clears its own matches.

    .venv/bin/python scripts/fix_decision_redirects.py [--db …] [--write]
"""
from __future__ import annotations

import argparse
import os
import sys
from pathlib import Path

from dotenv import load_dotenv

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))
load_dotenv(ROOT / ".env")

from council import decision_ids  # noqa: E402
from council.store import CouncilStore  # noqa: E402

SUCCESSORS: dict[int, int] = {
    17645: 17636, 17646: 17637, 17867: 17862, 17869: 17866, 20637: 20624, 20638: 20626, 20639: 20628,
    20640: 20630, 20643: 20633, 20644: 20634, 21019: 21006, 21020: 21008, 21021: 21009, 21022: 21012,
    21023: 21013, 36046: 36808, 36047: 36809, 36048: 36810, 36049: 36811, 36050: 36812, 36051: 36813,
    36052: 36814, 36053: 36815, 36054: 36816, 36055: 36819, 36056: 36820, 36057: 37159, 36058: 37160,
    36074: 36780, 36075: 36781, 36076: 36783, 36092: 36828, 36093: 36829, 36094: 36830, 36095: 37161,
    36096: 36831, 36097: 36832, 36098: 36833, 36099: 36834, 36100: 36835, 36101: 36837, 36102: 36838,
    36103: 36840, 36104: 37162, 36105: 36841, 36147: 36822, 36148: 36823, 36149: 36825, 36150: 36827,
    36196: 36842, 36197: 36843, 36198: 36844, 36257: 36804, 36258: 36805, 36259: 36806, 36260: 36807,
}

#: No successor.
GONE = (14887, 15583, 15584, 18550, 18551, 21839, 21840, 36073)


def main() -> int:
    ap = argparse.ArgumentParser(description=(__doc__ or "").splitlines()[0])
    ap.add_argument("--db", default=os.environ.get("COUNCIL_DB") or str(ROOT / "data" / "council.sqlite"))
    ap.add_argument("--write", action="store_true", help="change the database, not only report")
    args = ap.parse_args()
    if not Path(args.db).exists():
        raise SystemExit(f"{args.db} gibt es nicht.")

    store = CouncilStore(args.db)
    conn = store._conn  # noqa: SLF001
    try:
        retired: dict[int, int | None] = {**SUCCESSORS, **dict.fromkeys(GONE)}
        known = decision_ids.resolve(conn, retired)
        todo = {old: new for old, new in retired.items() if old not in known}
        successors = {new for new in todo.values() if new is not None}
        alive = decision_ids.existing(conn, todo)
        lost = successors - decision_ids.existing(conn, successors)
        if alive or lost:
            print(f"Abbruch. Alte IDs, die es noch gibt: {sorted(alive)}; Nachfolger, die fehlen: {sorted(lost)}")
            return 1
        print(f"Weiterleitungen: {len(todo)} neu ({sum(new is not None for new in todo.values())} mit Nachfolger), "
              f"{len(known)} schon da")
        with store.transaktion():
            if args.write:
                decision_ids.move_references(conn, todo)
                decision_ids.record(conn, todo)
            orphans = decision_ids.orphans(conn)
            cleared = (decision_ids.delete_references(conn, sorted(set().union(*orphans.values())))
                       if args.write and orphans else {})
        for name, ids in orphans.items():
            print(f"  {name}: Verweise auf {len(ids)} verschwundene Beschlüsse"
                  + (f", {cleared[name]} Zeilen geändert" if name in cleared else ""))
        print("Fertig." if args.write else "Nur Bericht. Mit --write wird geschrieben.")
    finally:
        store.close()
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
