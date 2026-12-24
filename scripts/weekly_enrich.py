#!/usr/bin/env python3
"""Weekly enrichment run — keeps the derived data fresh as new decisions arrive.

The daily protocol cron classifies, extracts € amounts, assesses goals and rebuilds
the FTS index. But the *LLM/embedding* enrichments behind the Themen pages, maps,
press links and "Ähnliche Beschlüsse" are heavier and run here, once a week, in order:

     0. Regex-Ernte            ernte_backfill.py           — Amt, Finanz-/Klima-Check, Beschlussvorschlag über den Bestand (kein LLM)
    0b. Sitzungs-Nachlauf      nachlauf_sitzungen.py       — trägt Sitzungen der letzten 24 Monate nach, die der Tageslauf verpasst hat (kein LLM)
     1. Entitäten (NER)        extract_entities.py         — rebuilds council_entities
     2. Beschreibungen         describe_entities.py        — fills missing descriptions (slug-keyed meta survives the rebuild)
    2b. Vagheits-Urteile       warm_topic_vagueness.py     — beurteilt neue Vorschlags-Kandidaten vorab (sonst im Web-Request)
     3. Geocoding              geocode_entities.py         — geocodes new place entities
    3b. Straßen-Geometrie      strassen_snapshot.py        — alle benannten Wege in EINEM Overpass-Aufruf, dann lokal abgleichen
     4. Embeddings/Ähnliche    embed_decisions.py          — re-embeds for "Ähnliche Beschlüsse"
    4b. Anlagen-Texte          backfill_anlagen_texte.py   — lädt Volltexte neuer Anlagen nach (Netz + pypdf, kein LLM)
    4c. Anlagen-Embeddings     embed_anlagen.py            — Chunk-Vektoren der Anlagen für die Gründliche Recherche
    4d. Anlagen-Stellen        attachment_passages.py      — zieht den Stellen-Index der Anlagen nach, wo er gebaut ist (kein LLM)
     5. Verwandte Themen       build_entity_relations.py   — "Hängt zusammen mit…" je Entität
     6. Themen ↔ Beschlüsse    match_topics_decisions.py   — matcht Nutzer-Themen gegen Beschlüsse
     7. Themenfeld-Rückblicke  generate_field_recaps.py    — LLM-Kurzrückblick je Politikfeld (≈ monatlich)
     8. Einfach erklärt        generate_simple_summaries.py — 500er-Wochentranche, neueste zuerst
     9. Personen-Stammdaten    backfill_stammdaten.py      — Mandate/Ausschuss-Besetzungen aus dem Ratsinfo
    10. Tragweite              rate_impact.py              — 500er-Tranche, VOR dem Wichtigkeits-Score
    11. Wichtigkeits-Score     score_importance.py         — mischt Tragweite + Gesprächswert (kein LLM)
   11b. B-Plan-Umringe        fetch_bplan_outlines.py     — Flächen aus openGEOdata, auch wo OSM noch nichts kennt
   11c. Mein Viertel           build_district_projects.py  — bündelt verortete Beschlüsse zu Vorhaben je Ortsbereich
    12. Quizfragen             generate_quiz.py            — füllt Gebiete unter Ziel-Fragenzahl auf
   12b. Quiz aus Daten        build_quiz_formats.py       — Anträge (angenommen/abgelehnt?) und Haushaltsvergleiche (kein LLM)
    13. Interessantheit        rate_interest.py            — 500er-Tranche, speist das Fundstück
    14. Fundstücke             generate_fundstuecke.py     — 21 Tage Vorlauf, idempotent
   14b. Argumente              punkt_argumente.py          — Dafür/Dagegen je Vorgang, nur neue oder gewachsene, höchstens 1 $

Diese Liste MUSS zu STEPS unten passen — und seit 09/2026 hält das
``tests/test_weekly_enrich_liste.py`` fest, statt es nur zu verlangen. Der Satz stand
hier von Anfang an, gehalten hat ihn nichts, und dreimal ist die Liste weggelaufen:
zuerst auf sieben Einträge mit einer Lücke in der Nummerierung (1,2,3,5,5b,6,7),
während STEPS längst vierzehn hatte; danach fehlten die drei Schritte
``backfill_anlagen_texte``, ``embed_anlagen`` und ``build_district_projects``
(08.09.2026 gemessen: 17 gelistete gegen 20 tatsächliche). Wer danach die Laufzeit
oder die LLM-Kosten abschätzte, lag jedes Mal daneben.

Ein Schritt, der zwischen zwei bestehende gehört, bekommt eine Unternummer (2b, 4c)
— so bleiben die gewachsenen Nummern in Kommentaren und Tickets gültig.

Each step runs independently — a failure in one does NOT stop the others. Steps 2–3
are idempotent (only-missing); 1, 4, 5 are full rebuilds (cheap enough weekly).
Schritt 5 braucht 1 und 4 (liest die neu abgeleiteten Entitäten samt Embeddings),
Schritt 10 muss vor 11 laufen, damit die 50/50-Mischung frische Werte sieht.

Cron (Sundays 03:00):
    0 3 * * 0 cd ~/app && .venv/bin/python scripts/weekly_enrich.py >> ~/app/data/weekly_enrich.log 2>&1
"""
from __future__ import annotations

import subprocess
import sys
import time
from pathlib import Path

from dotenv import load_dotenv

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))
load_dotenv(ROOT / ".env")  # für die Alert-Mail (RESEND_API_KEY, ALERT_EMAIL)

from kern.alerts import (  # noqa: E402
    SCHRITT_WARNUNG,
    SCHRITTE_SCHLUESSEL,
    JobFehler,
    fehlschlaege_in_folge,
)
from kern.stopp import Stopp, aus_umgebung  # noqa: E402

#: **Höchstdauer eines Schritts in Sekunden** (``WEEKLY_STEP_MAX_SECONDS``).
#: Bis 10/2026 lief jeder Schritt ohne Grenze: Ein hängender Netzaufruf in
#: EINEM Unterprozess hielt den ganzen Sonntagslauf an — und damit alle
#: Schritte dahinter, ohne dass irgendetwas fehlschlug. Drei Stunden sind
#: großzügig: Die teuersten Schritte (Einfach erklärt, Tragweite,
#: Interessantheit, je 500er-Tranche mit zwei Arbeitern) brauchen auf dem
#: Server eine gute Stunde. Ein Schritt über der Grenze wird beendet und zählt
#: als Fehlschlag (Alarm), der Lauf geht mit dem nächsten weiter.
STEP_MAX_SEKUNDEN = "WEEKLY_STEP_MAX_SECONDS"
STEP_MAX_VORGABE = 3 * 3600
#: Frist für den ganzen Lauf (``WEEKLY_ENRICH_MAX_SECONDS``, Vorgabe: keine)
#: — und vor allem der Deploy-Marker (``kern/stopp.py``): Zwischen zwei
#: Schritten sieht der Lauf nach, ob ein Deploy wartet, und tritt zur Seite.
#: Der nächste Sonntag macht weiter; jeder Schritt fragt „was fehlt noch?".
LAUF_MAX_SEKUNDEN = "WEEKLY_ENRICH_MAX_SECONDS"
#: Kennzahl-Schlüssel, unter dem ein vorzeitiges Ende steht.
ABBRUCH_SCHLUESSEL = "Zur Seite getreten"


def _step_max_sekunden() -> float | None:
    """Die Schrittgrenze aus der Umgebung; ``0`` oder Unlesbares heißt „keine"."""
    import os
    roh = (os.environ.get(STEP_MAX_SEKUNDEN) or "").strip()
    if not roh:
        return float(STEP_MAX_VORGABE)
    try:
        wert = float(roh)
    except ValueError:
        return None
    return wert if wert > 0 else None

#: Schritte, deren Fehlschlag NICHT sofort den ganzen Lauf rot macht —
#: Name → wie oft er hintereinander fallen darf, bevor er es doch tut.
#:
#: **Wozu.** Ein Schritt, der an einem fremden Gratis-Dienst hängt, fällt
#: gelegentlich aus, ohne dass bei uns etwas kaputt ist: Overpass antwortete
#: am 13.09.2026 um 3 Uhr viermal mit 504 („server too busy"), eine Woche
#: zuvor derselben Maschine in 1,2 s mit 200 — und am 17.09. tagsüber mal so,
#: mal so, vom Notebook wie vom Server, auch über den Spiegel. Behandelt wie
#: ein Absturz kostet das eine Alarm-Mail und eine rote Kachel für etwas,
#: das sich am nächsten Sonntag von selbst erledigt.
#:
#: **Und warum trotzdem eine Grenze.** „Manchmal klappt es" ist die Annahme;
#: sie hört auf zu stimmen, wenn ein Dienst dauerhaft weg ist. Drei Wochen in
#: Folge ist kein Ausrutscher mehr — dann ist Rot richtig.
#:
#: Der Preis der Nachsicht ist klar benennbar, sonst stünde sie hier nicht:
#: Beim einzigen geglückten Lauf änderte die Straßen-Geometrie EINE Zeile
#: (``orte_neu=1``, sonst alles unverändert). Was liegen bleibt, ist die
#: Geometrie der in dieser Woche neu dazugekommenen Ortsnamen.
NACHSICHTIG: dict[str, int] = {
    "Straßen-Geometrie": 3,
}

STEPS: list[tuple[str, str]] = [
    # Zuerst und ohne LLM: die Regex-Ernte über den Bestand. Sie steht hier,
    # weil sie sonst gar nicht mehr läuft — als reines Einmal-Skript hatte sie
    # den Bestand nie erreicht (08.09.2026 gemessen: `federfuehrendes_amt`
    # trifft 5069 von 5079 Vorlagen, gespeichert waren 95). Jede spätere
    # Verbesserung an den Regexen in `council/ernte.py` wirkt erst durch
    # diesen Schritt auf die schon gespeicherten Vorlagen. Kostet nichts
    # (~5 s, kein Netz) und schreibt nur, was sich wirklich ändert.
    ("Regex-Ernte", "ernte_backfill.py"),
    # Sitzungen, die der tägliche Kalenderlauf verpasst hat (sein Rückblick
    # reicht drei Monate): 24 Kalenderseiten, nur fehlende Sitzungen werden
    # abgerufen. Am 23.09.2026 fehlten so 48 öffentliche Sitzungen seit 2018 —
    # die Vorlagen darin holt danach der tägliche check_protocols.
    ("Sitzungs-Nachlauf", "nachlauf_sitzungen.py --monate 24"),
    ("Entitäten (NER)", "extract_entities.py"),
    ("Beschreibungen", "describe_entities.py"),
    # Vagheits-Urteile der Vorschlags-Kandidaten VORRECHNEN (LLM, nur fehlende):
    # Sonst beurteilt der Assistent sie im Web-Request, und Schritt 3 steht
    # nach jeder Entitäten-Neuberechnung sekundenlang leer. Nach den
    # Beschreibungen, weil das Urteil sie mit liest.
    ("Vagheits-Urteile", "warm_topic_vagueness.py"),
    ("Geocoding", "geocode_entities.py"),
    # Straßen sind der Sonderfall: Overpass erlaubt dieser IP zwei Abfragen
    # gleichzeitig („Rate limit: 2"), und 500 Einzelabfragen ernten 429/504 —
    # gemessen am 03.09.2026, als ein Reparaturlauf 498 von 513 Straßen still
    # mit einem Nominatim-Einzelsegment abspeiste. EIN Aufruf holt alle 6.534
    # benannten Wege Oldenburgs; der Abgleich läuft danach ohne Netz. Damit
    # reparieren sich auch neu dazugekommene Straßen von selbst.
    ("Straßen-Geometrie", "strassen_snapshot.py aktualisieren"),
    ("Embeddings / Ähnliche", "embed_decisions.py"),
    # Anlagen (Task 33): Volltexte NEUER Anlagen nachladen (Netz+pypdf, kein
    # LLM; der Alt-Bestand kam per Einmal-Batch) und ihre Chunk-Vektoren für
    # den Anlagen-Kanal der Gründlichen Recherche schreiben (hash-idempotent).
    ("Anlagen-Texte", "backfill_anlagen_texte.py --limit 300"),
    ("Anlagen-Embeddings", "embed_anlagen.py"),
    # Stellen-Index der Anlagen (Schalter `anlagen-stellen`, kein LLM): nur neue
    # und geänderte Anlagen, und nur dort, wo der Index von Hand gebaut wurde.
    ("Anlagen-Stellen", "attachment_passages.py --nachziehen"),
    # "Hängt zusammen mit…" je Thema (kein LLM, Sekunden) — muss NACH dem
    # Entitäten-Rebuild und den Embeddings laufen, es liest beide.
    ("Verwandte Themen", "build_entity_relations.py"),
    ("Themen ↔ Beschlüsse", "match_topics_decisions.py"),
    ("Themenfeld-Rückblicke", "generate_field_recaps.py"),
    # „Einfach erklärt"-Kurzfassungen (RL-904): 500er-Wochentranche, neueste
    # zuerst — der Alt-Bestand seit 2018 füllt sich so über einige Wochen auf.
    ("Einfach erklärt", "generate_simple_summaries.py"),
    # Personen-/Gremien-Stammdaten aus dem Ratsinfo (kein LLM, ein paar hundert
    # Requests) — Mandatswechsel und neue Ausschuss-Besetzungen kommen so
    # spätestens nach einer Woche an.
    ("Personen-Stammdaten (Ratsinfo)", "backfill_stammdaten.py"),
    # Wichtigkeits-Score der Beschlüsse neu berechnen (kein LLM) — hebt wichtige
    # Beschlüsse in Listen und im Quiz hervor. Vor dem Quiz, damit dessen
    # „ratspolitik"-Fragen die frischen Scores nutzen.
    # Tragweite (RL-U16, LLM): 500er-Tranche VOR dem Wichtigkeits-Score,
    # damit die 50/50-Mischung frische Werte sieht.
    ("Tragweite", "rate_impact.py --limit 500"),
    ("Wichtigkeits-Score", "score_importance.py"),
    # Bebauungsplan-Umringe der Stadt (openGEOdata, ein Aufruf, kein LLM):
    # die Flächen, die „Mein Viertel" an Bebauungsplan-Beschlüsse hängt —
    # auch dort, wo noch nichts gebaut ist und OSM deshalb nichts kennt.
    ("Bebauungsplan-Umringe (Stadt)", "fetch_bplan_outlines.py"),
    # „Mein Viertel" (LLM, gecacht): Richter-Urteil je neuem verorteten
    # Beschluss und Bündelung zu Vorhaben je Ortsbereich. Nach dem Geocoding
    # und der Ortszuordnung, weil es deren Tabellen liest.
    ("Mein Viertel — Vorhaben", "build_district_projects.py"),
    # Quizfragen auffüllen (LLM) — nur Gebiete unter Ziel-Fragenzahl, ersetzt
    # ausgemusterte Fragen und deckt neue Beschluss-Themen ab.
    ("Quizfragen", "generate_quiz.py"),
    # Quizfragen aus den eigenen Daten (kein LLM): Anträge mit ihrem Ausgang
    # und Haushaltsprodukte im Vergleich. Nach dem Gesprächswert oben nicht
    # nötig — er nutzt den vom Vorlauf, neue Anträge kommen eine Woche später.
    ("Quiz aus Daten", "build_quiz_formats.py"),
    # Interessantheit (RL-U11, LLM): 500er-Wochentranche, neueste zuerst —
    # speist das Fundstück des Tages; der Alt-Bestand füllt sich über Wochen.
    ("Interessantheit", "rate_interest.py --limit 500"),
    # Fundstücke 21 Tage im Voraus (nur fehlende Tage, idempotent).
    ("Fundstücke", "generate_fundstuecke.py --days 21"),
    # Dafür/Dagegen je Vorgang (LLM, rund 0,0008 $ je Vorgang): nur Vorgänge
    # der letzten zwölf Monate, deren Wortbeiträge seit der letzten Auswertung
    # gewachsen sind. Bis 12/2026 lief das Skript nur von Hand — auf Prod war
    # die Tabelle leer, und weder der Reiter „Argumente" noch der Block in der
    # Themen-Mail konnten je erscheinen. Die Kostengrenze deckt auch den
    # ersten Lauf über den ganzen Bestand (296 Vorgänge am 10.11.2026).
    ("Argumente", "punkt_argumente.py --schreiben --max-usd 1"),
]


def main(stopp: Stopp | None = None, step_max: float | None = -1.0,
         abbruch: list[str] | None = None) -> list[dict]:
    """Läuft alle Schritte durch und gibt je Schritt ein Protokoll zurück.

    **Warum je Schritt und nicht nur die Gescheiterten.** Bis 09/2026 gab es
    hier nur die Namen der Fehlschläge, und in der Cron-Übersicht stand
    entsprechend eine einzige Zahl („16 Schritte, 0 fehlgeschlagen"). Welcher
    Schritt zwei Stunden brauchte und welcher stumm nichts tat, sah man nur im
    Log auf dem Server — obwohl der Lauf es die ganze Zeit wusste. 22 der 25
    Schritte rufen kein ``run_guarded``, schreiben also auch keine eigene
    ``job_runs``-Zeile; ihre Bilanz kann nur von hier kommen.

    Ein Eintrag ist ``{"name", "script", "status", "duration_s"}``; ``status``
    ist ``ok``, ``warn`` oder ``error``. Falsy bei Erfolg ist die Rückgabe
    damit nicht mehr — ``_guarded_main`` wertet sie aus, und ``__main__`` ruft
    nur den.

    ``warn`` ist ein Fehlschlag, der (noch) niemanden weckt: s. ``NACHSICHTIG``.

    ``stopp`` fragt VOR jedem Schritt, ob ein Deploy wartet oder die Frist um
    ist; dann endet der Lauf dort, die übrigen Schritte fehlen im Protokoll,
    und der Grund (``deploy``/``frist``) landet in ``abbruch``.
    ``step_max`` begrenzt jeden Schritt (``-1`` = aus der Umgebung, ``None`` =
    ohne Grenze).
    """
    if step_max == -1.0:
        step_max = _step_max_sekunden()
    protokoll: list[dict] = []
    for name, script in STEPS:
        grund = stopp.grund() if stopp is not None else None
        if grund is not None:
            print(f"\n=== {grund.text} Offen: {name} und folgende. ===", flush=True)
            if abbruch is not None:
                abbruch.append(grund.schluessel)
            break
        print(f"\n=== {name} ({script}) ===", flush=True)
        start = time.monotonic()
        status = "ok"
        try:
            # Der Step-String darf Argumente tragen ("rate_interest.py --limit 500").
            parts = script.split()
            r = subprocess.run(
                [sys.executable, str(ROOT / "scripts" / parts[0]), *parts[1:]], cwd=str(ROOT),
                timeout=step_max,
            )
            if r.returncode != 0:
                status = _fehlstatus(name, f"exit {r.returncode}")
        except subprocess.TimeoutExpired as exc:
            # subprocess.run beendet das Kind selbst (kill + wait).
            status = _fehlstatus(name, f"nach {exc.timeout:.0f} s abgebrochen")
        except Exception as exc:  # noqa: BLE001 — never let one step abort the run
            status = _fehlstatus(name, repr(exc))
        protokoll.append({"name": name, "script": script, "status": status,
                          "duration_s": round(time.monotonic() - start, 1)})
    failed = [s["name"] for s in protokoll if s["status"] == "error"]
    wackelig = [s["name"] for s in protokoll if s["status"] == SCHRITT_WARNUNG]
    print(f"\n=== weekly_enrich fertig — {len(protokoll) - len(failed) - len(wackelig)}/{len(STEPS)} ok"
          + (f", fehlgeschlagen: {', '.join(failed)}" if failed else "")
          + (f", wackelig: {', '.join(wackelig)}" if wackelig else "") + " ===", flush=True)
    return protokoll


def _fehlstatus(name: str, grund: str) -> str:
    """``error`` — oder ``warn``, solange dieser Schritt nachsichtig ist.

    Die Meldung steht hier und nicht an den beiden Aufrufstellen, damit sie in
    beiden Fällen (Exit-Code und Absturz) dieselbe Zählung nennt: Wer im Log
    „2 von 3" liest, weiß ohne Nachrechnen, wie viel Luft noch ist.
    """
    grenze = NACHSICHTIG.get(name)
    if grenze is None:
        print(f"!! {name} fehlgeschlagen ({grund}) — weiter mit dem Rest.", flush=True)
        return "error"
    # +1, weil der laufende Lauf noch in keiner job_runs-Zeile steht.
    in_folge = fehlschlaege_in_folge("weekly_enrich", name) + 1
    if in_folge >= grenze:
        print(f"!! {name} fehlgeschlagen ({grund}) — zum {in_folge}. Mal in Folge, "
              f"das ist kein Ausrutscher mehr. Der Lauf wird gemeldet.", flush=True)
        return "error"
    print(f" ~ {name} fehlgeschlagen ({grund}) — {in_folge}. Mal von {grenze} in Folge, "
          f"noch kein Alarm. Weiter mit dem Rest.", flush=True)
    return SCHRITT_WARNUNG


def _guarded_main() -> dict:
    """main() meldet Teil-Fehler über die Rückgabe, nicht per Exception — für
    den Alert-Weg (run_guarded) in eine Exception übersetzen. Bei Erfolg sind
    die Kennzahlen die Schritt-Bilanz für die Cron-Übersicht.

    Der Fehlerfall trägt sie seit 09/2026 **mit** (``JobFehler``): Vorher warf
    dieser Weg ein nacktes ``RuntimeError``, und ``run_guarded`` verwarf die
    Kennzahlen bei jeder Exception — ausgerechnet am Tag eines Fehlschlags
    stand in ``job_runs`` also nur „error".
    """
    abbruch: list[str] = []
    stopp = aus_umgebung(ROOT / "data", LAUF_MAX_SEKUNDEN)
    protokoll = main(stopp, abbruch=abbruch)
    # Nur ``error`` weckt jemanden. Ein ``warn`` steht im Protokoll und damit
    # in der Kachel, bleibt aber ohne Mail und ohne rote Jobzeile — sonst
    # unterschiede sich die Nachsicht nicht von ihrem Gegenteil.
    # NUR die Liste, keine abgeleiteten Zahlen daneben. Bis 09/2026 standen
    # hier zusätzlich „Schritte gesamt" und „davon fehlgeschlagen" — im Panel
    # als zwei Chips, direkt über der Zeile „18 Schritte · 1 fehlgeschlagen",
    # die dasselbe sagt. Zwei Darstellungen einer Zahl können auseinanderlaufen;
    # die Liste ist die Quelle, das Zählen macht, wer sie anzeigt.
    kennzahlen: dict = {SCHRITTE_SCHLUESSEL: protokoll}
    if abbruch:
        # „deploy" oder „frist" — kein Fehler, der Rest kommt nächsten Sonntag.
        kennzahlen[ABBRUCH_SCHLUESSEL] = abbruch[0]
    failed = [s["name"] for s in protokoll if s["status"] == "error"]
    if failed:
        raise JobFehler(
            "mindestens ein Teil-Schritt ist fehlgeschlagen (Details im Log): "
            + ", ".join(failed), kennzahlen)
    return kennzahlen


if __name__ == "__main__":
    from kern.alerts import run_guarded

    run_guarded("weekly_enrich", _guarded_main)
