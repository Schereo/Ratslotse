#!/usr/bin/env python3
"""Give speeches the title of their agenda item where only the number is stored.

Since the minutes are read with PyMuPDF, the title of an item stands on the
line below its number. ``council/wortbeitraege.py`` looked for it on the same
line only, so about 19,000 speeches say "12.1" instead of "12.1 Fliegerhorst
Oldenburg – Masterplan" (found 26.12.2026). The search finds such a speech
only if somebody repeats the subject.

The title comes from the stored minutes; no model is asked. The vector of
each changed speech is computed anew, in batches, so that never more than
``BATCH`` speeches lack one. A second run finds nothing left to do.

Usage::

    python scripts/fix_speech_titles.py               # report, changes nothing
    python scripts/fix_speech_titles.py --schreiben   # write, with new vectors
    python scripts/fix_speech_titles.py --schreiben --ohne-vektoren
"""
from __future__ import annotations

import argparse
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))

from council import wortbeitraege  # noqa: E402
from council.store import CouncilStore  # noqa: E402

COUNCIL_DB = ROOT / "data" / "council.sqlite"
BATCH = 500


def process(db: Path, write: bool = False, vectors: bool = True) -> dict[str, int]:
    store = CouncilStore(db)
    stats = {"bare": 0, "titled": 0, "vectors": 0}
    pending: list[tuple[dict, str]] = []

    def flush() -> None:
        if write and pending:
            store.set_speech_titles(pending)
            if vectors:
                from council import embeddings
                stats["vectors"] += embeddings.embed_wortbeitraege_missing(store)
            print(f"  {stats['titled']} titled", flush=True)
        pending.clear()

    try:
        for ksinr, speeches in store.speeches_with_bare_number().items():
            titles = wortbeitraege.titles_by_number(store.protocol_raw_text(ksinr) or "")
            stats["bare"] += len(speeches)
            for speech in speeches:
                top = wortbeitraege.with_title(speech["top"], titles)
                if top and top != speech["top"] and " " in top:
                    pending.append((speech, top))
                    stats["titled"] += 1
            if len(pending) >= BATCH:
                flush()
        flush()
    finally:
        store.close()
    end = f", {stats['vectors']} new vectors" if write else " (nothing written)"
    print(f"{stats['bare']} speeches with a bare number, {stats['titled']} get a title{end}")
    return stats


def main() -> int:
    ap = argparse.ArgumentParser(description=__doc__,
                                 formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--db", type=Path, default=COUNCIL_DB)
    ap.add_argument("--schreiben", action="store_true", help="write (default: report only)")
    ap.add_argument("--ohne-vektoren", action="store_true",
                    help="leave the vectors to the weekly run of embed_decisions.py")
    args = ap.parse_args()
    process(args.db, write=args.schreiben, vectors=not args.ohne_vektoren)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
