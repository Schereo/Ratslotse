#!/usr/bin/env python3
"""Neue Haushalts-Jahrgänge von allein nachziehen (wöchentlich).

Der Haushalts-Bereich lebt von sechsunddreißig Datenschichten (``finanzquellen.
REIHENFOLGE``), die bis 08/2026 alle von Hand eingelesen wurden. Dieser Job
holt die **zehn**, die als Anlage im Ratsinformationssystem liegen UND einen
eigenen Leser mitbringen (``einlesen``). Von den sechsundzwanzig übrigen kommen elf von
außerhalb und haben eigene Wege — ausdrücklich so, denn „lädt nichts herunter"
ist die Regel, an der dieser Job hängt. Die restlichen fünfzehn liegen zwar im
Ratsinformationssystem, werden aber von eigenen Skripten eingelesen
(``ingest_wirtschaftsplaene.py``, ``ingest_haushaltssatzung.py``,
``ingest_gebuehren.py``, ``ingest_haushaltsvollzug.py``, ``ingest_holding_quarterly.py``,
``ingest_liquiditaet.py``, ``ingest_kredite.py``, ``ingest_eigenbetriebe_abschluss.py``,
``ingest_finanzhaushalt.py``, ``ingest_gesellschaft_abschluss.py``, ``ingest_uebersichten.py``, ``ingest_vorbericht.py``, ``ingest_budgetberichte.py``,
``ingest_nachbewilligungen.py``, ``ingest_spenden.py``). Bis 09/2026 hat
dieser Job sie nur beobachtet; seit Tims Punkt 5 („Frische automatisieren")
**ruft er ihre Skripte auf, sobald ein neues Dokument im Bestand liegt** —
gemessen an der Dokumentmarke (``Finanzquelle.dokumentmarke``), die sich der
Job je Datenart merkt (``council_ingest_marks``). Die Regel bleibt: Der Job
selbst lädt nichts herunter. Was ein Skript für sich holt (der Haushaltsvollzug
braucht Wortkoordinaten und lädt seine PDFs deshalb selbst), ist Sache des
Skripts und steht in seinem Kopf.
Ohne diesen Job veraltet er still, sobald niemand mehr
daran denkt: Die Stadt legt jeden September einen Jahresabschluss und jeden
Oktober einen Haushaltsplan vor, und beides landet ohne Zutun als PDF-Anlage
in ``council_attachments`` — gelesen hat es bloß niemand.

**Der Job ist bestandsgesteuert, nicht kalendergesteuert.** Er fragt nicht
„ist es September?", sondern „welche **Einheit** fehlt mir, und liegt
inzwischen ein Dokument dafür vor?". Damit ist der Takt egal: Ein verspäteter
Jahresabschluss, ein Nachtragshaushalt oder ein nachgereichter Prüfbericht
werden eingesammelt, sobald sie da sind, und der Job darf beliebig oft laufen.

**Einheit, nicht Jahrgang** — das ist der Punkt, an dem die erste Fassung
falsch lag. Ein Produkt-Jahrgang verteilt sich auf zwölf bis dreizehn
Teilhaushalts-Anlagen, ein Jahresabschluss auf zwei Ebenen. Und die kommen
**nicht gleichzeitig**: ``check_protocols`` legt eine Anlage ohne Volltext an
(``n_pages=0``), den holt ``backfill_anlagen_texte.py`` erst später und in
Tranchen. Zwischen zwei Läufen liegt also regelmäßig ein Jahrgang, von dem die
Hälfte lesbar ist. Wer je Jahrgang buchführt, sperrt ihn nach dem ersten
Dokument und verliert den Rest für immer — ohne dass irgendetwas auffällt, denn
das Jahr steht ja in der Tabelle.

Drei Regeln, die ihn unbeaufsichtigt tragen:

1. **Er lädt nichts herunter.** Die Anlagen kommen über ``check_protocols.py``
   ins System; hier wird nur ausgelesen, was schon da ist. Zwei Wege zu
   denselben Daten wären ein Weg zu viel.
2. **Er senkt keine Prüfschwelle.** Summenprobe, Strukturprobe, Vorjahres-Kette
   und die Rechenprobe der Erläuterungen gelten unverändert (sie stehen in
   ``council/finanzquellen.py``, gemeinsam mit den Ingest-Skripten). Was sie
   reißt, kommt nicht in die Datenbank, wird gezählt und gemeldet.
3. **Er ergänzt nur, was fehlt — Einheit für Einheit.** Eine vorhandene
   Einheit wird nicht angefasst, und ein leeres oder deutlich geschrumpftes
   Parse-Ergebnis ersetzt nie einen gefüllten Bestand
   (``finanzquellen.bestandsschutz``). Einen verbesserten Parser über den
   **vorhandenen** Bestand zu ziehen bleibt Sache der Ingest-Skripte von Hand
   (dort ``--auch-schrumpfen``).

Was ein Jahrgang bekommt, bekommt er in **einer** Transaktion
(``store.transaktion()``). Ein Abbruch mittendrin ließe ihn sonst halb
zurück — und halb sähe für den nächsten Lauf aus wie fertig.

Gemeldet wird an ``ALERT_EMAIL``, wenn eines von beidem zutrifft:

- ein erwarteter Jahrgang bleibt länger als vier Wochen über seinen üblichen
  Monat hinaus aus, oder
- eine Einheit fehlt weiter, **obwohl** ein Dokument dafür vorliegt. Dieser
  zweite Fall macht keinen Jahrgang überfällig (der steht ja da) und wäre ohne
  die Meldung unsichtbar.

Beides ist kein Fehler, sondern die Frage: Ist die Stadt spät dran, oder greift
ein Erkennungsmuster nicht mehr? Das zweite ist der eigentliche Zweck. Gemeldet
wird nur, wenn gegenüber dem letzten Lauf etwas **dazugekommen** ist; jede
Woche dieselbe Mail wäre eine, die niemand mehr liest. Die Mail nennt alles,
was offen ist, und kennzeichnet, was neu ist. Auch ein Ingest-Skript, das mit
Fehler endet, steht darin — samt den letzten Zeilen seiner Ausgabe.

Was der Job **nicht** abdeckt: ``council_budget`` (die Planwerte), die
Open-Data-Schichten (Steuern, Steuerkraft, Einwohner) und den Städtevergleich
(``council_city_comparison``). Sie kommen nicht aus dem
Ratsinformationssystem, sondern per Download von oldenburg.de bzw. vom
Landesamt für Statistik — und Herunterladen ist Regel 1. Ihr Ausbleiben meldet
der Job trotzdem; welches Skript dann dran ist, steht bei der Schicht
(``Finanzquelle.nachschub``). Beim Städtevergleich ist dieser Hinweis der
eigentliche Wert: Die beiden LSN-Tabellen erscheinen nur **einmal im Jahr**
und werden von Hand geholt — eine Handreichung, an die sich nach zwölf Monaten
niemand mehr von selbst erinnert.

Crontab (Prod), sonntags um sechs — so steht es dort, s. ``kern/jobs.py``::

    0 6 * * 0  … scripts/check_finanzdaten.py

Von Hand::

    python scripts/check_finanzdaten.py [--db data/council.sqlite] [--trocken]
"""
from __future__ import annotations

import argparse
import html
import os
import sys
from datetime import date
from pathlib import Path

from dotenv import load_dotenv

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))
load_dotenv(ROOT / ".env")

from council import finanzquellen  # noqa: E402
from council.store import CouncilStore  # noqa: E402

COUNCIL_DB = ROOT / "data" / "council.sqlite"

JOB = "check_finanzdaten"


def _zuletzt_gemeldet() -> list[str]:
    """Was der letzte Lauf als ausbleibend führte — leer, wenn es keinen gab.

    Der Hinweis ist eine Nachricht, keine Wiedervorlage: Solange nichts
    **dazukommt**, schweigt der Job. Der Vergleichsstand kommt aus ``job_runs``
    — dafür braucht es keine eigene Tabelle, run_guarded schreibt ihn ohnehin.

    Bis 11/2026 hieß die Frage „ist die Liste dieselbe?". Damit löste auch
    eine Liste, die **kürzer** wurde, eine Mail aus — und die trug unter „es
    fehlt etwas" nur noch, was seit Wochen bekannt war. Am 29.11.2026 standen
    so vier Scan-Dokumente vom 17.10. neben dem einen neuen, ohne dass die
    Mail sagte, welches das neue ist."""
    try:
        from kern.store import Store

        db = Path(os.environ.get("RATSLOTSE_DB") or ROOT / "data" / "ratslotse.sqlite")
        if not db.exists():
            return []
        store = Store(db)
        try:
            laeufe = store.job_runs(job=JOB, limit=1)
        finally:
            store.close()
    except Exception:  # noqa: BLE001 — ohne Historie lieber einmal zu viel melden
        return []
    if not laeufe:
        return []
    return list((laeufe[0].get("stats") or {}).get("ausbleibend") or [])


# Die Schlüssel der Liste ``ausbleibend`` — an EINER Stelle gebaut, weil die
# Mail an ihnen abliest, welche Zeile neu ist. Zwei Schreibweisen liefen
# auseinander, und dann wäre jede Zeile „neu" oder keine.
def _k_jahrgang(key: str, jahr: int) -> str:
    return f"{key}:{jahr}"


def _k_einheit(key: str, einheit: tuple) -> str:
    return f"{key}:offen:{einheit}"


def _k_herkunft(tabelle: str, n: int) -> str:
    return f"herkunft:{tabelle}:{n}"


def _k_ocr(document_id: int, seiten: list[int]) -> str:
    return f"ocr:{document_id}:{seiten}"


def _k_lauf(key: str) -> str:
    return f"lauf:{key}"


def _kurz(einheiten: set[tuple]) -> str:
    """Einheiten für das Protokoll: „2024 gesamt, 2025 THH03"."""
    def eine(e: tuple) -> str:
        if len(e) == 1:
            return str(e[0])
        rest = e[1]
        return f"{e[0]} THH{rest:02d}" if isinstance(rest, int) else f"{e[0]} {rest}"
    gereiht = sorted(einheiten, key=lambda e: (e[0], str(e[1:])))
    return ", ".join(eine(e) for e in gereiht[:8]) + (" …" if len(gereiht) > 8 else "")


def _hinweis_text(zeilen: list[dict], gesehen: dict[str, set[int]],
                  rest: dict[str, set[tuple]], heute: date,
                  ohne_herkunft: dict[str, int] | None = None,
                  ocr_strittig: dict[str, dict[int, list[int]]] | None = None,
                  fehlgeschlagen: dict[str, str] | None = None,
                  neu: set[str] | None = None) -> str:
    """Die Mail: was fehlt, seit wann es fällig wäre — und welcher der beiden
    Gründe es ist.

    Der Unterschied trägt die Nachricht. „Kein Dokument da" heißt: Die Stadt
    ist spät dran, abwarten. „Dokument liegt vor, wird aber nicht gelesen"
    heißt: Ein Muster oder ein Parser greift nicht mehr — und genau dafür
    gibt es diesen Job.

    ``rest`` ist der zweite Block: Einheiten, für die ein Dokument vorliegt,
    die nach dem Lauf aber weiter fehlen. Sie machen keinen Jahrgang
    überfällig — der steht ja da — und wären ohne diesen Block unsichtbar.

    ``ohne_herkunft`` ist der dritte: Zeilen, die in der Datenbank stehen,
    aber nicht sagen, woher sie kommen. Sie sind die schlimmste der drei
    Lagen, weil sie **nichts** vermissen lässt — der Jahrgang steht da, die
    Zahl steht da, nur der Beleg fehlt, und auf einer Seite, deren ganzer
    Anspruch „jede Zahl sagt, woher sie stammt" ist, fällt das erst auf, wenn
    jemand auf den Chip tippt.

    ``fehlgeschlagen`` sind Ingest-Skripte, die mit Fehler endeten, samt den
    letzten Zeilen ihrer Ausgabe. Der Block fehlte bis 11/2026: Der Fehlschlag
    stand im Vergleichsschlüssel und löste die Mail deshalb mit aus — in der
    Mail selbst kam er nicht vor.

    ``neu`` sind die Schlüssel, die der letzte Lauf noch nicht führte. Ihre
    Zeilen werden gekennzeichnet; ``None`` heißt „alles ist neu" und lässt die
    Kennzeichnung weg."""
    def marke(*schluessel: str) -> str:
        return " — <b>neu</b>" if neu and neu.intersection(schluessel) else ""

    teile = []
    faellige = [(z, j) for z in zeilen for j in z["ueberfaellig"]]
    if faellige:
        teile.append("Im Haushalts-Bereich fehlen Jahrgänge, die inzwischen "
                     "vorliegen müssten:")
    for z, budget_year in faellige:
        q = finanzquellen.QUELLEN[z["key"]]
        faellig = q.faellig_ab(budget_year)
        monat = finanzquellen.MONATE[q.erwarteter_monat]
        if budget_year in gesehen.get(z["key"], set()):
            reason = ("<b>Dokument liegt vor, wird aber nicht übernommen</b> — "
                     "Erkennung oder Parser prüfen")
        elif q.herkunft == "ris":
            reason = "kein passendes Dokument in council_attachments"
        else:
            # Was zu tun ist, weiß die Schicht selbst — hier stand bis 08/2026
            # ein fester Satz über oldenburg.de, und der schickte den Leser
            # bei der Landesstatistik zur falschen Stelle.
            reason = q.nachschub or "wird von Hand eingelesen"
        teile.append(
            f"• <b>{html.escape(q.label)} {budget_year}</b> — üblich im {monat} "
            f"{faellig.year}, seit {(heute - faellig).days} Tagen offen: {reason}"
            f"{marke(_k_jahrgang(z['key'], budget_year))}")

    if rest:
        if teile:
            teile.append("")
        teile.append("Außerdem stehen Jahrgänge nur teilweise in der Datenbank, "
                     "obwohl ein Dokument dafür vorliegt:")
        for key, offen in rest.items():
            q = finanzquellen.QUELLEN[key]
            teile.append(f"• <b>{html.escape(q.label)}</b> — {len(offen)} Einheit(en) "
                         f"offen: {html.escape(_kurz(offen))}"
                         f"{marke(*(_k_einheit(key, e) for e in offen))}")

    if ohne_herkunft:
        if teile:
            teile.append("")
        teile.append("Außerdem stehen Zeilen in der Datenbank, die nicht sagen, "
                     "woher sie kommen:")
        for tabelle, n in sorted(ohne_herkunft.items()):
            teile.append(f"• <b>{html.escape(tabelle)}</b> — {n} Zeile(n) ohne Herkunft"
                         f"{marke(_k_herkunft(tabelle, n))}")
        # Dieser Satz gehört HIERHER. Von 10/2026 (#1717) bis 11/2026 hing er
        # unter dem Block der Texterkennung und behauptete dort, Zahlen stünden
        # „ohne Beleg" da, während null Zeilen ohne Herkunft waren.
        teile.append("Diese Zahlen stehen auf den Seiten ohne Beleg. Meist fehlt der "
                     "Zieltabelle die <code>herkunft_id</code> im Schreibweg "
                     "(siehe council/herkunft.py).")

    if ocr_strittig:
        if teile:
            teile.append("")
        teile.append("Außerdem liest eine Datenschicht gescannte Seiten, auf denen "
                     "die beiden Texterkennungen Zeilen verschieden zuordnen — "
                     "die Zahlen dort am PDF prüfen:")
        for key, docs in ocr_strittig.items():
            q = finanzquellen.QUELLEN[key]
            for did, seiten in sorted(docs.items()):
                teile.append(f"• <b>{html.escape(q.label)}</b> — Dokument {did}, "
                             f"Seite {', '.join(map(str, seiten))}"
                             f"{marke(_k_ocr(did, seiten))}")

    if fehlgeschlagen:
        if teile:
            teile.append("")
        teile.append("Außerdem endete ein Ingest-Skript mit Fehler — der nächste "
                     "Lauf ruft es noch einmal. Die letzten Zeilen seiner Ausgabe:")
        for key, schwanz in fehlgeschlagen.items():
            q = finanzquellen.QUELLEN[key]
            teile.append(f"• <b>{html.escape(q.label)}</b> — "
                         f"{html.escape(q.lauf[0] if q.lauf else key)}"
                         f"{marke(_k_lauf(key))}")
            if schwanz:
                teile.append(f"<code>{html.escape(schwanz)}</code>")

    if neu:
        teile.append("")
        teile.append("Was nicht als neu gekennzeichnet ist, stand schon in einer "
                     "früheren Meldung.")

    teile.append("")
    teile.append("Der Job hat nichts gelöscht und nichts verändert. Die Muster stehen "
                 "in council/finanzquellen.py.")
    return "\n".join(teile)


#: Wie lange ein Ingest-Skript laufen darf, bevor der Cron es abbricht. Der
#: Haushaltsvollzug lädt 31 PDFs und braucht Minuten; eine halbe Stunde ist
#: die Grenze, hinter der etwas hängt statt zu arbeiten.
SKRIPT_TIMEOUT_S = 1800


def _skriptlauf(q, store: CouncilStore, p: finanzquellen.Protokoll,
                trocken: bool, fehlgeschlagen: dict[str, str]) -> int:
    """Das Ingest-Skript einer Datenart aufrufen — wenn ein neues Dokument da ist.

    Verglichen wird die Dokumentmarke (jüngstes lesbares Dokument im Bestand
    oder eine Zählung) mit der Marke des letzten Laufs. Gleich heißt: nichts
    Neues, kein Lauf. Ungleich heißt: Ein Dokument liegt vor, das das Skript
    noch nie gesehen hat — der Aufruf folgt, und die Marke wird nur bei Erfolg als „erledigt"
    gewertet, damit ein gescheiterter Lauf beim nächsten Mal wiederholt wird
    (und gemeldet, s. ``ausbleibend``). Gibt 1 zurück, wenn ein Skript lief."""
    import subprocess
    import sys

    marke = q.dokumentmarke(store)
    if marke is None:
        p.sagen(f"{q.label}: kein Dokument im Bestand — Skript ({q.lauf[0]}) nicht gerufen")
        return 0
    letzter = store.ingest_marke(q.key)
    if letzter and letzter["ok"] and letzter["marke"] == marke:
        p.sagen(f"{q.label}: nichts Neues seit dem letzten Skriptlauf (Marke {marke})")
        return 0
    p.sagen(f"{q.label}: neues Dokument (Marke {marke}, zuletzt "
            f"{letzter['marke'] if letzter else '—'}) — {q.lauf[0]} wird gerufen")
    if trocken:
        return 0
    pfad = Path(q.lauf[0])
    befehl = [sys.executable, str(pfad if pfad.is_absolute() else ROOT / pfad), *q.lauf[1:]]
    try:
        lauf = subprocess.run(befehl, capture_output=True, text=True, timeout=SKRIPT_TIMEOUT_S,
                              cwd=str(ROOT),
                              env={**os.environ, "COUNCIL_DB": str(store._path)})  # noqa: SLF001
        ok, ausgabe = lauf.returncode == 0, (lauf.stdout + lauf.stderr)
    except subprocess.TimeoutExpired as fehler:
        ok, ausgabe = False, f"Zeitüberschreitung nach {SKRIPT_TIMEOUT_S} s: {fehler}"
    schwanz = "\n".join(ausgabe.strip().splitlines()[-6:])
    store.setze_ingest_marke(q.key, marke, ok, schwanz)
    if ok:
        p.sagen(f"  {q.label}: Skript fertig — {schwanz.splitlines()[-1] if schwanz else 'ohne Ausgabe'}")
    else:
        fehlgeschlagen[q.key] = schwanz
        p.warnen(f"  {q.label}: Skript {q.lauf[0]} endete mit Fehler:\n{schwanz}")
    return 1


def main(db: str | None = None, heute: date | None = None,
         trocken: bool = False, still: bool = False,
         protokoll: finanzquellen.Protokoll | None = None) -> dict:
    """Ein Lauf. ``protokoll`` nur für Tests — im Betrieb spricht der Job nach
    stdout/stderr, und was er sagt, steht im Cron-Log."""
    heute = heute or date.today()
    store = CouncilStore(Path(db or COUNCIL_DB))
    p = protokoll or finanzquellen.Protokoll(still=still)
    neu_gesamt: dict[str, list[int]] = {}
    #: Welche Jahrgänge als Dokument vorliegen — trennt in der Meldung „die
    #: Stadt ist spät dran" von „wir lesen es nicht mehr".
    gesehen: dict[str, set[int]] = {}
    geschuetzt = neue_einheiten = skriptlaeufe = 0
    #: Skriptläufe, die mit Fehler endeten, samt den letzten Zeilen ihrer
    #: Ausgabe — sie gehören in die Meldung.
    fehlgeschlagen: dict[str, str] = {}
    rest: dict[str, set[tuple]] = {}

    try:
        for key in finanzquellen.REIHENFOLGE:
            q = finanzquellen.QUELLEN[key]
            vorhanden = q.balance(store)
            if not q.automatisch:
                if q.lauf:
                    skriptlaeufe += _skriptlauf(q, store, p, trocken, fehlgeschlagen)
                    continue
                # Beobachtet, nicht eingelesen: Diese Schicht kommt per
                # Download und bleibt Sache eines Ingest-Skripts von Hand.
                p.sagen(f"{q.label}: {len(finanzquellen.jahrgaenge(vorhanden))} Jahrgänge, "
                        f"kein Selbstlauf ({q.nachschub})")
                continue

            # Gefragt wird nach EINHEITEN, nicht nach Jahrgängen: Ein
            # Produkt-Jahrgang steckt in zwölf bis dreizehn Anlagen, ein Jahresabschluss
            # in zwei Ebenen. „Jahr ist da" hieße sonst „Jahr ist fertig" —
            # und der Rest käme nie nach.
            kandidaten = q.kandidaten(store)
            moeglich: set[tuple] = set()
            for r in kandidaten:
                moeglich |= r["einheiten"]
            gesehen[key] = {e[0] for e in moeglich}
            erledigt = set(q.unlesbar) & vorhanden
            if erledigt:
                p.warnen(f"  {q.label}: {_kurz(erledigt)} steht inzwischen im Bestand — "
                         f"der Eintrag in `unlesbar` (council/finanzquellen.py) kann weg")
            offen = moeglich - vorhanden - set(q.unlesbar)
            if not offen:
                p.sagen(f"{q.label}: nichts Neues "
                        f"({len(vorhanden)} Einheiten, {len(kandidaten)} Dokumente geprüft)")
                continue

            p.sagen(f"{q.label}: {len(offen)} fehlende Einheit(en) mit Dokument "
                    f"({_kurz(offen)}) — wird eingelesen")
            if trocken:
                continue
            bericht = q.einlesen(store, p, nur_fehlende=True)
            geschuetzt += bericht.get("bestand_geschuetzt", 0)
            gewonnen = {tuple(e) for e in (bericht.get("neue_einheiten") or [])}
            if gewonnen:
                neu_gesamt[key] = sorted({e[0] for e in gewonnen})
            neue_einheiten += len(gewonnen)
            nicht_gepackt = offen - gewonnen
            if nicht_gepackt:
                # Kein Fehler: Ein Dokument, das die Proben nicht besteht, ist
                # genau der Fall, für den es die Proben gibt. Aber es gehört
                # gezählt — sonst versickert es im Log.
                p.warnen(f"  {q.label}: {len(nicht_gepackt)} Einheit(en) nicht übernommen "
                         f"({_kurz(nicht_gepackt)}) — Probe gerissen oder Dokument unlesbar")

        # Herkunft aufräumen und nachzählen. Ein Jahrgang, der neu eingelesen
        # wurde, hat seine alten Herkunfts-Datensätze abgelöst; und eine
        # Zieltabelle, die ihre `herkunft_id` nicht füllt, soll auffallen,
        # bevor jemand sie auf der Seite als Beleg vermisst.
        if not trocken:
            store.herkunft_aufraeumen()
        ohne_herkunft = store.herkunft_luecken()

        # Gescannte Seiten, auf denen Erst- und Zweitleser Zeilen verschieden
        # zuordnen (council/ocr.py, `abgleich`). Ein solcher Zeilenversatz
        # besteht jede Summenprobe — er gehört deshalb in die Meldung, sobald
        # eine Schicht das Dokument liest.
        disputes = store.ocr_disputes()
        ocr_strittig: dict[str, dict[int, list[int]]] = {}
        if disputes:
            for key in finanzquellen.REIHENFOLGE:
                q = finanzquellen.QUELLEN[key]
                if q.erkennung is None:
                    continue
                docs = {r["document_id"]: disputes[r["document_id"]]
                        for r in q.kandidaten(store, kopf_zeichen=1)
                        if r["document_id"] in disputes}
                if docs:
                    ocr_strittig[key] = docs

        as_of = finanzquellen.datenstand(store, heute)
        # Nach dem Lauf noch offen: Einheiten, für die ein Dokument vorliegt,
        # die aber nicht in die Datenbank gekommen sind. Das ist der Teil, den
        # niemand von selbst bemerkt — ein Jahrgang, der halb dasteht, sieht
        # in jeder Jahresliste aus wie ein ganzer.
        for key in finanzquellen.REIHENFOLGE:
            q = finanzquellen.QUELLEN[key]
            if q.automatisch:
                offen_nachher = q.offene_einheiten(store)
                if offen_nachher:
                    rest[key] = offen_nachher
    finally:
        store.close()

    for z in as_of:
        if z["ueberfaellig"]:
            p.warnen(f"  {z['label']}: {', '.join(map(str, z['ueberfaellig']))} überfällig")
    for key, offen in rest.items():
        p.warnen(f"  {finanzquellen.QUELLEN[key].label}: {len(offen)} Einheit(en) weiter "
                 f"offen, obwohl ein Dokument vorliegt ({_kurz(offen)})")
    for tabelle, n in ohne_herkunft.items():
        p.warnen(f"  {tabelle}: {n} Zeile(n) ohne Herkunft — die Tabelle sagt nicht, "
                 f"woher sie kommen (siehe council/herkunft.py)")
    for key, docs in ocr_strittig.items():
        for did, seiten in sorted(docs.items()):
            p.warnen(f"  {finanzquellen.QUELLEN[key].label}: Dokument {did}, Seite "
                     f"{', '.join(map(str, seiten))} — Texterkennungen uneinig "
                     f"(council_ocr_checks)")

    # Der Vergleichsschlüssel für „habe ich das schon gemeldet?" — überfällige
    # Jahrgänge, liegengebliebene Einheiten UND Zeilen ohne Herkunft. Ohne den
    # zweiten Teil bliebe ein halb gelesener Jahrgang für immer stumm.
    #
    # Der dritte Teil fehlte bis 20.08.2026, und das war die stillste Lücke des
    # Jobs: `herkunft_luecken()` wurde gerufen, ins Log geschrieben und als
    # Kennzahl nach `job_runs` gereicht — aber weil er nicht in `ausbleibend`
    # stand, löste er nie eine Mail aus. Ein Cron-Log liest niemand freiwillig;
    # der Code nennt diesen Befund selbst das „Frühwarnsystem der Umstellung"
    # (council/store.py), und ein Frühwarnsystem, das nur flüstert, ist keines.
    #
    # Die Zahl gehört mit in den Schlüssel, nicht nur der Tabellenname: Wächst
    # die Lücke von 3 auf 300 Zeilen, ist das eine neue Nachricht und keine
    # Wiederholung.
    ausbleibend = sorted(
        [_k_jahrgang(z["key"], j) for z in as_of for j in z["ueberfaellig"]]
        + [_k_einheit(key, e) for key, offen in rest.items() for e in offen]
        + [_k_herkunft(tabelle, n) for tabelle, n in ohne_herkunft.items()]
        + [_k_ocr(did, seiten) for docs in ocr_strittig.values()
           for did, seiten in docs.items()]
        + [_k_lauf(key) for key in fehlgeschlagen])

    # Gemeldet wird, was DAZUKOMMT. Eine Liste, die nur kürzer wird, ist keine
    # Nachricht (s. `_zuletzt_gemeldet`).
    gemeldet = False
    neu = set(ausbleibend) - set(_zuletzt_gemeldet()) if ausbleibend and not trocken else set()
    if neu:
        from kern.alerts import notify_admin

        notify_admin(_hinweis_text(as_of, gesehen, rest, heute, ohne_herkunft,
                                   ocr_strittig, fehlgeschlagen,
                                   # Ist alles neu, sagt die Kennzeichnung nichts.
                                   neu if len(neu) < len(ausbleibend) else None),
                     betreff="Ratslotse – Haushaltsdaten: es fehlt etwas",
                     fusszeile="Hinweis des Cron-Jobs check_finanzdaten — kein Fehler.")
        gemeldet = True

    result = {
        "Neue Jahrgänge": sum(len(v) for v in neu_gesamt.values()),
        "Neue Einheiten": neue_einheiten,
        "Bestand geschützt": geschuetzt,
        "Hinweis verschickt": 1 if gemeldet else 0,
        "Skriptläufe": skriptlaeufe,
        "Skriptläufe fehlgeschlagen": len(fehlgeschlagen),
        "Zeilen ohne Herkunft": sum(ohne_herkunft.values()),
        "OCR strittig": sum(len(d) for d in ocr_strittig.values()),
        "ausbleibend": ausbleibend,
    }
    for key, years in neu_gesamt.items():
        result[finanzquellen.QUELLEN[key].label] = ", ".join(map(str, years))
    p.sagen(f"Fertig: {result}")
    # Das Protokoll bleibt im Log, nicht in `job_runs`: Die Kennzahlen eines
    # Laufs stehen im Admin-Panel, und dort gehört keine Textwand hin.
    return result


def _cli() -> int:
    ap = argparse.ArgumentParser(description="Neue Haushalts-Jahrgänge nachziehen")
    ap.add_argument("--db", default=None)
    ap.add_argument("--trocken", action="store_true",
                    help="nur zeigen, was der Lauf täte")
    ap.add_argument("--heute", default=None,
                    help="Stichtag JJJJ-MM-TT (nur zum Prüfen der Fälligkeiten)")
    args = ap.parse_args()
    as_of_date = date.fromisoformat(args.heute) if args.heute else None
    main(db=args.db, heute=as_of_date, trocken=args.trocken)
    return 0


if __name__ == "__main__":
    if len(sys.argv) > 1:
        raise SystemExit(_cli())
    from kern.alerts import run_guarded

    run_guarded(JOB, main)
