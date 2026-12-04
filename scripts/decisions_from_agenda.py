#!/usr/bin/env python3
"""Decisions for sessions without a protocol, from the Ratsinfo agenda results.

Ops tool (not a cron). Reports by default; writes only with ``--ausfuehren``.
Takes sessions before ``--vor`` (default: one year ago — a newer session may
still get its protocol) that have neither a protocol nor decisions, and turns
every agenda item with a printed result into a decision
(``council/agenda_results.py`` says what such a decision knows and what not).

    python scripts/decisions_from_agenda.py                 # report
    python scripts/decisions_from_agenda.py --ausfuehren    # write

Afterwards the usual enrichment steps pick the new decisions up by themselves
(classification, interest, impact, places, entities, embeddings).
"""
from __future__ import annotations

import argparse
import os
import sys
from collections import Counter
from datetime import date, timedelta
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))

from council.agenda_results import decision_from_item  # noqa: E402
from council.store import CouncilStore  # noqa: E402

COUNCIL_DB = Path(os.environ.get("COUNCIL_DB") or ROOT / "data" / "council.sqlite")


def main(before: str, write: bool) -> dict:
    store = CouncilStore(COUNCIL_DB)
    try:
        sessions = store._conn.execute(
            "SELECT s.ksinr, s.session_date, s.committee FROM council_sessions s "
            "WHERE s.session_date < ? "
            "AND NOT EXISTS (SELECT 1 FROM council_protocols p WHERE p.ksinr = s.ksinr) "
            "AND NOT EXISTS (SELECT 1 FROM council_decisions d WHERE d.ksinr = s.ksinr) "
            "ORDER BY s.session_date", (before,)).fetchall()
        per_year: Counter[str] = Counter()
        outcomes: Counter[str] = Counter()
        written = sessions_with = 0
        for ksinr, day, committee in sessions:
            items = store._conn.execute(
                "SELECT item_number, title, template_number, kvonr FROM council_agenda_items "
                "WHERE ksinr = ? AND is_public = 1 ORDER BY id", (ksinr,)).fetchall()
            decisions = [d for d in (decision_from_item(*it) for it in items) if d]
            if not decisions:
                continue
            sessions_with += 1
            per_year[day[:4]] += len(decisions)
            outcomes.update(d["outcome"] for d in decisions)
            if write:
                written += store.save_agenda_decisions(ksinr, decisions)
        print(f"{len(sessions)} Sitzungen vor {before} ohne Protokoll und ohne Beschlüsse, "
              f"{sessions_with} davon mit Ergebnissen in der Tagesordnung")
        print("je Jahr:", dict(sorted(per_year.items())))
        print("Ergebnisse:", dict(outcomes.most_common()))
        print("geschrieben:" if write else "(Trockenlauf — nichts geschrieben)", written if write else "")
        return {"sessions": len(sessions), "with_results": sessions_with,
                "decisions": sum(per_year.values()), "written": written}
    finally:
        store.close()


if __name__ == "__main__":
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--vor", default=(date.today() - timedelta(days=365)).isoformat(),
                    help="nur Sitzungen vor diesem Tag (JJJJ-MM-TT); Vorgabe: vor einem Jahr")
    ap.add_argument("--ausfuehren", action="store_true", help="wirklich schreiben (sonst nur Bericht)")
    args = ap.parse_args()
    main(args.vor, args.ausfuehren)
