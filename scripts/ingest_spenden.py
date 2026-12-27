#!/usr/bin/env python3
"""Zuwendungen an die Stadt aus den Ratsbeschlüssen in den Bestand holen.

Die einzige Finanz-Schicht des Bereichs, die **nichts lädt**: Ihre Quelle
liegt schon da — die Beschlusszeilen aus den Protokollen und die
Vorlagen-Volltexte, die ``check_protocols.py`` ohnehin nachzieht. Der Lauf
liest sie, prüft jede Zeile gegen ihre Zweitstelle (``council/donations.py``)
und schreibt, was besteht.

Daraus folgt die Reihenfolge im Ops-Workflow: **nach**
``backfill_anlagen_texte.py``. Ohne Vorlagen-Volltext gibt es keine
Zweitstelle, und ohne Zweitstelle keine Zeile.

Aufruf::

    python scripts/ingest_spenden.py [--trockenlauf] [--schrumpf-erlauben]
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

from council import finanzquellen, herkunft as h, donations  # noqa: E402
from council import ris  # noqa: E402
from council.store import CouncilStore  # noqa: E402

COUNCIL_DB = Path(os.getenv("COUNCIL_DB") or ROOT / "data" / "council.sqlite")

#: Der Beleg-Text, der bei jeder Zeile steht. Die Vorlage selbst ist der
#: Anker (``document_id``); dieses Label sagt, was für ein Dokument das ist.
LABEL = "Ratsvorlage „Annahme von Zuwendungen“ im Bürgerinformationssystem"


def _lauf_herkunft(result: dict) -> h.Herkunft:
    """Die Herkunft des **Laufs** — für die verworfenen Zeilen.

    Sie zeigt auf die Suche im Bürgerinfo statt auf ein einzelnes Dokument:
    Eine verworfene Zeile hat ihren Beleg ja gerade nicht."""
    years = [v["year"] for v in result["vorlagen"]]
    spanne = f"{min(years)}–{max(years)}" if years else "—"
    return h.Herkunft(
        kind="ris",
        url=ris.SEARCH_URL,
        label=LABEL,
        citation=donations.FUNDSTELLE,
        as_of=f"Sitzungsjahre {spanne}",
        probe=[donations.ZWEITSTELLE],
        probe_result=donations.probennachweis(result))


def main() -> int:
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("--db", type=Path, default=COUNCIL_DB)
    ap.add_argument("--trockenlauf", action="store_true")
    ap.add_argument("--schrumpf-erlauben", action="store_true")
    args = ap.parse_args()

    store = CouncilStore(args.db)
    try:
        roh = [z for z in store.zuwendungsbeschluesse()
               if (z.get("session_date") or "") >= str(donations.SINCE)]
        result = donations.lies(roh)
        vorlagen, verworfen = result["vorlagen"], result["verworfen"]

        print(f"Beschlusszeilen gelesen: {result['probes'].get('zeilen', 0)}")
        print(f"Vorlagen mit Zweitstelle: {len(vorlagen)}")
        print(f"Zeilen ohne Zweitstelle:  {len(verworfen)}")
        for j in result["years"]:
            print(f"  {j['year']}  {donations.euro(j['amount']):>14} €  "
                  f"{j['vorlagen']:>2} Vorlagen "
                  f"(Rat {j['rat']}, VA {j['verwaltungsausschuss']})")
        for v in verworfen:
            print(f"  ohne Beleg: {v['template_number']} — {v['reason']}", file=sys.stderr)

        if args.trockenlauf:
            print("Trockenlauf — nichts gespeichert.")
            return 0

        # Bestandsschutz: Wenn ein abgebrochener Volltext-Lauf die halben
        # Vorlagen ohne `raw_text` zurücklässt, sähe dieser Lauf nur die
        # Hälfte der Zweitstellen — und ersetzte damit eine vollständige
        # Reihe durch eine halbe.
        p = finanzquellen.Protokoll()
        if not finanzquellen.bestandsschutz(
                p, "Zuwendungen", len(store.get_spenden()), len(vorlagen),
                schuetzen=not args.schrumpf_erlauben):
            for row in p.warnungen:
                print(row.strip(), file=sys.stderr)
            print("ABBRUCH: Der vorhandene Bestand bleibt unangetastet. Wenn das "
                  "Schrumpfen Absicht ist: --schrumpf-erlauben.", file=sys.stderr)
            return 1
        for row in p.zeilen:
            print(row.strip())

        # Je Zeile ihre eigene Herkunft: Jede Vorlage ist ein eigenes PDF, und
        # der Beleg-Chip soll auf genau dieses zeigen — nicht auf „irgendeine
        # der 148 Vorlagen". Die bestandenen Proben stehen ebenfalls je Zeile;
        # 211 von 212 tragen zusätzlich den Protokollabgleich, und wer die
        # eine Zeile ohne ihn ansieht, soll das lesen können.
        for v in vorlagen:
            v["herkunft"] = h.Herkunft(
                kind="ris",
                document_id=v.get("document_id"),
                url=v.get("dokument_url") or ris.SEARCH_URL,
                label=f"{LABEL} — Vorlage {v['template_number']}",
                citation=donations.FUNDSTELLE,
                as_of=f"Sitzung vom {v['session_date']}",
                probe=v["probes"],
                probe_result=(
                    f"Beschlossen {donations.euro(v['amount'])} Euro; derselbe "
                    f"Betrag steht im Abschnitt zu den finanziellen Auswirkungen "
                    + ("noch einmal." if v["second_mention"] == "identisch"
                       else f"als Zerlegung in {v['teile']} Teilbeträge, die sich "
                            f"auf den Cent aufaddieren.")))

        # Erledigt ist auch, was es als Beschluss gar nicht mehr gibt: 21/0694
        # stand nach einem Protokoll-Neulauf in keiner Beschlusszeile mehr,
        # sein „fehlt"-Eintrag aber blieb stehen.
        im_lauf = {z.get("template_number") for z in roh}
        weg = [v["template_number"] for v in store.get_spenden_verworfen()
               if v["template_number"] not in im_lauf]
        n = store.save_spenden(vorlagen, verworfen, _lauf_herkunft(result),
                                erledigt=[*result.get("erledigt", ()), *weg])
        print(f"  gespeichert: {n} Vorlagen, {len(verworfen)} verworfene Zeilen")

        store.herkunft_aufraeumen()
        luecken = {t: k for t, k in store.herkunft_luecken().items()
                   if t.startswith("council_donations")}
        if luecken:
            print(f"WARNUNG: Zeilen ohne Herkunft: {luecken}", file=sys.stderr)
    finally:
        store.close()
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
