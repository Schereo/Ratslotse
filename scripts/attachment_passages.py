#!/usr/bin/env python3
"""Passage index of the attachments (council/attachment_passages.py).

Three steps, each resumable and written in batches:

1. **texts** — split every new or changed attachment into passages with page
   and chapter, full-text index (minutes for the whole holdings);
2. **cards** — one small vector set per document (label, template, outline);
3. **vectors** — int8 vectors per passage window (``--vektoren``; hours for
   the whole holdings, measured about 20 windows per second on a notebook).

    python scripts/attachment_passages.py               # texts + cards
    python scripts/attachment_passages.py --vektoren    # and the passage vectors
    python scripts/attachment_passages.py --minuten 50  # stop after 50 minutes

The first build on a server is run by hand. After that weekly_enrich keeps it
up to date with ``--nachziehen``: only new and changed attachments, and nothing
at all where no index was built.
Steps aside for a deploy (``kern/stopp.py``).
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

from council import attachment_passages as ap  # noqa: E402
from council.store import CouncilStore  # noqa: E402
from kern.stopp import Stopp  # noqa: E402

COUNCIL_DB = Path(os.environ.get("COUNCIL_DB") or ROOT / "data" / "council.sqlite")


def main() -> dict:
    parser = argparse.ArgumentParser(description="Stellen-Index der Anlagen bauen")
    parser.add_argument("--db", default=str(COUNCIL_DB))
    parser.add_argument("--limit", type=int, default=None, help="höchstens so viele Anlagen")
    parser.add_argument("--vektoren", action="store_true", help="auch die Vektoren je Stelle (Stunden)")
    parser.add_argument("--minuten", type=float, default=None, help="Frist für diesen Lauf")
    parser.add_argument("--nachziehen", action="store_true",
                        help="nur neue und geänderte Anlagen; ohne gebauten Index nichts tun")
    args = parser.parse_args()
    stopp = Stopp(daten_dir=Path(args.db).parent,
                  frist_sekunden=args.minuten * 60 if args.minuten else None)

    def halt() -> bool:
        return stopp.grund() is not None

    store = CouncilStore(Path(args.db))
    try:
        if args.nachziehen and not ap.has_index(store):
            print("Kein Stellen-Index gebaut — nichts nachzuziehen.", flush=True)
            return {}
        stats: dict = dict(ap.build_texts(store, stop=halt, limit=args.limit,
                                          progress=lambda s: print(s, flush=True)))
        from council import embeddings

        stats["card_windows"] = ap.build_cards(store, embeddings.embed_local, stop=halt)
        if args.vektoren:
            stats["passage_windows"] = ap.build_vectors(
                store, embeddings.embed_local, stop=halt, progress=lambda s: print(s, flush=True))
        con = store._conn
        stats["docs_total"] = con.execute("SELECT COUNT(*) FROM council_attachment_docs").fetchone()[0]
        stats["passages_total"] = con.execute(
            "SELECT COUNT(*) FROM council_attachment_passages").fetchone()[0]
        if (grund := stopp.grund()) is not None:
            stats["stopped"] = grund.schluessel
        print(stats, flush=True)
        return stats
    finally:
        store.close()


if __name__ == "__main__":
    from kern.alerts import run_guarded

    run_guarded("attachment_passages", main)
