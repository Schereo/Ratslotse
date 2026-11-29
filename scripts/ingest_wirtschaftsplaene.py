#!/usr/bin/env python3
"""Die Wirtschaftspläne der Eigenbetriebe aus dem Vorlagenbestand einlesen.

Der Haushalt neben dem Haushalt: Was der Rat den Eigenbetrieben für das
kommende Jahr genehmigt, stand im Haushalts-Bereich bisher nirgends. Warum es
diese Schicht gibt, welche Rechenprobe sie trägt und warum sie **nur** den
Eigenbetrieb Gebäudewirtschaft und Hochbau liest, steht im Kopf von
``council/wirtschaftsplan.py``.

Warum kein Download und kein Cron
---------------------------------
Die Quelle liegt schon im Haus: ``council_templates`` führt den Volltext jeder
Ratsvorlage, und der Beschlussvorschlag steht darin. Dieser Lauf lädt nichts
nach, er liest den Bestand — deshalb ist er auch der richtige Weg, wenn ein
verbesserter Parser über die vorhandenen Jahrgänge laufen soll.

Ein Cron kommt später in Frage: ``check_finanzdaten`` ist auf
``council_attachments`` gebaut (``finanzquellen.Finanzquelle.erkennung`` sucht ein
Anlagen-Label). Diese Schicht wäre die erste, deren Einheit eine **Vorlage**
ist; das ist ein eigener Umbau und keine Nebensache dieses Skripts.

Aufruf::

    .venv/bin/python scripts/ingest_wirtschaftsplaene.py --trockenlauf
    .venv/bin/python scripts/ingest_wirtschaftsplaene.py
"""
from __future__ import annotations

import argparse
import dataclasses
import re
import sys
import time
from pathlib import Path

import requests

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))

from council import ris  # noqa: E402
from council.store import CouncilStore  # noqa: E402
from council.wirtschaftsplan import (  # noqa: E402
    WirtschaftsplanFehler,
    bestand_ist_reicher,
    betrieb_aus_titel,
    herkunft_fuer,
    ohne_eckwerte,
    parse_wirtschaftsplan,
)
from council.wirtschaftsplan_tabelle import (  # noqa: E402
    VOKABULAR,
    herkunft_fuer as herkunft_tabelle,
    parse_erfolgsplan,
)
from council import wirtschaftsplan_guv as guv  # noqa: E402
from council.wirtschaftsplan import Wirtschaftsplan, BETRIEBE, dokument_name  # noqa: E402
from council.wirtschaftsplan_kernzahl import (  # noqa: E402
    BELEGLAGE,
    herkunft_fuer as herkunft_kernzahl,
    parse_kernzahl,
)

#: Anlagen-Status, aus denen dieser Ingest lesen darf.
#:
#: ``'ocr'`` steht hier bewusst neben ``'ok'``: Diese Anlagen tragen keine
#: Textebene, sondern den Text, den ein Sehmodell aus dem Scan gelesen hat
#: (`scripts/backfill_anlagen_ocr.py`). Der eigene Status hält sie aus den
#: Chunk-Vektoren heraus — aus den PARSERN soll er sie nicht heraushalten,
#: sonst wäre dieselbe Marke zugleich Datenschutz-Sperre und Blockade, und die
#: drei AWB-Jahrgänge 2019–2021 blieben gelesen und trotzdem unsichtbar.
#: Geprüft wird ohnehin die Rechnung, und die ist bei OCR-Text dieselbe.
ANLAGE_LESBAR = ("ok", "ocr")

COUNCIL_DB = ROOT / "data" / "council.sqlite"

#: Woran eine Wirtschaftsplan-Vorlage erkannt wird. Bewusst weit: Lieber eine
#: Vorlage zu viel prüfen (sie liefert dann schlicht keine Eckwerte) als einen
#: Jahrgang zu verpassen, weil der Titel anders gebaut ist. Die Schreibweisen
#: wechseln stark — „Wirtschaftsplan des Eigenbetriebes …", „Wirtschaftsplan
#: und Finanzplan 2026 für den …", „BBGO: Wirtschaftsplan 2026".
TITEL_MUSTER = "%Wirtschaftsplan%"

#: Betriebe, deren Anlage eine GuV-Übersicht führt (council/wirtschaftsplan_guv.py).
GUV_BETRIEBE = {"bbgo", "bbo", "hafen"}


def jahr_aus_titel(title: str) -> int | None:
    """Das Haushaltsjahr aus dem Vorlagentitel.

    Bei den Anlagen-Betrieben gibt es keinen Beschlusstext, der „für das
    Haushaltsjahr 2026" schreibt — der Titel ist die einzige Angabe. Steht dort
    mehr als eine Jahreszahl, wird geraten, und das ist hier nicht erlaubt:
    Dann kommt ``None``, und der Jahrgang bleibt liegen.
    """
    years = {int(j) for j in re.findall(r"\b(20\d{2})\b", title)}
    return years.pop() if len(years) == 1 else None


def _ende(risse: list[str]) -> int:
    """Der Rückgabewert — und bei einem Riss der Grund als LETZTE Zeilen.

    ``check_finanzdaten`` ruft dieses Skript und behält von der Ausgabe nur den
    Schluss (für Marke, Log und Mail). Bis 11/2026 stand dort die Erfolgszeile
    „8 Eckwerte, 10 Erfolgspläne … gespeichert" über einem Rückgabewert 1: Der
    Lauf galt als gescheitert, und nirgends stand, woran."""
    if risse:
        print(f"\nMit Fehler beendet — {len(risse)} Probe(n) gerissen, der Rest "
              "ist gespeichert:")
        for satz in risse:
            print(f"  ! {satz}")
    return 1 if risse else 0


def main() -> int:
    ap = argparse.ArgumentParser(
        description="Wirtschaftspläne der Eigenbetriebe aus council_templates lesen")
    ap.add_argument("--db", default=str(COUNCIL_DB))
    ap.add_argument("--trockenlauf", action="store_true",
                    help="alles rechnen und zeigen, nichts speichern")
    ap.add_argument("--ohne-download", action="store_true",
                    help="die GuV-Übersichten der Bäder und des Hafens nicht laden")
    args = ap.parse_args()

    store = CouncilStore(Path(args.db))
    try:
        rows = [dict(r) for r in store._conn.execute(  # noqa: SLF001
            "SELECT template_number, kvonr, title, raw_text FROM council_templates "
            "WHERE title LIKE ? AND status = 'ok' AND raw_text IS NOT NULL "
            "ORDER BY template_number", (TITEL_MUSTER,))]
        print(f"{len(rows)} Vorlage(n) mit „Wirtschaftsplan“ im Titel.\n")

        gefunden, luecken, risse = [], [], []
        for r in rows:
            try:
                plan = parse_wirtschaftsplan(
                    r["template_number"], r["title"], r["raw_text"])
            except WirtschaftsplanFehler as fehler:
                # Ein Riss ist kein Grund, den Lauf abzubrechen: Die übrigen
                # Jahrgänge sind davon unberührt. Aber er wird gezählt und
                # genannt — genau dafür gibt es die Probe.
                risse.append(str(fehler))
                continue
            if plan is None:
                luecken.append(ohne_eckwerte(r["template_number"], r["title"]))
                continue
            gefunden.append((plan, r["kvonr"]))

        print(f"Mit Eckwerten: {len(gefunden)} · ohne: {len(luecken)} · "
              f"Probe gerissen: {len(risse)}\n")

        for plan, _ in sorted(gefunden, key=lambda x: (x[0].enterprise, x[0].year)):
            print(f"  {plan.year}  {plan.enterprise:8s} "
                  f"Erträge {plan.revenues / 1e6:7.1f} Mio. €  "
                  f"Ergebnis {plan.result / 1e6:8.3f} Mio. €  "
                  f"Vermögensplan {(plan.capital_plan or 0) / 1e6:7.1f} Mio. €  "
                  f"({plan.template_number}, Entwurf {plan.draft_date})")

        if risse:
            print("\nProbe gerissen — NICHT gespeichert:")
            for satz in risse:
                print(f"  ! {satz}")

        # Die Lücke gehört gezählt, nicht überblättert: Dass nur EINER von
        # sechs Betrieben seine Eckwerte in den Beschlusstext schreibt, ist
        # der eigentliche Befund dieser Schicht.
        ohne_nach_betrieb: dict[str, int] = {}
        for lücke in luecken:
            name = lücke["enterprise_name"] or "unbekannter Betrieb"
            ohne_nach_betrieb[name] = ohne_nach_betrieb.get(name, 0) + 1
        if ohne_nach_betrieb:
            print("\nOhne Eckwerte im Beschlusstext (Zahlen stehen in der Anlage):")
            for name, n in sorted(ohne_nach_betrieb.items(), key=lambda x: -x[1]):
                print(f"  {n:3d}  {name}")

        # --- Zweiter Weg: der Erfolgsplan aus der ANLAGE ------------------
        #
        # Für die Betriebe, die im Beschlusstext keine Zahl nennen. Er greift
        # nur, wo ein Vokabular hinterlegt ist (bisher der AWB) UND die Anlage
        # Volltext trägt — ein Scan liefert nichts, und das ist kein Fehler,
        # sondern eine Lücke mit Marke (`status='empty'`, s. haushalt.md).
        aus_anlage, anlagen_risse, ohne_text = [], [], []
        for r in rows:
            erkannt = betrieb_aus_titel(r["title"])
            if not erkannt or erkannt[0] not in VOKABULAR:
                continue
            enterprise = erkannt[0]
            year = jahr_aus_titel(r["title"])
            if year is None:
                continue
            anlagen = [dict(a) for a in store._conn.execute(  # noqa: SLF001
                "SELECT document_id, label, url, status, raw_text, ocr_model "
                "FROM council_attachments WHERE kvonr = ? ORDER BY document_id",
                (r["kvonr"],))]
            # `'ocr'` ZÄHLT MIT. Diese Anlagen tragen keine Textebene, sondern
            # den Text, den ein Sehmodell aus dem Scan gelesen hat
            # (`scripts/backfill_anlagen_ocr.py`). Der Status hält sie aus den
            # Chunk-Vektoren heraus — aus den Parsern soll er sie NICHT
            # heraushalten, sonst wäre die Datenschutz-Sperre zugleich eine
            # Blockade, und die drei AWB-Jahrgänge 2019–2021 blieben gelesen
            # und trotzdem unsichtbar. Geprüft wird ohnehin die Rechnung, und
            # die ist bei OCR-Text dieselbe wie bei einer Textebene.
            readable = [a for a in anlagen
                      if a["status"] in ANLAGE_LESBAR and (a["raw_text"] or "")]
            if not readable:
                ohne_text.append((r["template_number"], year,
                                  [a["status"] for a in anlagen] or ["keine Anlage"]))
                continue
            for a in readable:
                try:
                    plan, probes = parse_erfolgsplan(
                        r["template_number"], enterprise, year, a["raw_text"])
                except WirtschaftsplanFehler as fehler:
                    anlagen_risse.append(f"{r['template_number']} (Anlage "
                                         f"{a['document_id']}): {fehler}")
                    continue
                aus_anlage.append((plan, probes, a))
                break

        if aus_anlage:
            print("\nAus dem Erfolgsplan der Anlage:")
            for plan, probes, a in sorted(aus_anlage, key=lambda x: (x[0].enterprise, x[0].year)):
                print(f"  {plan.year}  {plan.enterprise:8s} "
                      f"Erträge {plan.revenues / 1e6:7.3f} Mio. €  "
                      f"Ergebnis {plan.result / 1e6:+7.3f} Mio. €  "
                      f"({len(probes)} Spalten geprüft, Anlage {a['document_id']})")
        if ohne_text:
            print("\nAnlage ohne Volltext — nichts zu lesen:")
            for vnr, year, stati in ohne_text:
                print(f"  {year}  {vnr}: {', '.join(sorted(set(stati)))}"
                      + ("  (Scan — für eine spätere OCR vorgemerkt)"
                         if "empty" in stati else ""))
        if anlagen_risse:
            print("\nAnlage gelesen, aber Probe gerissen — NICHT gespeichert:")
            for satz in anlagen_risse:
                print(f"  ! {satz}")
        risse.extend(anlagen_risse)

        # --- Dritter Weg: die Kernzahl aus dem Beschlusstext --------------
        #
        # Für die Betriebe, deren Tabelle sich nicht selbst vorrechnet. Greift
        # nur, wo die beiden anderen Wege nichts geliefert haben — sonst stünde
        # eine Zeile mit bloßem Ergebnis gegen eine mit vollem Tripel.
        schon = {(plan.enterprise, plan.year) for plan, _ in gefunden} | {
            (plan.enterprise, plan.year) for plan, _, _ in aus_anlage}
        kernzahlen, kern_risse = [], []
        for r in rows:
            erkannt = betrieb_aus_titel(r["title"])
            year = jahr_aus_titel(r["title"])
            if not erkannt or year is None or (erkannt[0], year) in schon:
                continue
            texte = [a[0] for a in store._conn.execute(  # noqa: SLF001
                "SELECT raw_text FROM council_attachments WHERE kvonr = ? "
                "AND status = 'ok'", (r["kvonr"],))]
            try:
                res = parse_kernzahl(r["template_number"], r["title"], r["raw_text"],
                                     year, texte)
            except WirtschaftsplanFehler as fehler:
                kern_risse.append(str(fehler))
                continue
            if res is None:
                continue
            kernzahlen.append((*res, r))
        # Wie bei den beiden Wegen davor: Ein Riss wird GENANNT, nicht nur
        # gezählt. Hier fehlte die Ausgabe — das Skript endete mit Fehler,
        # ohne dass irgendwo stand, welche Vorlage ihn ausgelöst hatte.
        if kern_risse:
            print("\nKernzahl im Beschlusstext, aber Probe gerissen — NICHT gespeichert:")
            for satz in kern_risse:
                print(f"  ! {satz}")
        risse.extend(kern_risse)

        if kernzahlen:
            print("\nKernzahl aus dem Beschlusstext:")
            for plan, wort, lage, _ in sorted(kernzahlen,
                                              key=lambda x: (x[0].enterprise, x[0].year)):
                print(f"  {plan.year}  {plan.enterprise:16s} "
                      f"Ergebnis {plan.result / 1e6:+8.3f} Mio. €   "
                      f"[{lage}] {BELEGLAGE[lage]}")

        # --- Vierter Weg: die GuV-Übersicht der Bäder und des Hafens ------
        #
        # Die Kernzahl oben ist nur das Ergebnis. Die Anlage derselben Vorlage
        # führt die ganze Ergebnisplanung (council/wirtschaftsplan_guv.py); sie
        # ERGÄNZT die Zeile um Erträge und Aufwendungen, wenn ihr Ergebnis die
        # Kernzahl trifft. Gelesen wird nur die jüngste Vorlage je Betrieb und
        # Jahr — dieselbe, deren Zahl in der Tabelle steht (eine „Anpassung"
        # schlägt den ursprünglichen Plan).
        guv_ergaenzt: list[tuple] = []
        guv_hinweise: list[str] = []
        if not args.ohne_download:
            juengste: dict[tuple[str, int], dict] = {}
            for r in rows:
                erkannt = betrieb_aus_titel(r["title"])
                year = jahr_aus_titel(r["title"])
                if not erkannt or year is None or erkannt[0] not in GUV_BETRIEBE:
                    continue
                alt = juengste.get((erkannt[0], year))
                if alt is None or r["kvonr"] > alt["kvonr"]:
                    juengste[(erkannt[0], year)] = r
            kern_je = {(p.enterprise, p.year): i for i, (p, _w, _l, _r) in enumerate(kernzahlen)}
            abrufe = 0
            # Abgerufen wird über council/ris.py: Eine gespeicherte Adresse vom
            # früheren Host wird umgezogen, und eine Antwort, die keine
            # Ratsinfo-Seite ist, wirft RisError statt still ein HTML-Dokument
            # als „PDF“ zu reichen. Bis 11/2026 lief das über urllib — nach dem
            # Umzug des Ratsinfos scheiterte jeder Abruf, und die Kernzahl
            # überschrieb die volle Zeile (s. bestand_ist_reicher).
            sitzung = requests.Session()
            sitzung.headers["User-Agent"] = "Mozilla/5.0 (Ratslotse)"
            for (enterprise, year), r in sorted(juengste.items()):
                if (enterprise, year) in schon:
                    continue
                anlagen = [dict(a) for a in store._conn.execute(  # noqa: SLF001
                    "SELECT document_id, label, url, n_pages FROM council_attachments "
                    "WHERE kvonr = ? ORDER BY document_id", (r["kvonr"],))]
                anlagen = [a for a in anlagen if a["url"] and (a["n_pages"] or 0) <= 20
                           and re.search(r"Wirtschafts", a["label"] or "")
                           and not re.search(r"Bericht|Kostenentwicklung", a["label"] or "")]
                i0 = kern_je.get((enterprise, year))
                soll = (kernzahlen[i0][0].result
                        if i0 is not None and kernzahlen[i0][3] is r else None)
                for a in anlagen:
                    if abrufe:
                        time.sleep(1.5)
                    abrufe += 1
                    try:
                        antwort = ris.fetch(sitzung, a["url"], timeout=60)
                        lesung = guv.lies_guv_pdf(antwort.content, year, soll)
                    except (requests.RequestException, guv.GuvFehler) as fehler:
                        guv_hinweise.append(f"{year} {enterprise} ({a['document_id']}): {fehler}")
                        continue
                    i = kern_je.get((enterprise, year))
                    kern = kernzahlen[i][0] if i is not None and kernzahlen[i][3] is r else None
                    if kern is not None and abs(kern.result - (lesung.result or 0)) > guv.TOLERANZ_EUR:
                        guv_hinweise.append(
                            f"{year} {enterprise}: Tabelle {lesung.result:,.0f} €, Beschlusstext "
                            f"{kern.result:,.0f} € — nicht ergänzt, es bleibt die Kernzahl")
                        break
                    if kern is not None and i is not None:
                        plan = dataclasses.replace(kern, revenues=lesung.revenues,
                                                   expenses=lesung.expenses, taxes=0.0)
                        kernzahlen.pop(i)
                        kern_je = {(p.enterprise, p.year): k
                                   for k, (p, _w, _l, _r) in enumerate(kernzahlen)}
                    else:
                        plan = Wirtschaftsplan(
                            enterprise=enterprise, enterprise_name=BETRIEBE[enterprise][1],
                            year=year, template_number=r["template_number"],
                            revenues=lesung.revenues or 0.0, expenses=lesung.expenses or 0.0,
                            taxes=0.0, result=lesung.result or 0.0,
                            capital_plan=None, commitments=None, draft_date=None)
                    guv_ergaenzt.append((plan, lesung, a, kern is not None))
                    break
        if guv_ergaenzt:
            print("\nErgänzt aus der GuV-Übersicht der Anlage:")
            for plan, lesung, a, mit_kern in guv_ergaenzt:
                print(f"  {plan.year}  {plan.enterprise:8s} Erträge {plan.revenues / 1e6:7.3f} Mio. €  "
                      f"Aufwendungen {plan.expenses / 1e6:7.3f} Mio. €  Ergebnis "
                      f"{plan.result / 1e6:+7.3f} Mio. €  ({lesung.proben}/{len(lesung.jahre)} Spalten"
                      f"{', = Kernzahl' if mit_kern else ''}; Anlage {a['document_id']})")
        for satz in guv_hinweise:
            print(f"  · {satz}")

        if args.trockenlauf:
            print("\n— Trockenlauf, nichts gespeichert.")
            return _ende(risse)

        for plan, kvonr in gefunden:
            url = ris.template_url(kvonr) if kvonr else None
            store.save_wirtschaftsplan(plan, herkunft_fuer(plan, url=url))
        for plan, probes, a in aus_anlage:
            store.save_wirtschaftsplan(plan, herkunft_tabelle(
                plan, probes, url=a["url"], document_id=a["document_id"],
                ocr_model=a.get("ocr_model")))
        geschuetzt = []
        for plan, wort, lage, r in kernzahlen:
            alt = store._conn.execute(  # noqa: SLF001
                "SELECT template_number, revenues, expenses, result "
                "FROM council_business_plans WHERE enterprise = ? AND year = ?",
                (plan.enterprise, plan.year)).fetchone()
            if bestand_ist_reicher(dict(alt) if alt else None, plan):
                geschuetzt.append(plan)
                continue
            store.save_wirtschaftsplan(plan, herkunft_kernzahl(
                plan, wort, lage, url=None, kvonr=r["kvonr"]))
        for plan in geschuetzt:
            print(f"  = {plan.year} {plan.enterprise}: gespeicherte Zeile mit Erträgen und "
                  f"Aufwendungen aus derselben Vorlage bleibt — die Kernzahl allein "
                  f"ersetzt sie nicht")
        for plan, lesung, a, mit_kern in guv_ergaenzt:
            store.save_wirtschaftsplan(plan, guv.herkunft_fuer(
                lesung, label=dokument_name(plan), jahr=plan.year, url=a["url"],
                document_id=a["document_id"], kernzahl_geprueft=mit_kern))
        print(f"\n{len(gefunden)} Eckwerte, {len(aus_anlage)} Erfolgspläne, "
              f"{len(kernzahlen) - len(geschuetzt)} Kernzahlen, "
              f"{len(guv_ergaenzt)} GuV-Übersichten gespeichert, "
              f"{len(geschuetzt)} volle Zeile(n) geschützt.")

        luecken_ohne_beleg = store.herkunft_luecken().get("council_business_plans")
        if luecken_ohne_beleg:
            print(f"  ! {luecken_ohne_beleg} Zeile(n) ohne Herkunft — "
                  "das sollte nicht vorkommen (siehe council/herkunft.py)")
            return 1
        return _ende(risse)
    finally:
        store.close()


if __name__ == "__main__":
    raise SystemExit(main())
