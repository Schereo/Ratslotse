#!/usr/bin/env python3
"""Read past sessions of the Ratsinfo again, many at once.

Ops tool (not a cron). ``check_protocols.py`` does the same every day for the
40 sessions read longest ago; this is for catching up after a change to the
scraper (``council/session_refresh.py`` says what a second reading brings).
Steps aside for a waiting deploy; start it again and it goes on where it stopped.

    python scripts/refresh_sessions.py --limit 500
    python scripts/refresh_sessions.py --read-before 2026-12-24    # all read before that day
    python scripts/refresh_sessions.py --ksinr 1365 4666
"""
from __future__ import annotations

import argparse
import os
import sys
from datetime import date
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))

from council import session_refresh  # noqa: E402
from council.scraper import CouncilScraper  # noqa: E402
from council.store import CouncilStore  # noqa: E402
from kern.stopp import Stopp  # noqa: E402

COUNCIL_DB = Path(os.environ.get("COUNCIL_DB") or ROOT / "data" / "council.sqlite")
BATCH = 20


def main() -> int:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--db", type=Path, default=COUNCIL_DB)
    ap.add_argument("--limit", type=int, default=100_000)
    ap.add_argument("--read-before", help="only sessions last read before this moment (ISO, UTC)")
    ap.add_argument("--ksinr", type=int, nargs="+")
    ap.add_argument("--pause", type=float, default=1.0, help="seconds between two pages")
    args = ap.parse_args()
    store = CouncilStore(args.db)
    stopp = Stopp(args.db.parent)
    try:
        todo = args.ksinr or store.sessions_read_longest_ago(
            date.today().isoformat(), args.limit, read_before=args.read_before)
        print(f"{len(todo)} Sitzungen", flush=True)
        total: dict[str, int] = {}
        scraper = CouncilScraper(delay=args.pause)
        for start in range(0, len(todo), BATCH):
            done = session_refresh.refresh(store, scraper, ksinrs=todo[start:start + BATCH], stopp=stopp)
            total = {k: total.get(k, 0) + v for k, v in done.items()}
            print(f"{min(start + BATCH, len(todo))}/{len(todo)} {total}", flush=True)
            if (grund := stopp.grund()) is not None:
                print(grund.text, flush=True)
                break
    finally:
        store.close()
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
