#!/usr/bin/env python3
"""Die Schulstatistik des Jahrbuchs einlesen — Schüler*innen und Klassen je Schule.

Quelle: Statistisches Jahrbuch der Stadt Oldenburg, Kapitel 05 (Tabellen 0501,
0503, 0503-1, 0504, 0505, 0507-1, 0508, 0509, 0510, 0511), dazu die Standorte
aus dem Open-Data-Datensatz „Schulstandorte“. Was die Tabellen enthalten, wie
sie geprüft werden und warum die Reihe je Schule nur langsam wächst, steht im
Kopf von ``council/schulstatistik.py``.

Warum dieser Lauf das Archiv liest — und nicht nur die Live-Dateien
---------------------------------------------------------------------
**Jede Ausgabe führt je Schule nur das aktuelle Schuljahr.** Erscheint die
Ausgabe 2026, ist ``0503-2025-az.pdf`` ein 404, und das Internet Archive hat vom
Statistik-Verzeichnis keinen Schnappschuss. Wer nur live liest, hat für immer
ein Schuljahr je Schule. Seit #603 sichert ``scripts/archive_statistik.py``
täglich jede Ausgabe in ``data/archiv/jahrbuch/<dateiname>/``; dieser Lauf liest
**alle**, älteste zuerst, und legt sie zusammen (Muster:
``scripts/ingest_steuertabellen.py``). Ein Schuljahr, das in zwei Ausgaben
steht, muss übereinstimmen — sonst wird es nicht gespeichert.

Was ohne Archiv passiert
-------------------------
Nichts Schlimmes: Der Lauf lädt die Live-Dateien und liest sie allein. Auf einer
frisch geklonten Maschine und in der CI ist das der Normalfall.

Aufruf::

    python scripts/ingest_schulstatistik.py                   # Archiv + Live
    python scripts/ingest_schulstatistik.py --nur-archiv      # ohne Netz
    python scripts/ingest_schulstatistik.py --pdf-ordner DIR  # lokale PDFs
    python scripts/ingest_schulstatistik.py --trockenlauf     # nur zeigen

Exit 0: gespeichert, alle Proben bestanden. Exit 2: gespeichert, aber eine Probe
ist gerissen oder eine Tabelle war nicht lesbar (steht im Protokoll). Exit 1:
nichts gelesen.
"""
from __future__ import annotations

import argparse
import json
import os
import re
import sys
import tempfile
from pathlib import Path
from urllib.parse import urljoin

import requests
from pypdf import PdfReader

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))

from council import archiv  # noqa: E402
from council import finanzquellen  # noqa: E402
from council import herkunft as h  # noqa: E402
from council import schulstatistik as ss  # noqa: E402
from council.store import CouncilStore  # noqa: E402

COUNCIL_DB = Path(os.environ.get("COUNCIL_DB") or ROOT / "data" / "council.sqlite")
_UA = {"User-Agent": "Ratslotse/1.0 (ratslotse.de; Schulstatistik)"}

#: Die Überschriften der Tabellen — für den Herkunftsnachweis neben der Zahl.
TITEL = {
    "0501": "Schülerinnen und Schüler an den allgemeinbildenden Schulen im Schuljahr",
    "0503": "Schülerinnen und Schüler an den Grundschulen im Schuljahr",
    "0503-1": "Schülerinnen und Schüler an den Grundschulen im Ganztagsbereich",
    "0504": "Entwicklung der Schülerinnen- und Schülerzahlen an den Grundschulen",
    "0505": "Schülerinnen und Schüler an den städtischen Integrierten Gesamtschulen",
    "0507-1": "Schülerinnen und Schüler an den städtischen Oberschulen",
    "0508": "Schülerinnen und Schüler an den städtischen Gymnasien",
    "0509": "Schülerinnen und Schüler an den Förderschulen",
    "0510": "Schülerinnen und Schüler an den nichtstädtischen allgemeinbildenden Schulen",
    "0511": "Schülerinnen und Schüler an den Berufsbildenden Schulen - Übersicht",
}


def pdf_text(pfad: Path) -> str:
    """Der Text eines Blatts im **Layout-Modus**: Spalten bleiben Spalten.

    Der Standardmodus von pypdf liest diese Blätter spaltenweise und trennt die
    Schulnamen von ihren Zahlen (Tabelle 0503: erst alle 28 Namen, dann die 28
    Zahlenpaare in anderer Reihenfolge). Im Layout-Modus steht jede Schule mit
    ihren Zahlen in einer Zeile."""
    text = "\n".join((s.extract_text(extraction_mode="layout") or "")
                     for s in PdfReader(str(pfad)).pages)
    return "\n".join(z.rstrip() for z in text.splitlines() if z.strip())


_JAHRBUCH_SEITE: str | None = None


def link_suchen(blatt: ss.Blatt) -> str | None:
    """Den aktuellen Link auf ein Blatt von der Jahrbuch-Seite holen — ``None``,
    wenn die Seite ihn nicht (mehr) führt; dann gilt die hinterlegte Adresse."""
    global _JAHRBUCH_SEITE
    if _JAHRBUCH_SEITE is None:
        antwort = requests.get(ss.JAHRBUCH_URL, headers=_UA, timeout=120)
        antwort.raise_for_status()
        _JAHRBUCH_SEITE = antwort.text
    treffer = blatt.link.search(_JAHRBUCH_SEITE)
    return urljoin(ss.JAHRBUCH_URL, treffer.group(1)) if treffer else None


def _jahr_im_namen(name: str) -> int:
    m = re.search(r"-(\d{4})-", name)
    return int(m.group(1)) if m else 0


def sammle(args, sagen) -> list[tuple[str, str, str | None]]:
    """Alle Fassungen aller Blätter: ``[(Dateiname, Text, Live-Adresse)]``,
    älteste Ausgabe zuerst.

    Archiv zuerst, dann die Live-Datei: Sie ersetzt eine gleichnamige
    Archiv-Fassung (dieselbe Adresse, womöglich frischer)."""
    aus: dict[str, tuple[str, str | None]] = {}
    if args.pdf_ordner:
        for pfad in sorted(Path(args.pdf_ordner).glob("*.pdf")):
            if any(archiv_muster_passt(b, pfad.name) for b in ss.BLAETTER):
                aus[pfad.name] = (pdf_text(pfad), None)
        sagen(f"  Lokale PDFs: {len(aus)} Blatt/Blätter")
    else:
        for blatt in ss.BLAETTER:
            gefunden = 0
            for pfad in archiv.neueste_je_datei(args.archiv, "jahrbuch", blatt.archiv):
                name = pfad.parent.name
                try:
                    aus[name] = (pdf_text(pfad), None)
                    gefunden += 1
                except Exception as exc:                    # noqa: BLE001
                    sagen(f"  Archiv-Fassung {name} nicht lesbar: {exc}")
            if not gefunden:
                sagen(f"  Archiv: kein Blatt {blatt.name} gesichert (auf einer frischen "
                      f"Maschine kein Fehler)")
            if args.nur_archiv:
                continue
            try:
                url = link_suchen(blatt)
                if not url:
                    url = blatt.vorgabe
                    sagen(f"  HINWEIS: Die Übersichtsseite führt keinen Link auf "
                          f"{blatt.name} mehr — es gilt die hinterlegte Adresse: {url}")
                antwort = requests.get(url, headers=_UA, timeout=120)
                antwort.raise_for_status()
                with tempfile.TemporaryDirectory() as tmp:
                    pfad = Path(tmp) / "blatt.pdf"
                    pfad.write_bytes(antwort.content)
                    aus[archiv.dateiname(url)] = (pdf_text(pfad), url)
            except Exception as exc:                        # noqa: BLE001
                sagen(f"  Live-Abruf für {blatt.name} gescheitert ({exc}) — es gilt "
                      f"allein, was im Archiv liegt.")
    return [(n, t, u) for n, (t, u) in
            sorted(aus.items(), key=lambda kv: (_jahr_im_namen(kv[0]), kv[0]))]


def archiv_muster_passt(blatt: ss.Blatt, name: str) -> bool:
    import fnmatch
    return fnmatch.fnmatch(name, blatt.archiv)


def herkunft_der_tabelle(name: str, url: str | None, nr: str, year: int | None,
                         proben: list[str], messung: list[str]) -> h.Herkunft:
    return h.Herkunft(
        kind="city",
        url=url or (ss.DATEI_BASIS + name),
        label=f"Statistisches Jahrbuch der Stadt Oldenburg, Tabelle {nr} ({name})",
        citation=(f"Kapitel 05 „Wissenschaft und Bildung“, Tabelle {nr} „{TITEL[nr]}“ "
                  f"(Quelle laut Tabelle: Amt für Schule und Bildung, Schulstatistik)"),
        as_of=f"Schuljahr {ss.schuljahr_text(year)}" if year else None,
        probe=probes_oder_fehler(proben),
        probe_result="; ".join(messung) + (
            "; bestanden: " + ", ".join(ss.PROBEN_KURZ.get(p, p) for p in proben)
            if proben else ""))


def probes_oder_fehler(proben: list[str]) -> list[str]:
    if not proben:
        raise ValueError("Eine Tabelle ohne bestandene Probe darf nicht gespeichert werden.")
    return proben


def standorte_holen(datei: str | None) -> list[dict]:
    """Die Features des ArcGIS-Dienstes — oder aus einer lokalen JSON-Datei.

    Angefragt werden nur Name, Anschrift und Info-Seite; Telefon und E-Mail der
    Schulen werden gar nicht erst abgerufen."""
    if datei:
        return json.loads(Path(datei).read_text())["features"]
    antwort = requests.get(ss.STANDORTE_DIENST, headers=_UA, timeout=120, params={
        "where": "1=1", "outFields": "Name,Strasse,Hausnummer,Plz,Ort,URL",
        "outSR": "4326", "f": "json", "resultRecordCount": 1000})
    antwort.raise_for_status()
    daten = antwort.json()
    if daten.get("error"):
        raise RuntimeError(f"ArcGIS-Fehler: {daten['error']}")
    if daten.get("exceededTransferLimit"):
        raise RuntimeError("Der Dienst meldet mehr Standorte als geliefert — nicht "
                           "vollständig, nichts wird gespeichert.")
    return daten["features"]


def main() -> int:
    ap = argparse.ArgumentParser(description="Schulstatistik des Jahrbuchs einlesen")
    ap.add_argument("--db", default=str(COUNCIL_DB))
    ap.add_argument("--archiv", default=None,
                    help="Archivordner (Vorgabe: ARCHIV_DIR oder data/archiv)")
    ap.add_argument("--pdf-ordner", help="lokaler Ordner mit den Blättern statt Archiv/Download")
    ap.add_argument("--nur-archiv", action="store_true",
                    help="nichts laden, nur gesicherte Ausgaben lesen")
    ap.add_argument("--ohne-standorte", action="store_true",
                    help="die Standorte nicht abrufen")
    ap.add_argument("--standorte-datei", help="Standorte aus einer lokalen JSON-Datei")
    ap.add_argument("--trockenlauf", action="store_true",
                    help="alles rechnen und zeigen, nichts speichern")
    ap.add_argument("--schrumpf-erlauben", action="store_true",
                    help="einen deutlich kleineren Bestand trotzdem speichern")
    args = ap.parse_args()

    def sagen(text: str) -> None:
        print(text)

    print("Schulstatistik — Blätter sammeln")
    texte = sammle(args, sagen)
    if not texte:
        print("ABBRUCH: kein einziges Blatt verfügbar — weder im Archiv noch live.",
              file=sys.stderr)
        return 1

    ausgaben: list[tuple[str, dict[str, ss.Tabelle]]] = []
    urls: dict[str, str | None] = {}
    for name, text, url in texte:
        tabellen = ss.lies_blatt(text)
        urls[name] = url
        ausgaben.append((name, tabellen))
        for nr, t in tabellen.items():
            stand = ("verworfen" if t.fehler
                     else f"{len(t.zeilen)} Zeilen, Schuljahr {ss.schuljahr_text(t.year)}"
                     if t.year else f"{len(t.zeilen)} Zeilen")
            print(f"  {name}  Tabelle {nr}: {stand}")
    bestand = ss.zusammenlegen(ausgaben)

    jahre = sorted({y for _, y in bestand.schulen})
    form_zeilen = {}
    for (slug, y) in bestand.schulen:
        form_zeilen.setdefault(ss.SCHULE[slug].form, set()).add(slug)
    print(f"\nzusammengelegt: {len(bestand.schulen)} Schulzeilen "
          f"({len({s for s, _ in bestand.schulen})} Schulen, Schuljahre "
          f"{', '.join(ss.schuljahr_text(y) for y in jahre) or '—'}), "
          f"{len(bestand.ganztag)} Ganztagszeilen, {len(bestand.formen)} Schulform-Zeilen")
    for form, slugs in form_zeilen.items():
        print(f"  {ss.FORMEN_PLURAL[form]}: {len(slugs)} Schulen")
    for z in bestand.nicht_pruefbar:
        print(f"  NICHT PRÜFBAR: {z}", file=sys.stderr)
    for z in bestand.gerissen:
        print(f"  GERISSEN: {z}", file=sys.stderr)

    standorte: list[dict] = []
    offen: list[str] = []
    standort_fehler: str | None = None
    if not args.ohne_standorte and not args.nur_archiv:
        try:
            features = standorte_holen(args.standorte_datei)
            standorte, offen = ss.ordne_standorte(features)
            print(f"\nStandorte: {len(standorte)} von {len(features)} Features zugeordnet")
            for n in offen:
                print(f"  NICHT ZUGEORDNET: {n}", file=sys.stderr)
        except Exception as exc:                            # noqa: BLE001
            standort_fehler = str(exc)
            print(f"\nStandorte nicht abrufbar ({exc}) — der Bestand bleibt, wie er ist.",
                  file=sys.stderr)

    if not bestand.schulen and not bestand.formen:
        print("ABBRUCH: keine Tabelle hat ihre Proben bestanden.", file=sys.stderr)
        return 1

    if args.trockenlauf:
        print("\nTrockenlauf — nichts gespeichert.")
        return 2 if (bestand.gerissen or bestand.nicht_pruefbar or offen) else 0

    store = CouncilStore(Path(args.db))
    try:
        p = finanzquellen.Protokoll()
        heil = finanzquellen.bestandsschutz(
            p, "Schulstatistik (Schule × Schuljahr)", len(store.school_stat_keys()),
            len(bestand.schulen), schuetzen=not args.schrumpf_erlauben)
        if bestand.formen:
            heil &= finanzquellen.bestandsschutz(
                p, "Schulformen", len(store.school_form_keys()),
                len(bestand.formen), schuetzen=not args.schrumpf_erlauben)
        for z in p.zeilen:
            print(z.strip())
        if not heil:
            print("ABBRUCH: Der vorhandene Bestand bleibt unangetastet. Wenn das "
                  "Schrumpfen Absicht ist: --schrumpf-erlauben.", file=sys.stderr)
            return 1

        # Je (Ausgabe, Tabelle) eine Herkunft: eigenes Dokument, eigene Adresse.
        def gruppiere(zeilen):
            je: dict[tuple[str, str], list[dict]] = {}
            for z in zeilen:
                je.setdefault((z["ausgabe"], z["tabelle"]), []).append(z)
            return je

        def herkunft(name: str, nr: str, year: int | None) -> h.Herkunft:
            m = bestand.proben[(name, nr)]
            return herkunft_der_tabelle(name, urls.get(name), nr, year,
                                        m["proben"], m["messung"])

        geschrieben = 0
        for (name, nr), zeilen in sorted(gruppiere(bestand.schulen.values()).items()):
            jahre_hier = sorted({z["year"] for z in zeilen})
            geschrieben += store.save_school_stats(
                zeilen, herkunft(name, nr, jahre_hier[-1]))
            print(f"  {nr} {name}: {len(zeilen)} Schulzeilen, Schuljahr "
                  f"{', '.join(ss.schuljahr_text(y) for y in jahre_hier)}")
        for (name, nr), zeilen in sorted(gruppiere(bestand.ganztag.values()).items()):
            geschrieben += store.save_school_ganztag(
                zeilen, herkunft(name, nr, zeilen[0]["year"]))
            print(f"  {nr} {name}: {len(zeilen)} Ganztagszeilen")
        for (name, nr), zeilen in sorted(gruppiere(bestand.formen.values()).items()):
            jahre_hier = sorted({z["year"] for z in zeilen})
            geschrieben += store.save_school_forms(
                zeilen, herkunft(name, nr, jahre_hier[-1]))
            print(f"  {nr} {name}: {len(zeilen)} Schulform-Zeilen")

        if standorte and not offen and standort_fehler is None:
            nachweis = (f"{len(standorte)} Standorte, jeder über die geprüfte Namensliste "
                        f"einer Schule der Schulstatistik zugeordnet; kein Name ohne "
                        f"Zuordnung")
            geschrieben += store.save_school_locations(standorte, h.Herkunft(
                kind="opendata", url=ss.STANDORTE_SEITE,
                label="Open Data Oldenburg: Schulstandorte",
                citation=("Datensatz „Schulstandorte“ (Stadt Oldenburg, Datenlizenz "
                          "Deutschland – Namensnennung – Version 2.0): je Standort Name, "
                          "Anschrift und Koordinate"),
                probe=["school_locations_match"], probe_result=nachweis))
            print(f"  Standorte: {len(standorte)} Zeilen")
        elif standorte and offen:
            print("  Standorte NICHT gespeichert: Es gibt Namen ohne Zuordnung "
                  "(council/schulstatistik.SCHULEN ergänzen).", file=sys.stderr)

        print(f"\ngespeichert: {geschrieben} Zeilen")
        store.herkunft_aufraeumen()
        luecken = {t: n for t, n in store.herkunft_luecken().items()
                   if t.startswith("council_school_")}
        if luecken:
            print(f"WARNUNG: Zeilen ohne Herkunft: {luecken}", file=sys.stderr)
    finally:
        store.close()
    return 2 if (bestand.gerissen or bestand.nicht_pruefbar or offen
                 or standort_fehler) else 0


if __name__ == "__main__":
    raise SystemExit(main())
