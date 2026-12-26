#!/usr/bin/env python3
"""Hold the stored minutes to their public part.

``council/protocols.py::public_part`` cuts while reading; this script applies
the same rule to what is already stored: it shortens the text and deletes the
decisions and speeches whose item stands only in the part that is cut, with
everything that hangs on them (embeddings, search index, links, bookmarks).
Decisions and speeches on public items keep their ids.

Reports by default and names numbers only, never titles. ``--write`` changes
the databases; a second run finds nothing. It refuses while a decision or
speech is worded only in the cut part but carries a public item number, and it
names the tables whose derived texts still quote a deleted title.

    .venv/bin/python scripts/fix_minutes_public_part.py [--db …] [--accounts …] [--write]
"""
from __future__ import annotations

import argparse
import json
import os
import re
import sys
from pathlib import Path

from dotenv import load_dotenv

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))
sys.path.insert(0, str(ROOT / "scripts"))
load_dotenv(ROOT / ".env")

from council import protocols  # noqa: E402
from council.store import CouncilStore  # noqa: E402
from fix_unsupported_decisions import delete_references, find_traces  # noqa: E402
from kern.store import Store  # noqa: E402

#: Not "zu TOP 15": that is an attendance note, no section.
_SECTION = re.compile(r"^[ \t]*zu\s+(?:[ÖN]\s*)?(\d+(?:\.\d+)*)", re.M)
_NUMBER = re.compile(r"\s*(?:[ÖN]\s*)?(\d+(?:\.\d+)*(?:/\d+(?:\.\d+)*)*)")


def _numbers(value: str | None) -> set[str]:
    """"10.2/10.3" and "Ö 7 Haushalt" → the bare item numbers."""
    m = _NUMBER.match(value or "")
    return set(m.group(1).split("/")) if m else set()


def _only_in(closed: str, public: str, row: dict) -> bool:
    return protocols.decision_supported(row, closed) and not protocols.decision_supported(row, public)


def affected(conn) -> list[dict]:
    out = []
    for p in conn.execute("SELECT ksinr, raw_text, page_offsets FROM council_protocols WHERE raw_text IS NOT NULL"):
        closed = "\n".join(p["raw_text"][a:b] for a, b in protocols.closed_parts(p["raw_text"]))
        if not closed:
            continue
        text, offsets = protocols.public_part(p["raw_text"], json.loads(p["page_offsets"] or "[]"))
        numbers = set(_SECTION.findall(closed)) - set(_SECTION.findall(text))
        norm = protocols._norm_support(closed), protocols._norm_support(text)  # noqa: SLF001
        row = {"ksinr": p["ksinr"], "text": text, "offsets": offsets, "cut": len(p["raw_text"]) - len(text),
               "decisions": [], "titles": [], "speeches": [], "unclear": 0}
        for d in conn.execute("SELECT id, item_number, parent_item, title, official_text "
                              "FROM council_decisions WHERE ksinr = ?", (p["ksinr"],)):
            if (own := _numbers(d["item_number"] or d["parent_item"])) and own <= numbers:
                row["decisions"].append(d["id"])
                row["titles"].append(d["title"] or "")
            elif _only_in(*norm, dict(d)):
                row["unclear"] += 1
        for s in conn.execute("SELECT id, top, text FROM council_speeches WHERE ksinr = ?", (p["ksinr"],)):
            if (own := _numbers(s["top"])) and own <= numbers:
                row["speeches"].append(s["id"])
            elif _only_in(*norm, {"title": s["text"]}):
                row["unclear"] += 1
        out.append(row)
    return out


def clean(conn, rows: list[dict]) -> None:
    """Runs inside the caller's transaction."""
    decisions = [i for r in rows for i in r["decisions"]]
    speeches = [i for r in rows for i in r["speeches"]]
    print("Abhängige Zeilen:", delete_references(conn, decisions, ohne=("council_decisions",)))
    for ids, statements in (
            (decisions, ("DELETE FROM council_decisions WHERE id IN ({})",)),
            (speeches, ("DELETE FROM council_speeches_fts WHERE rowid IN ({})",
                        "DELETE FROM council_speeches_embeddings WHERE contribution_id IN ({})",
                        "DELETE FROM council_matter_items WHERE item_type = 'speech' AND item_id IN ({})",
                        "DELETE FROM council_entity_mentions WHERE item_type = 'speech' AND item_id IN ({})",
                        "DELETE FROM council_curated_dossier_items WHERE item_type = 'speech' AND item_id IN ({})",
                        "DELETE FROM council_speeches WHERE id IN ({})"))):
        for sql in statements if ids else ():
            conn.execute(sql.format(",".join("?" * len(ids))), ids)
    for r in rows:
        conn.execute("UPDATE council_protocols SET raw_text = ?, page_offsets = ? WHERE ksinr = ?",
                     (r["text"], json.dumps(r["offsets"]) if r["offsets"] else None, r["ksinr"]))


def main() -> None:
    ap = argparse.ArgumentParser(description=(__doc__ or "").splitlines()[0])
    ap.add_argument("--db", default=os.environ.get("COUNCIL_DB") or str(ROOT / "data" / "council.sqlite"))
    ap.add_argument("--accounts", default=os.environ.get("RATSLOTSE_DB") or str(ROOT / "data" / "ratslotse.sqlite"))
    ap.add_argument("--write", action="store_true", help="change the databases, not only report")
    args = ap.parse_args()
    for path in (args.db, args.accounts):
        if not Path(path).exists():
            raise SystemExit(f"{path} gibt es nicht.")
    store = CouncilStore(args.db)
    try:
        rows = affected(store._conn)  # noqa: SLF001
        print(f"{len(rows)} Protokolle, {sum(len(r['decisions']) for r in rows)} Beschlüsse, "
              f"{sum(len(r['speeches']) for r in rows)} Wortbeiträge, {sum(r['cut'] for r in rows)} Zeichen"
              + ("" if args.write else "  (nur Bericht)"))
        print("Abgeleitete Texte mit einem der Titel:",
              find_traces(store._conn, [t for r in rows for t in r["titles"]]) or "keine")  # noqa: SLF001
        unclear = {r["ksinr"]: r["unclear"] for r in rows if r["unclear"]}
        if unclear:
            print("Nicht zuzuordnen (Sitzung: Zeilen), erst von Hand klären:", unclear)
        if not rows or not args.write or unclear:
            return
        with store.transaktion():
            clean(store._conn, rows)  # noqa: SLF001
        store.rebuild_fts()
    finally:
        store.close()
    accounts = Store(args.accounts)
    try:
        with accounts._conn:  # noqa: SLF001
            print("Konten-Datenbank:", delete_references(
                accounts._conn, [i for r in rows for i in r["decisions"]]))  # noqa: SLF001
    finally:
        accounts.close()


if __name__ == "__main__":
    main()
