#!/usr/bin/env python3
"""Put texts and topic matches back on the agenda item they were made for.

Until 24.12.2026 ``save_session`` left them behind when an agenda was
renumbered (``CouncilStore._texts_follow_items``). ``agenda_snapshots`` still
knows which item a number meant on the day a text was written; this script
holds that against today's agenda. A text whose item stands elsewhere moves,
a text on a number that now belongs to another item goes.

Reports by default; ``--write`` changes the database. Only sessions up to
``LAST_SESSION``: later ones are kept right by ``save_session``. A second run
finds nothing: moving a text dates it to the day of the move, here as in
``save_session``, and texts dated ``SETTLED`` or later are left alone.

Topic matches lie in the accounts database and had the same fault. The script
gives those without one the title their number had back then; from there on
``council/item_place.py`` keeps them right.

    .venv/bin/python scripts/realign_item_texts.py [--db …] [--accounts …] [--write]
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

from council.course import renumbered  # noqa: E402
from council.item_place import follow_items, identities  # noqa: E402
from council.store import CouncilStore  # noqa: E402
from council.watcher import _agenda_hash  # noqa: E402
from kern.store import Store  # noqa: E402

#: The last session before texts began to follow their items.
LAST_SESSION = "2026-12-24"
#: From this day on a text was written for the agenda of its day or moved with
#: its item. The snapshots alone cannot tell: the watcher freezes an agenda
#: only after the texts have moved, and they would move once more.
SETTLED = "2026-12-25"


def _snapshots(conn) -> dict[int, list[tuple[str, str, dict[str, dict]]]]:
    out: dict[int, list[tuple[str, str, dict[str, dict]]]] = defaultdict(list)
    for r in conn.execute("SELECT ksinr, agenda_hash, items_json, created_at FROM agenda_snapshots ORDER BY created_at"):
        rows = [{"item_number": i.get("item_number") or i.get("number"), "title": i.get("title"),
                 "template_number": i.get("template_number")} for i in json.loads(r["items_json"])]
        out[r["ksinr"]].append((r["created_at"], r["agenda_hash"], identities(rows)))
    return out


def realign(store: CouncilStore, *, write: bool) -> dict[str, int]:
    conn = store._conn
    agendas = _by_session(conn.execute(
        "SELECT a.ksinr, a.item_number, a.title, a.template_number, a.is_public FROM council_agenda_items a "
        "JOIN council_sessions s USING (ksinr) WHERE s.session_date <= ? ORDER BY a.id", (LAST_SESSION,)))
    today = {ksinr: identities(rows) for ksinr, rows in agendas.items()}
    snapshots = _snapshots(conn)

    count = {"texts": 0, "without snapshot": 0, "moved": 0, "dropped": 0}
    touched: set[int] = set()
    now = max(datetime.now(UTC).replace(tzinfo=None).isoformat(timespec="seconds"), SETTLED)
    for table in store.ITEM_TEXT_TABLES:
        for ksinr, rows in _by_session(conn.execute(f"SELECT * FROM {table} ORDER BY created_at")).items():
            if ksinr not in today:
                continue
            moves: list[tuple[dict, str | None]] = []
            for row in rows:
                count["texts"] += 1
                if row["created_at"] >= SETTLED:
                    continue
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


def realign_matches(accounts: Store, store: CouncilStore, *, write: bool) -> dict[str, int]:
    """Give every old match the title its number had when it was made, then let
    it follow. Without a frozen agenda the item of today counts."""
    snapshots = _snapshots(store._conn)
    exact = {}
    for r in store._conn.execute("SELECT ksinr, items_json FROM agenda_snapshots"):
        items = [{"template_number": "", "is_public": True, **i} for i in json.loads(r["items_json"])]
        if all("item_number" in i for i in items):
            exact[r["ksinr"], _agenda_hash([SimpleNamespace(**i) for i in items])] = identities(items)
    count = {"matches": 0, "without snapshot": 0}
    old, new = [], []
    for row in accounts.agenda_match_rows():
        count["matches"] += 1
        if row["title"]:
            continue
        number = row["item_number"]
        # The agenda that was matched, else the latest one frozen before.
        then = (exact.get((row["ksinr"], (row["agenda_hash"] or "").split(":")[0]))
                or _agenda_of({**row, "created_at": row["matched_at"]}, snapshots.get(row["ksinr"], [])) or {})
        if number not in then:
            count["without snapshot"] += 1
            then = identities(store.agenda_items(row["ksinr"]))
        if number in then:
            old.append(row)
            new.append({**row, **then[number]})
    if write:
        accounts.replace_match_rows(old, new)
        return {**count, **follow_items(accounts, store)}
    return {**count, **follow_items(_Preview(new, accounts.item_note_rows()), store)}


class _Preview:
    """What ``follow_items`` would do, without doing it."""

    def __init__(self, matches: list[dict], notes: list[dict]):
        self.agenda_match_rows = lambda: matches
        self.item_note_rows = lambda ksinr=None: notes
        self.replace_match_rows = lambda old, new: None
        self.move_item_notes = lambda rows: None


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
    ap.add_argument("--accounts", default=str(ROOT / "data" / "ratslotse.sqlite"))
    ap.add_argument("--write", action="store_true", help="change the database, not only report")
    args = ap.parse_args()
    store = CouncilStore(args.db)
    for count in (realign(store, write=args.write),
                  realign_matches(Store(args.accounts), store, write=args.write)):
        print(", ".join(f"{k}: {v}" for k, v in count.items()) + ("" if args.write else "  (nur Bericht)"))


if __name__ == "__main__":
    main()
