#!/usr/bin/env python3
"""Correct single automatic summaries of speeches that got the minutes wrong.

Found on 22.12.2026, when the 108 summaries shown on the nine topic pages were
read against the minutes: two said the opposite or more than the minutes do,
six left out or shifted something a reader needs. The corrections are written
by hand from the minutes; no model is involved.

Each entry names the session, the agenda item and the exact old text. If the
minutes are extracted anew, the old text is gone and the entry does nothing —
then read the new summary, do not adapt the entry.

Usage::

    python scripts/fix_speech_summaries.py               # report, changes nothing
    python scripts/fix_speech_summaries.py --schreiben   # write, then new vectors
"""
from __future__ import annotations

import argparse
import sys
from pathlib import Path
from typing import NamedTuple

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))

from council.store import CouncilStore  # noqa: E402

COUNCIL_DB = ROOT / "data" / "council.sqlite"


class Correction(NamedTuple):
    ksinr: int
    top: str
    speaker: str
    #: The part of the summary that is wrong, and what the minutes say.
    wrong: str
    right: str


CORRECTIONS: tuple[Correction, ...] = (
    # Council 26.06.2023, minutes p. 23: he misses these things in the plan —
    # the summary read as if he objected to them. That his group votes
    # differently he only states.
    Correction(
        4089, "9.1", "Lükermann",
        "bemängelt aber ein Gesamtkonzept für den ÖPNV einschließlich Umland, soziale Komponenten, "
        "attraktive Park-and-Ride-Angebote und die Beteiligung der Innenstadt-Kaufleute. Die "
        "vorgezogene Erhöhung der Parkgebühren und die fehlende Einigkeit der Gruppe FDP/Volt seien "
        "problematisch; er werde dennoch zustimmen und begrüße den Änderungsantrag von Grünen und SPD.",
        "vermisst aber ein Gesamtkonzept für den ÖPNV einschließlich Umland, soziale Komponenten und "
        "Ideen für attraktivere Park-and-Ride-Angebote. Er kritisiert, dass die Kaufleute der "
        "Innenstadt nicht beteiligt und die Parkgebühren vorab erhöht worden seien. Die Gruppe "
        "FDP/Volt werde unterschiedlich abstimmen; er selbst stimme zu und begrüße den "
        "Änderungsantrag von Grünen und SPD."),
    # Council 30.06.2025, minutes p. 21: „vernommen", not taken into account.
    Correction(
        4499, "11.1", "Piechotta",
        "die eingegangenen Stellungnahmen von Verwaltung und Politik berücksichtigt worden seien",
        "Verwaltung und Politik die eingegangenen Stellungnahmen vernommen hätten"),
    # Council 01.06.2026, minutes p. 12: the subsidy and the benefits are two
    # statements; the summary made one the means of the other.
    Correction(
        4692, "6.1", "Prange",
        "Mit einem jährlichen städtischen Zuschuss von etwa 3 Millionen Euro werde das Stadion die "
        "Attraktivität Oldenburgs, das Standortmarketing und die Fachkräftegewinnung unterstützen.",
        "Die Stadt zahle künftig einen jährlichen Zuschuss von etwa 3 Millionen Euro an die "
        "Stadiongesellschaft. Das Stadion werde die Stadt attraktiver machen und dem "
        "Standortmarketing und der Fachkräftegewinnung helfen."),
    # Same debate, minutes p. 16: the club shares the increase, not the price.
    Correction(
        4692, "6.1", "Conty",
        "für vertretbar; der VfB werde sich anteilig beteiligen.",
        "für vertretbar; an der Kostensteigerung werde sich der VfB anteilig beteiligen."),
    # Council 27.04.2020, minutes p. 8: yes to the development plan on one
    # condition.
    Correction(
        3464, "6.2", "Rhode-Fauerbach",
        "dem Verkauf und einem auf weitere Veräußerung zielenden Bebauungsplan könne ihre Fraktion "
        "nicht zustimmen.",
        "den Verkauf lehne ihre Fraktion ab. Einem Bebauungsplan könne sie nur zustimmen, wenn die "
        "Stiftung die Hintergrundstücke selbst bebaue."),
    # Same debate, minutes p. 8/9: the rejection of both motions was missing.
    Correction(
        3464, "6.2", "Freymuth",
        "Er hielt die Orientierung an § 34 BauGB und die Verkleinerung der Grundstücke auf etwa "
        "600 m² für vertretbar und sprach sich dafür aus, Verkaufs- und Bebauungsplanverfahren "
        "parallel zu betreiben.",
        "Er hielt die Bebauung nach § 34 BauGB für unproblematisch und die Verkleinerung der "
        "Grundstücke auf etwa 600 m² für richtig. Verkaufs- und Bebauungsplanverfahren könnten "
        "parallel laufen. Die Änderungsanträge der Gruppe DIE LINKE./Piratenpartei und der Grünen "
        "lehnte er ab."),
    # Council 30.06.2025, minutes p. 24.
    Correction(
        4499, "14.2", "Conty",
        "Der Wirtschaftsplan der Bäderbetriebs sei",
        "Der Wirtschaftsplan der Bäderbetriebsgesellschaft sei"),
    # Council 16.12.2024, minutes p. 34: „mit einem geringen Defizit".
    Correction(
        4300, "11.9", "Adler",
        "mit einem geringeren Defizit aus",
        "mit einem geringen Defizit aus"),
)


def process(db: Path, write: bool = False) -> dict:
    store = CouncilStore(db)
    stats = {"offen": 0, "korrigiert": 0, "ohne Treffer": 0, "Vektoren": 0}
    try:
        for c in CORRECTIONS:
            found = store.speeches_containing(c.ksinr, c.top, c.speaker, c.wrong)
            if len(found) != 1:
                stats["ohne Treffer"] += 1
                print(f"— {c.ksinr} TOP {c.top} {c.speaker}: nichts zu tun")
                continue
            stats["offen"] += 1
            old = found[0]["text"]
            new = old.replace(c.wrong, c.right)
            print(f"\n{c.ksinr} TOP {c.top} {c.speaker}\n  alt: {old}\n  neu: {new}")
            if write:
                store.correct_speech(found[0], new)
                stats["korrigiert"] += 1
        if stats["korrigiert"]:
            from council import embeddings
            stats["Vektoren"] = embeddings.embed_wortbeitraege_missing(store)
    finally:
        store.close()
    print(f"\n{stats}")
    return stats


def main() -> int:
    ap = argparse.ArgumentParser(description=__doc__,
                                 formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--db", type=Path, default=COUNCIL_DB)
    ap.add_argument("--schreiben", action="store_true", help="wirklich schreiben (sonst nur Bericht)")
    args = ap.parse_args()
    process(args.db, write=args.schreiben)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
