#!/usr/bin/env python3
"""Kontonummern und Anschriften aus dem vorhandenen Bestand nehmen.

Die Backfills bereinigen seit dem 20.08.2026 beim Speichern
(`council/kontaktdaten.entfernen`). Was vorher hereinkam, steht aber noch da:
gemessen am Prod-Stand **81 IBAN, 42 BIC und 1.382 Anschriften** in 606
Anlagen. Dieses Skript holt das nach — einmal, dann ist es erledigt.

    python scripts/bereinige_kontaktdaten.py --trocken   # nur zählen
    python scripts/bereinige_kontaktdaten.py             # schreiben

DER EINGRIFF IST UNUMKEHRBAR. Was hier herausfällt, ist ohne erneutes Laden
des PDF weg. Deshalb fasst das Skript nur an, was nachweislich kein Parser
braucht: Kontonummern und vollständige Postanschriften. Telefon und E-Mail
bleiben im Bestand und werden erst am Suchindex maskiert.

WAS ES NICHT ANFASST: Straßennamen ohne Postleitzahl dahinter („Sanierung
Butjadinger Straße 61"). Der halbe Investitionsbereich besteht daraus, und
`kontaktdaten._ANSCHRIFT` erkennt eine Anschrift nur am Stück.

Nach dem Lauf müssen die Chunk-Vektoren neu gerechnet werden: Ihr `text_hash`
hängt am Text, und der hat sich geändert. `scripts/embed_anlagen.py` erledigt
das von allein, weil der Hash nicht mehr passt.
"""
from __future__ import annotations

import argparse
import json
import os
import sys
from pathlib import Path

from dotenv import load_dotenv

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))
load_dotenv(ROOT / ".env")

from council import evidence, unterlagen_seiten  # noqa: E402
from council.kontaktdaten import (  # noqa: E402
    enthaelt_kontaktdaten,
    entfernen,
    zaehlen,
)
from council.store import CouncilStore  # noqa: E402

COUNCIL_DB = Path(os.environ.get("COUNCIL_DB") or ROOT / "data" / "council.sqlite")

#: Wo überall Volltext liegt. Alle drei Tabellen tragen Kontaktdaten — die
#: Vorlagen deutlich weniger (6 Dokumente), aber „deutlich weniger" ist kein
#: Grund, sie stehen zu lassen. Die Anlagen am Punkt fehlten hier bis
#: 23.12.2026: 246 von 502 trugen eine Kontonummer oder Anschrift.
TABELLEN = (("council_attachments", "document_id"), ("council_templates", "kvonr"),
            ("council_agenda_attachments", "id"))


def cleaned(text: str, offsets: list[int] | None) -> tuple[str, list[int] | None]:
    """The text without account numbers and addresses, and where its pages
    start now. Cleaned page by page, because every removal moves the pages
    behind it; ``None`` if something ran across a page break."""
    pages = evidence.pages_from_offsets(text, [0, *offsets[1:]]) if offsets else None
    if not pages or "".join(pages) != text:
        return entfernen(text), None
    pages = [entfernen(page) for page in pages]
    whole = "".join(pages)
    if entfernen(whole) != whole:
        return entfernen(whole), None
    starts, position = [], 0
    for page in pages:
        starts.append(position)
        position += len(page)
    return whole, starts


def main() -> dict:
    ap = argparse.ArgumentParser(
        description="Kontonummern und Anschriften aus dem Bestand nehmen")
    ap.add_argument("--trocken", action="store_true",
                    help="nur zählen, nichts schreiben")
    ap.add_argument("--db", default=str(COUNCIL_DB))
    args = ap.parse_args()

    store = CouncilStore(Path(args.db))
    store._conn.text_factory = str  # noqa: SLF001 — writes the texts back, so read them unchanged
    gesamt = {"iban": 0, "bic": 0, "anschrift": 0}
    n_reports: list[str] = []
    try:
        # A document can hang in two tables; its page starts belong to the text of
        # the first, the one every reader takes.
        profiled: set[int] = set()
        for tabelle, key in TABELLEN:
            try:
                rows = store._conn.execute(  # noqa: SLF001
                    f"SELECT {key} AS id, document_id, raw_text FROM {tabelle} "
                    f"WHERE raw_text IS NOT NULL AND raw_text != ''").fetchall()
            except Exception as fehler:  # noqa: BLE001 — Tabelle kann fehlen
                n_reports.append(f"{tabelle}: {fehler}")
                continue

            betroffen, zeichen_vorher, zeichen_nachher = 0, 0, 0
            aenderungen: list[tuple[str, int]] = []
            profiles: list[tuple[str | None, str, int]] = []
            for r in rows:
                alt = r["raw_text"]
                z = zaehlen(alt)
                # Nur die harten Arten zählen — Telefon und E-Mail bleiben ja.
                if not (z["iban"] or z["bic"] or z["anschrift"]):
                    continue
                doc = r["document_id"]
                offsets = (store.document_profiles([doc]).get(doc) or {}).get("page_offsets") \
                    if doc and doc not in profiled else None
                neu, starts = cleaned(alt, offsets)
                if neu == alt:
                    continue
                if offsets:
                    profiles.append((json.dumps(starts) if starts else None, unterlagen_seiten.text_hash(neu), doc))
                betroffen += 1
                zeichen_vorher += len(alt)
                zeichen_nachher += len(neu)
                for art in ("iban", "bic", "anschrift"):
                    gesamt[art] += z[art]
                aenderungen.append((neu, r["id"]))

            if aenderungen and not args.trocken:
                with store.transaktion():
                    store._conn.executemany(  # noqa: SLF001
                        f"UPDATE {tabelle} SET raw_text = ? WHERE {key} = ?",
                        aenderungen)
                    store._conn.executemany(  # noqa: SLF001
                        "UPDATE council_documents SET page_offsets = ?, text_hash = ? WHERE document_id = ?",
                        profiles)
            profiled.update(r["document_id"] for r in rows if r["document_id"])
            print(f"  {tabelle:26} {betroffen:>5} Dokumente · "
                  f"{zeichen_vorher - zeichen_nachher:>7,} Zeichen entfernt"
                  + ("  (Trockenlauf)" if args.trocken else ""), flush=True)

        # DIE CHUNKS SIND EINE ZWEITE KOPIE. Was `council_attachments.raw_text`
        # verlässt, steht in `council_anlage_embeddings.chunk_text` weiter —
        # dort landete es, bevor es die Maskierung gab, und es bliebe dort,
        # bis jemand zufällig die Embeddings neu rechnet.
        #
        # Der erste OCR-Lauf über den ganzen Bestand (20.08.2026) hat das
        # sichtbar gemacht: 374 Chunks mit Kontaktdaten, und der Lauf endete
        # deshalb rot. Richtig so — aber die Meldung allein räumt nichts weg.
        #
        # Gelöscht statt umgeschrieben: Ein Chunk ist ein Textstück MIT
        # Vektor. Den Text zu ändern und den Vektor stehen zu lassen hieße,
        # eine Suche auf etwas antworten zu lassen, das dort nicht mehr steht.
        # `embed_anlagen.py` baut sie beim nächsten Lauf aus dem maskierten
        # Text neu — der Hash passt ohnehin nicht mehr.
        chunks = 0
        if not args.trocken:
            try:
                betroffen = [r[0] for r in store._conn.execute(  # noqa: SLF001
                    "SELECT rowid, chunk_text FROM council_anlage_embeddings")
                    if enthaelt_kontaktdaten(r[1])]
                if betroffen:
                    with store.transaktion():
                        store._conn.executemany(  # noqa: SLF001
                            "DELETE FROM council_anlage_embeddings WHERE rowid = ?",
                            [(r,) for r in betroffen])
                chunks = len(betroffen)
            except Exception as fehler:  # noqa: BLE001 — Tabelle kann fehlen
                n_reports.append(f"council_anlage_embeddings: {fehler}")

        print(f"\nEntfernt: {gesamt['iban']} IBAN, {gesamt['bic']} BIC, "
              f"{gesamt['anschrift']} Anschriften.", flush=True)
        if chunks:
            print(f"Dazu {chunks} Chunk(s) mit Kontaktdaten gelöscht — "
                  "embed_anlagen.py baut sie maskiert neu.", flush=True)
        if args.trocken:
            print("Trockenlauf — nichts geschrieben.", flush=True)
        else:
            print("Die Chunk-Vektoren rechnet embed_anlagen.py beim nächsten "
                  "Lauf neu: Ihr Hash passt nicht mehr.", flush=True)
        return {**gesamt, "chunks": chunks,
                "trocken": int(args.trocken), "befund": n_reports}
    finally:
        store.close()


if __name__ == "__main__":
    from kern.alerts import run_guarded

    run_guarded("bereinige_kontaktdaten", main)
