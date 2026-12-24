#!/usr/bin/env python3
"""Put the texts of agenda items back on the item they were written for.

Until 24.12.2026 ``save_session`` left them behind when an agenda was
renumbered (``CouncilStore._texts_follow_items``). ``agenda_snapshots`` still
knows which item a number meant on the day a text was written; this script
holds that against today's agenda. A text whose item stands elsewhere moves,
a text on a number that now belongs to another item goes.

Reports by default; ``--write`` changes the database. Only sessions up to
``LAST_SESSION``: later ones are kept right by ``save_session``. A second run
finds nothing — the first one freezes today's agenda of every session it
touches and dates the moved texts to it.

    .venv/bin/python scripts/realign_item_texts.py [--db data/council.sqlite] [--write]
"""
from __future__ import annotations

import argparse
import json
import sys
from collections import defaultdict
from datetime import UTC, datetime
from pathlib import Path
from types import SimpleNamespace

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))

from council.course import renumbered, strip_result  # noqa: E402
from council.store import CouncilStore  # noqa: E402
from council.watcher import _agenda_hash  # noqa: E402

#: The last session before texts began to follow their items.
LAST_SESSION = "2026-12-24"


def _items(rows: list[dict]) -> dict[str, dict]:
    return {r["item_number"]: {"title": strip_result(r["title"]), "template_number": r["template_number"] or ""}
            for r in rows if r.get("item_number")}


def realign(store: CouncilStore, *, write: bool) -> dict[str, int]:
    conn = store._conn
    agendas = _by_session(conn.execute(
        "SELECT a.ksinr, a.item_number, a.title, a.template_number, a.is_public FROM council_agenda_items a "
        "JOIN council_sessions s USING (ksinr) WHERE s.session_date <= ? ORDER BY a.id", (LAST_SESSION,)))
    today = {ksinr: _items(rows) for ksinr, rows in agendas.items()}
    snapshots: dict[int, list[tuple[str, str, dict[str, dict]]]] = defaultdict(list)
    for r in conn.execute("SELECT ksinr, agenda_hash, items_json, created_at FROM agenda_snapshots ORDER BY created_at"):
        rows = [{"item_number": i.get("item_number") or i.get("number"), "title": i.get("title"),
                 "template_number": i.get("template_number")} for i in json.loads(r["items_json"])]
        snapshots[r["ksinr"]].append((r["created_at"], r["agenda_hash"], _items(rows)))

    count = {"texts": 0, "without snapshot": 0, "moved": 0, "dropped": 0}
    touched: set[int] = set()
    now = datetime.now(UTC).replace(tzinfo=None).isoformat(timespec="seconds")
    for table in store.ITEM_TEXT_TABLES:
        for ksinr, rows in _by_session(conn.execute(f"SELECT * FROM {table} ORDER BY created_at")).items():
            if ksinr not in today:
                continue
            moves: list[tuple[dict, str | None]] = []
            for row in rows:
                count["texts"] += 1
                then = _agenda_of(row, snapshots.get(ksinr, []))
                if then is None or row["item_number"] not in then:
                    count["without snapshot"] += 1
                    continue
                new = renumbered(then, today[ksinr])[row["item_number"]]
                if new != row["item_number"] and (new or row["item_number"] in today[ksinr]):
                    moves.append((row, new))
            if not moves:
                continue
            count["moved"] += sum(1 for _, new in moves if new)
            count["dropped"] += sum(1 for _, new in moves if not new)
            print(f"{table} {ksinr}: " + ", ".join(f"{r['item_number']} → {new or 'weg'}" for r, new in moves))
            if not write:
                continue
            touched.add(ksinr)
            with conn:
                for row, _ in moves:
                    conn.execute(f"DELETE FROM {table} WHERE ksinr = ? AND item_number = ?", (ksinr, row["item_number"]))
                for row, new in moves:
                    if new:
                        fresh = {**row, "item_number": new, "created_at": now}
                        # A text written later, for the agenda of today, stays.
                        conn.execute(f"INSERT OR IGNORE INTO {table} ({', '.join(fresh)}) "
                                     f"VALUES ({', '.join('?' * len(fresh))})", tuple(fresh.values()))
    for ksinr in touched:
        store.save_agenda_snapshot(ksinr, _agenda_hash([SimpleNamespace(**r) for r in agendas[ksinr]]), [
            {k: r[k] for k in ("item_number", "title", "template_number")} for r in agendas[ksinr]])
    return count


def _by_session(rows) -> dict[int, list[dict]]:
    out: dict[int, list[dict]] = defaultdict(list)
    for r in rows:
        out[r["ksinr"]].append(dict(r))
    return out


def _agenda_of(row: dict, snapshots: list[tuple[str, str, dict[str, dict]]]) -> dict[str, dict] | None:
    """The agenda a text was written for: the one with its hash, else the
    latest one frozen before it."""
    before = [s for s in snapshots if s[0] <= row["created_at"]]
    exact = [s for s in snapshots if s[1] == row.get("agenda_hash")]
    if exact and (not before or before[-1][0] <= exact[0][0]):
        return exact[0][2]
    return before[-1][2] if before else (exact[0][2] if exact else None)


def main() -> None:
    ap = argparse.ArgumentParser(description=(__doc__ or "").splitlines()[0])
    ap.add_argument("--db", default=str(ROOT / "data" / "council.sqlite"))
    ap.add_argument("--write", action="store_true", help="change the database, not only report")
    args = ap.parse_args()
    count = realign(CouncilStore(args.db), write=args.write)
    print(", ".join(f"{k}: {v}" for k, v in count.items()) + ("" if args.write else "  (nur Bericht)"))


if __name__ == "__main__":
    main()
