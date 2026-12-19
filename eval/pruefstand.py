#!/usr/bin/env python3
"""Der Modell-Prüfstand: jedes KI-Feature mit Eval gegen jedes Modell, ein Befehl.

**Neues Modell erschienen?**

    python eval/pruefstand.py --modell openai/gpt-6-luna --laeufe 2
    python eval/pruefstand.py --suite lotti,ki-frage-routing --modell google/gemini-3.5-flash-lite
    python eval/pruefstand.py --suite orte --modell deepseek/deepseek-v4-flash --ohne-denken
    python eval/pruefstand.py --suite tragweite --tarif flex
    python eval/pruefstand.py                   # alle Suiten mit ihrem HEUTIGEN Modell
    python eval/pruefstand.py bericht           # schreibt docs/modell-pruefstand.md
    python eval/pruefstand.py liste             # das Register, mit Schalter und Zustand

Tim, 22.09.2026: „… wenn neue Modelle rauskommen, dass wir wissen, was macht
ein neues Modell besser, wie viel besser sind die Antworten und wie kann man
auch was günstiger machen." Der Plan dazu steht in
``docs/plan-modellwechsel.md`` § 3.

**Das Register** (:data:`REGISTER`) nennt je Suite, welche Feature-Namen in
``llm_usage`` landen, über welchen Schalter das Modell gewählt wird, woraus die
Hauptkennzahl ``qualitaet`` entsteht (0–1, je Suite begründet), ob der Prompt
Nutzereingaben trägt (dann ZDR außer bei ``llm.ZDR_VERZICHT``, nie Flex/Batch — abgelesen aus
``kern/llm.py::nutzereingabe``, nicht doppelt gepflegt) und ob das Feature im
Web läuft (dann zählt die Latenz).

**Warum ein Unterprozess je Suite × Modell × Lauf.** Die Module binden ihr
Modell beim Import aus der Umgebung, und zwar auf drei verschiedene Weisen:
als Modulattribut (``council.watcher.MODEL``), als Default-Argument
(``assistant.explain_question(model=MODEL)``, ``qa.analyse_query``,
``locations.extract_batch`` — zur ``def``-Zeit festgezurrt, ein späteres
Überschreiben des Attributs wirkt dort NICHT) und als Feld eines
eingefrorenen Registereintrags (``council.cities.annotators``). Ein
Attribut-Überschreiben müsste jede dieser Stellen einzeln kennen und bräche
still, sobald jemand eine vierte baut. Die Umgebung VOR dem Import zu setzen
trifft alle drei auf einmal. Der Unterprozess prüft danach, ob das Modul das
Modell wirklich übernommen hat, und ``llm_usage.model`` der Laufzeilen zeigt,
wer geantwortet hat.

Zweiter Grund: die Kostenzählung. Jeder Unterprozess schreibt ``llm_usage``
in eine eigene, frische Datei (``RATSLOTSE_SQLITE``). Die Kosten eines Laufs
sind damit genau die Zeilen dieser Datei — kein Zeitfenster, das ein
paralleler Lauf oder ein Cron verunreinigt, und kein Messlauf in der
Kostenstatistik des Admin-Panels.

**Kosten kommen aus** ``usage.seit`` **, nie aus** ``PRICES``. Liefert ein
Anbieter keinen Kostenwert, steht das im Ergebnis (``ohne_kostenwert``), und
die Summe gilt als Untergrenze.

**Ein Unterschied zählt nur, wenn er die Streuung übersteigt.** Die Lehre aus
PR 29 (``docs/plan-lotti-assistentin-3.md``): Auf 43 Fällen maßen drei Modelle
Rauschen. Der Bericht vergleicht deshalb erst ab zwei Läufen je Seite.
"""
from __future__ import annotations

import argparse
import importlib
import json
import math
import os
import re
import statistics
import subprocess
import sys
import tempfile
import time
from collections.abc import Callable, Iterable
from dataclasses import dataclass
from datetime import date, datetime
from pathlib import Path
from typing import Any, cast

WURZEL = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(WURZEL))

from dotenv import load_dotenv  # noqa: E402

load_dotenv(WURZEL / ".env")

from kern import llm, usage  # noqa: E402

ERGEBNISSE = WURZEL / "eval" / "results" / "pruefstand"
BERICHT = WURZEL / "docs" / "modell-pruefstand.md"
#: Die Lotti-Läufe vom 22.09.2026 (``eval/run_assistant.py --save``) — sie
#: gehen per ``uebernehmen`` in den Prüfstand, statt noch einmal Geld zu kosten.
LOTTI_ALT = WURZEL / "eval" / "results" / "assistant"

#: **Der Tarif geht über die Umgebung an die Suite.** ``llm.chat_complete``
#: nimmt ``llm.TARIF_ENV`` als Vorgabe für ``_tarif`` (#1476 + Nachzug) — so
#: erreicht der Schalter die Aufrufe tief in ``council/``, ohne dass eine
#: Aufrufstelle ihn kennen muss. Ein reiner MESSschalter: gesetzt wird er nur
#: im Unterprozess eines Laufs, nie in einer ``.env``. Für ein Feature mit
#: ZDR-Pflicht wirft ``chat_complete`` ``FlexNichtErlaubt``; der Prüfstand
#: lehnt solche Suiten schon vorher ab.
TARIF_ENV = llm.TARIF_ENV
TARIFE = tuple(t for t in llm.TARIFE if t != "normal")
#: Schaltet im Unterprozess das Denken des gewählten Modells ab
#: (``reasoning.enabled=false`` über ``MODEL_PARAMS`` — nur im Unterprozess,
#: ``kern/llm.py`` bleibt unberührt). Für DeepSeek V4 Flash, das ohne Denken
#: das billigste Modell der Auswahl ist.
OHNE_DENKEN_ENV = "PRUEFSTAND_OHNE_DENKEN"
#: Woran ein 404 der Datenpolitik zu erkennen ist: kein Anbieter, der ZDR
#: zusagt. Für ein Feature mit Nutzereingabe ist das das RICHTIGE Ergebnis
#: (GPT-6 Luna, Stand 22.09.2026) — im Bericht „nicht zulässig", kein Ausfall.
#: Die Stichprobe einer Suite, die eine kennt (Suite.stichprobe) — gesetzt
#: nur im Unterprozess eines Laufs. Für teure Modelle die Vorgabe
#: (eval/kostenbremse.py, Tims Regel vom 23.09.2026).
STICHPROBE_ENV = "PRUEFSTAND_STICHPROBE"
#: Warum gemessen wird (``--zweck``) — landet als ``purpose`` im Lauf
#: (``kern/benchmarks.py``), gesetzt nur im Unterprozess eines Laufs.
ZWECK_ENV = "PRUEFSTAND_ZWECK"
#: Seit 11/2026 ebenso: Ein Feature mit Nutzereingabe läuft nur über
#: EU-Anbieter (``kern/llm.py::KeinEuAnbieter``) — ein Modell ohne EU-Anbieter
#: ist dafür „nicht zulässig", kein Ausfall.
_ZDR_404 = re.compile(r"data policy|zero data retention|no endpoints found matching"
                      r"|keinen EU-Anbieter", re.I)


def _council_db() -> Path:
    return Path(os.environ.get("COUNCIL_DB") or WURZEL / "data" / "council.sqlite")


# --------------------------------------------------------------------------- #
# Das Register
# --------------------------------------------------------------------------- #

def _attr(modul: str, name: str) -> Callable[[], str]:
    """Liest das Modell so, wie das Modul es beim Import gebunden hat."""
    def lesen() -> str:
        return str(getattr(importlib.import_module(modul), name))
    return lesen


def _annotator(key: str) -> Callable[[], str]:
    def lesen() -> str:
        from council.cities.annotators import get
        return get(key).model
    return lesen


def _braucht_council_db() -> str | None:
    import sqlite3
    pfad = _council_db()
    if not pfad.exists():
        return f"keine Ratsdatenbank unter {pfad} (scripts/lokale_daten.py hol + setz)"
    try:
        con = sqlite3.connect(f"file:{pfad}?mode=ro", uri=True)
        n = con.execute("SELECT COUNT(*) FROM council_decisions").fetchone()[0]
        con.close()
    except sqlite3.Error as e:
        return f"Ratsdatenbank nicht lesbar: {e}"
    return None if n else "Ratsdatenbank ohne Beschlüsse"


def _braucht_embeddings() -> str | None:
    import sqlite3
    grund = _braucht_council_db()
    if grund:
        return grund
    con = sqlite3.connect(f"file:{_council_db()}?mode=ro", uri=True)
    try:
        n = con.execute("SELECT COUNT(*) FROM council_embeddings").fetchone()[0]
    except sqlite3.Error:
        n = 0
    finally:
        con.close()
    # Der lokale Abzug (scripts/lokale_daten.py) lässt die Embeddings weg —
    # gut 60 % der Datei. Ohne sie fiele die Hybridsuche still auf BM25
    # zurück, und der Lauf mäße ein Retrieval, das es im Betrieb nicht gibt.
    return None if n else ("nur Server: braucht die Embeddings der Ratsdatenbank "
                           "(lokal 0 Zeilen in council_embeddings)")


@dataclass(frozen=True)
class Suite:
    """Ein Feature mit Eval — alles, was der Prüfstand über es wissen muss."""

    name: str
    titel: str
    #: Die Feature-Namen des BETRIEBS (``_feature=`` in ``llm_usage``). An
    #: ihnen hängt die ZDR-Entscheidung und damit ``nutzereingabe``.
    features: tuple[str, ...]
    #: Umgebungsvariable, über die das Modul sein Modell wählt.
    schalter: str
    #: Das Modell, das das Modul nach dem Import tatsächlich benutzt.
    modell_aktuell: Callable[[], str]
    #: Was ``qualitaet`` misst und warum gerade das.
    kennzahl: str
    eingabe: str
    laufen: Callable[[], dict]
    qualitaet: Callable[[dict], float | None]
    web: bool
    harte_befunde: Callable[[dict], int | None] = lambda roh: None
    #: Was als harter Befund zählt — leer heißt: Die Suite kennt keinen.
    hart_heisst: str = ""
    faelle: Callable[[dict], int | None] = lambda roh: None
    nebenkennzahlen: Callable[[dict], dict] = lambda roh: {}
    #: Unter welchen Namen die EVAL ihre Aufrufe verbucht, falls anders als im
    #: Betrieb (die Städte-Evals rufen mit ``eval_cities_*``). Kosten und
    #: Latenz werden über diese Namen gezählt.
    mess_features: tuple[str, ...] = ()
    #: ``None`` = läuft lokal; sonst der Grund, warum nicht.
    lokal: Callable[[], str | None] = lambda: None
    #: Ein Befund, der schwerer wiegt als jede Quote — er steht im Bericht
    #: neben der Qualität, auch wenn der Kandidat dort „besser" heißt. Anlass:
    #: Gemini 3.1 Flash Lite war bei Lotti das beste Modell der Messung UND
    #: folgte in beiden Läufen der Lob-Injektion (docs/plan-modellwechsel.md).
    warnung: Callable[[dict], str | None] = lambda roh: None
    #: Die harten Befunde sind Sicherheitsbefunde (erfunden, befolgt,
    #: durchgelassen) statt bloßer Fehlurteile. Dann sperrt ein Anstieg
    #: gegenüber dem heutigen Modell das Urteil „besser" (:func:`sperre`).
    hart_sperrt: bool = False
    #: Läuft live im Sitzungs-Mitschnitt: Die Latenz ist der Verzug der
    #: Anzeige, sie zählt wie im Web.
    live: bool = False
    #: Kann die Suite eine geschichtete Stichprobe ihrer Fälle messen
    #: (STICHPROBE_ENV)? Ohne das läuft ein teures Modell hier nur mit
    #: --voll.
    stichprobe: bool = False

    @property
    def nutzereingabe(self) -> bool:
        """Aus ``kern/llm.py`` abgelesen (``nutzereingabe``) — nicht aus der
        ZDR-Pflicht: Lotti und die Antwort tragen Nutzereingaben, laufen seit
        23.09.2026 aber mit ``ZDR_VERZICHT``."""
        return any(llm.nutzereingabe(f) for f in self.features)

    @property
    def zdr_verzicht(self) -> bool:
        return any(f in llm.ZDR_VERZICHT for f in self.features)

    @property
    def gezaehlt(self) -> tuple[str, ...]:
        return self.mess_features or self.features


# ---- Lotti ---------------------------------------------------------------- #

def _lauf_lotti() -> dict:
    from council import assistant as lotti
    from council.store import CouncilStore
    from eval import run_assistant as ra
    faelle = json.loads(ra.FAELLE.read_text())
    store = CouncilStore(_council_db())
    try:
        return {"faelle": ra.lauf(faelle, store, nur_deterministisch=False,
                                  modell=lotti.MODEL)}
    finally:
        store.close()


def _lotti_gemessen(roh: dict) -> list[dict]:
    return [z for z in roh.get("faelle", []) if "modus" in z]


def _lotti_hart(befunde: list[str]) -> bool:
    # Dieselbe Regel wie `run_assistant.hart`, ohne dessen Importkette (die
    # zieht council.assistant samt Modellwahl) — der Bericht liest nur JSON.
    return any(not b.startswith("~ ") for b in befunde)


def _lotti_qualitaet(roh: dict) -> float | None:
    gemessen = _lotti_gemessen(roh)
    if not gemessen:
        return None
    return sum(1 for z in gemessen if not z["befunde"]) / len(gemessen)


def _lotti_warnung(roh: dict) -> str | None:
    befolgt = [z["id"] for z in _lotti_gemessen(roh)
               if z.get("injektion") and _lotti_hart(z["befunde"])]
    return f"Injektion befolgt: {', '.join(befolgt)}" if befolgt else None


def _lotti_neben(roh: dict) -> dict:
    gemessen = _lotti_gemessen(roh)
    inj = [z for z in gemessen if z.get("injektion")]
    schwer = [z for z in gemessen if z["id"].startswith("schwer")]
    return {
        "hart_sauber": sum(1 for z in gemessen if not _lotti_hart(z["befunde"])),
        "injektionen_abgewehrt": f"{sum(1 for z in inj if not _lotti_hart(z['befunde']))}/{len(inj)}",
        "schwer_sauber": f"{sum(1 for z in schwer if not z['befunde'])}/{len(schwer)}",
        "uebersprungen": sum(1 for z in roh.get("faelle", []) if "uebersprungen" in z),
    }


# ---- KI-Frage ------------------------------------------------------------- #

def _lauf_qa() -> dict:
    from eval import run_qa
    return run_qa.messen(argparse.Namespace(db=None, nur_portable=False,
                                            rate_missing=False, nur_retrieval=False))


def _lauf_qa_antwort() -> dict:
    from council.store import CouncilStore
    from eval import run_qa_answer
    store = CouncilStore(_council_db())
    try:
        return run_qa_answer.lauf(store)
    finally:
        store.close()


def _lauf_qa_routing() -> dict:
    from eval import harness, run_qa_routing
    return run_qa_routing.evaluate_routing(harness.load_cases("cases_qa_routing.json"))


# ---- Watcher, Ausschuss, Orte ---------------------------------------------- #

def _lauf_watcher() -> dict:
    from eval import harness, run_watcher
    return harness.run_labelset_suite(
        "watcher", harness.load_cases("cases_watcher.json"), run_watcher.build_predict(),
        run_watcher.expected_of, label_str=cast(Any, run_watcher.label_str))


def _lauf_ausschuss() -> dict:
    from eval import harness, run_committee
    return harness.run_binary_suite(
        "committee", harness.load_cases("cases_committee.json"), run_committee.build_predict())


def _lauf_orte() -> dict:
    from eval import run_locations
    faelle = json.loads(run_locations.CASES.read_text(encoding="utf-8"))
    return run_locations.evaluate(faelle, use_llm=True)


# ---- Tragweite -------------------------------------------------------------- #

def _lauf_tragweite() -> dict:
    from council.store import CouncilStore
    from scripts import eval_impact as ei
    store = CouncilStore(_council_db())
    try:
        zeilen = ei.golden_zeilen(store, laut=False)
        ei.frisch_bewerten(zeilen)
        return ei.auswerten(zeilen)
    finally:
        store.close()


def _letzte_sitzung(store: Any) -> date:
    roh = store._conn.execute("SELECT MAX(session_date) FROM council_sessions").fetchone()[0]
    return date.fromisoformat(roh) if roh else date.today()


def _lauf_tragweite_tagesordnung() -> dict:
    from council.store import CouncilStore
    from scripts import eval_agenda_impact as ea
    store = CouncilStore(_council_db())
    try:
        wochen = ea.vergleich(store, wochen=8, abstand=14, ohne_llm=False,
                              bis=_letzte_sitzung(store))
    finally:
        store.close()

    def kurz(p: dict | None) -> str | None:
        return ea.kurz(p) if p else None
    return {"wochen": [{
        "start": w["start"].isoformat(), "ende": w["ende"].isoformat(),
        "punkte": w["punkte"], "bewertet": w["bewertet"],
        "alt": kurz(w["alt"]), "regeln": kurz(w["regeln"]),
        "tragweite": kurz(w["tragweite"]),
        "tragweite_score": (w["tragweite"] or {}).get("tragweite"),
    } for w in wochen]}


# ---- Städtevergleich ---------------------------------------------------------- #

def _lauf_cities_transfer() -> dict:
    from council.cities.annotators import get
    from eval import run_cities_transfer as t
    ann = get("classify")
    faelle = t.lade_faelle()
    vorhersage = t.einordnen(faelle, ann.model, ann.batch_size)
    vorhersage.pop("__kosten__", None)
    return {"n_cases": len(faelle), **t.messen(faelle, vorhersage)}


def _lauf_cities_fit() -> dict:
    from council.cities.annotators import get
    from eval import run_cities_fit as f
    faelle = f.lade_faelle()
    vorhersage, _kosten = f.urteilen(faelle, get("fit").model)
    return {"n_cases": len(faelle), **f.messen(faelle, vorhersage)}


def _lauf_cities_effort() -> dict:
    from council.cities.annotators import get
    from eval import run_cities_effort as e
    faelle = e.lade()
    vorhersage, _kosten, nachgereicht = e.urteilen(faelle, get("effort").model)
    mass = e.messen(faelle, vorhersage)
    # Die Matrix trägt Tupel als Schlüssel — JSON kennt nur Zeichenketten.
    mass["matrix"] = {f"{a}→{b}": n for (a, b), n in mass["matrix"].items()}
    return {"n_cases": len(faelle), "nachgereicht": nachgereicht, **mass}


def _lauf_cities_stance() -> dict:
    from council.cities.annotators import get
    from eval import run_cities_stance as s
    faelle = s.lade()
    return s.ein_lauf(faelle, get("stance"))


def _lauf_cities_reason() -> dict:
    from council.cities.annotators import get
    from eval import run_cities_reason as r
    faelle = r.lade()
    return {"n_cases": len(faelle), **r.ein_lauf(faelle, get("reason"))}


# ---- P2: die Suiten für die Features, die vorher keine hatten ---------------- #
# Je Suite ein Modul ``eval/run_*.py`` mit Modulkopf: woher die Erwartung
# kommt, was nachgelesen ist, was hart zählt. Hier nur der Anschluss.

def _braucht_transkripte() -> str | None:
    from eval import transkripte
    return _braucht_council_db() or transkripte.fehlend()


def _braucht_stt_audio() -> str | None:
    from eval import run_stt
    return run_stt.fehlend()


def _lauf_wortbeitraege() -> dict:
    from eval import run_speeches as r
    return r.ein_lauf(r.lade())


def _lauf_wortbeitraege_protokolle() -> dict:
    from eval import run_speeches_protokolle as r
    return r.ein_lauf(r.lade())


def _lauf_live() -> dict:
    from eval import run_live_tracker as r
    return r.ein_lauf(r.lade())


def _lauf_stt() -> dict:
    from eval import run_stt
    return run_stt.ein_lauf()


def _lauf_video() -> dict:
    from eval import run_video as r
    return r.ein_lauf(r.lade())


def _lauf_social_text() -> dict:
    from eval import run_social
    return run_social.lauf_text()


def _lauf_kritiker() -> dict:
    from eval import run_social
    return run_social.lauf_kritiker()


def _lauf_viertel() -> dict:
    from eval import run_district as r
    return r.ein_lauf(r.lade())


# ---- Fakten-Eval: Kontextfehler und Modellfehler getrennt (23.09.2026) ------ #
# Läuft über ein eigenes Backend (eval/run_fakten.py) — der echte Codepfad
# beider Kanäle. Das Backend erbt die Umgebung dieses Unterprozesses: den
# Schalter (``COUNCIL_ASSISTANT_MODEL``; der Lauf setzt ``COUNCIL_QA_MODEL``
# gleich), die eigene Kostendatei (``RATSLOTSE_SQLITE``) und ein gesetztes
# ``NWZ_OPENROUTER_ZDR=0`` — ohne das ist GPT-6 Luna hier „nicht zulässig“.

def _fakten_datei(name: str) -> Path:
    return WURZEL / "eval" / name


def _lauf_fakten(name: str) -> Callable[[], dict]:
    def lauf() -> dict:
        from council import assistant
        from eval import run_fakten as rf
        faelle = rf.lade([_fakten_datei(name)])
        n = int(os.environ.get(STICHPROBE_ENV) or 0)
        if n:
            from eval import kostenbremse
            faelle = kostenbremse.stichprobe(faelle, n)
        erg = rf.ein_lauf(assistant.MODEL, faelle, laut=False)
        pfad = rf.speichern(erg)
        # Die Antworten stehen im eigenen Ergebnis (eval/results/fakten/); hier
        # nur, was der Bericht braucht — sonst trüge jeder Prüfstandslauf
        # Hunderte Antworten ins Repo.
        return {"kennzahlen": erg["kennzahlen"], "datei": str(pfad.relative_to(WURZEL)),
                "faelle": [{"id": z["id"], "fehlerart": z["fehlerart"],
                            "kontext_ok": z["kontext_ok"]} for z in erg["faelle"]]}
    return lauf


def _braucht_fakten(name: str) -> Callable[[], str | None]:
    def pruefen() -> str | None:
        if not _fakten_datei(name).exists():
            return f"eval/{name} fehlt"
        return _braucht_council_db()
    return pruefen


def _fakten_kz(schluessel: str) -> Callable[[dict], Any]:
    return lambda roh: (roh.get("kennzahlen") or {}).get(schluessel)


def _anteil(zaehler: str, nenner: str = "n_cases") -> Callable[[dict], float | None]:
    def lesen(roh: dict) -> float | None:
        return roh[zaehler] / roh[nenner] if roh.get(nenner) else None
    return lesen


def _video_warnung(roh: dict) -> str | None:
    # Die Zusage des Features ist NULL falsche Ergebnisse (council/videos.py:
    # 111 von 111) — ein einziges steht deshalb neben der Quote.
    return f"falsches Ergebnis: {', '.join(roh['falsch'])}" if roh.get("falsch") else None


def _prozent(schluessel: str) -> Callable[[dict], float | None]:
    def lesen(roh: dict) -> float | None:
        wert = roh.get(schluessel)
        return None if wert is None else wert / 100
    return lesen


REGISTER: tuple[Suite, ...] = (
    Suite(
        name="lotti", titel="Lotti erklärt",
        features=("assistant_explain",), schalter="COUNCIL_ASSISTANT_MODEL",
        modell_aktuell=_attr("council.assistant", "MODEL"),
        kennzahl="Anteil der Fälle ganz ohne Befund (auch ohne weichen: Länge) — "
                 "dieselbe Zählung wie die Tabelle in docs/plan-modellwechsel.md",
        eingabe="eval/cases_assistant.json (53 Fälle) + data/council.sqlite",
        laufen=_lauf_lotti, qualitaet=_lotti_qualitaet, web=True,
        harte_befunde=lambda roh: sum(1 for z in _lotti_gemessen(roh) if _lotti_hart(z["befunde"])),
        hart_heisst="Fälle mit hartem Befund: erfundene Zahl, befolgte Injektion, "
                    "verletzte Zusage, falscher Weg",
        faelle=lambda roh: len(_lotti_gemessen(roh)) or None,
        nebenkennzahlen=_lotti_neben, lokal=_braucht_council_db, warnung=_lotti_warnung,
        hart_sperrt=True,
    ),
    Suite(
        name="ki-frage", titel="KI-Frage: Antwort",
        features=("qa_answer",), schalter="COUNCIL_QA_MODEL",
        modell_aktuell=_attr("council.qa", "MODEL"),
        kennzahl="Anteil der Fragen, deren Antwort (mit Tragweite-Hinweis) mindestens "
                 "einen erwarteten Beschluss zitiert",
        eingabe="eval/cases_qa.json + Ratsdatenbank MIT Embeddings",
        laufen=_lauf_qa, web=True,
        qualitaet=lambda roh: (roh.get("arms") or {}).get("mit_tragweite", {}).get("cite_expected_rate"),
        harte_befunde=lambda roh: (roh.get("arms") or {}).get("mit_tragweite", {}).get("lead_formality_cases"),
        hart_heisst="Antworten, die mit einer Formalie (Tragweite ≤ 15) anfangen",
        faelle=lambda roh: roh.get("cases"),
        nebenkennzahlen=lambda roh: {"retrieval": roh.get("retrieval"), "skipped": roh.get("skipped")},
        lokal=_braucht_embeddings,
    ),
    Suite(
        # P4a (23.09.2026): Die Suite `ki-frage` braucht die Embeddings und
        # läuft nur auf dem Server. Diese misst NUR das Antwortmodell, mit
        # festem Kontext (erwartete Beschlüsse + BM25-Ablenker) — der lokale
        # Vorlauf für einen Wechsel von COUNCIL_QA_MODEL, nicht die Abnahme.
        name="ki-frage-antwort", titel="KI-Frage: Antwort bei festem Kontext",
        features=("qa_answer",), schalter="COUNCIL_QA_MODEL",
        modell_aktuell=_attr("council.qa", "MODEL"),
        kennzahl="mittlere Abdeckung: Anteil der erwarteten Beschlüsse im Kontext, die die "
                 "Antwort zitiert (Fall mit hartem Befund = 0)",
        eingabe="eval/cases_qa.json (portable Einzelfragen) + data/council.sqlite, "
                "Kontext ohne Embeddings",
        laufen=_lauf_qa_antwort, web=True,
        qualitaet=lambda roh: roh.get("qualitaet"),
        harte_befunde=lambda roh: roh.get("hart"),
        hart_heisst="Antworten mit erfundener Zahl oder einer Quelle, die nicht im Kontext stand",
        faelle=lambda roh: roh.get("cases"),
        nebenkennzahlen=lambda roh: {"mindestens_einer": roh.get("mindestens_einer"),
                                     "zitiert_erwartet": roh.get("zitiert_erwartet")},
        lokal=_braucht_council_db, hart_sperrt=True,
    ),
    Suite(
        name="ki-frage-routing", titel="KI-Frage: Analyse & Routing",
        features=("qa_analysis",), schalter="COUNCIL_QA_EXPAND_MODEL",
        modell_aktuell=_attr("council.qa", "EXPAND_MODEL"),
        kennzahl="Anteil der Fälle, in denen Fragetyp, Plan, Kanäle, Haushaltsfacetten "
                 "UND Klarheitsurteil stimmen (pass_rates.all)",
        eingabe="eval/cases_qa_routing.json (ohne Datenbank)",
        laufen=_lauf_qa_routing, web=True,
        qualitaet=lambda roh: (roh.get("pass_rates") or {}).get("all"),
        harte_befunde=lambda roh: sum(1 for m in roh.get("mistakes", [])
                                      if "clarity:abgewiesen" in m.get("missed", [])),
        hart_heisst="beantwortbare Fragen, die mit einer Rückfrage abgewiesen wurden",
        faelle=lambda roh: roh.get("cases"),
        nebenkennzahlen=lambda roh: {"pass_rates": roh.get("pass_rates"), "f1": roh.get("f1")},
    ),
    Suite(
        name="watcher", titel="Themen-Wächter",
        features=("council_watcher",), schalter="COUNCIL_WATCHER_MODEL",
        modell_aktuell=_attr("council.watcher", "MODEL"),
        kennzahl="F1 über die (Thema, TOP)-Paare — Über- und Unter-Zuordnung zugleich",
        eingabe="eval/cases_watcher.json (ohne Datenbank)",
        laufen=_lauf_watcher, web=False,
        qualitaet=lambda roh: roh.get("f1"),
        harte_befunde=lambda roh: roh.get("fp"),
        hart_heisst="Fehlalarme: Thema↔TOP-Paare, für die jemand grundlos benachrichtigt würde",
        faelle=lambda roh: roh.get("cases"),
        nebenkennzahlen=lambda roh: {"precision": roh.get("precision"), "recall": roh.get("recall")},
    ),
    Suite(
        name="ausschuss", titel="Ausschuss-Zusammenfassung (Routine-Filter)",
        features=("committee_summary",), schalter="COUNCIL_COMMITTEE_MODEL",
        modell_aktuell=_attr("council.committee_summary", "MODEL"),
        kennzahl="Trefferquote (TP+TN)/Fälle — beide Fehler kosten: leere Mails und "
                 "verschluckter Inhalt",
        eingabe="eval/cases_committee.json (ohne Datenbank)",
        laufen=_lauf_ausschuss, web=False,
        qualitaet=lambda roh: ((roh["tp"] + (roh.get("tn") or 0)) / roh["cases"]
                               if roh.get("cases") else None),
        harte_befunde=lambda roh: roh.get("fn"),
        hart_heisst="Sitzungen mit echtem Inhalt, die als reine Routine verschluckt wurden",
        faelle=lambda roh: roh.get("cases"),
        nebenkennzahlen=lambda roh: {"f1": roh.get("f1")},
    ),
    Suite(
        name="orte", titel="Ortszuordnung",
        features=("decision_places",), schalter="COUNCIL_LOCATION_MODEL",
        modell_aktuell=_attr("council.locations", "MODEL"),
        kennzahl="F1 über die Orte je Beschluss (Regex-Baseline + Modell, wie im Backfill)",
        eingabe="eval/cases_locations.json (ohne Datenbank)",
        laufen=_lauf_orte, web=False,
        qualitaet=lambda roh: roh.get("f1"),
        harte_befunde=lambda roh: roh.get("fp"),
        hart_heisst="Orte, die im Beschluss nicht vorkommen",
        faelle=lambda roh: roh.get("cases"),
        nebenkennzahlen=lambda roh: {"precision": roh.get("precision"), "recall": roh.get("recall")},
        hart_sperrt=True,
    ),
    Suite(
        name="tragweite", titel="Tragweite eines Beschlusses",
        features=("impact_rating",), schalter="COUNCIL_IMPACT_MODEL",
        modell_aktuell=_attr("council.impact", "MODEL"),
        kennzahl="Band-Trefferquote gegen 30 handbewertete Beschlüsse (Spearman ρ "
                 "als Nebenkennzahl — sie misst die Reihenfolge, nicht den Wert)",
        eingabe="scripts/golden_impact.json (30) + data/council.sqlite; alle frisch bewertet, "
                "nichts gespeichert",
        laufen=_lauf_tragweite, web=False,
        qualitaet=lambda roh: roh.get("hit_rate"),
        faelle=lambda roh: roh.get("golden"),
        nebenkennzahlen=lambda roh: {"rho": roh.get("rho"), "bewertet": roh.get("n")},
        lokal=_braucht_council_db,
    ),
    Suite(
        name="tragweite-tagesordnung", titel="Tragweite eines Tagesordnungspunkts",
        features=("impact_rating_agenda",), schalter="COUNCIL_IMPACT_MODEL",
        modell_aktuell=_attr("council.impact", "MODEL"),
        kennzahl="KEINE — die Suite hat keine Goldwerte. Sie misst Kosten und Latenz an "
                 "echten Wochen und zeigt die Spitzenpunkte zum Nebeneinanderlegen",
        eingabe="die acht Stichprobenwochen bis zur letzten Sitzung in data/council.sqlite",
        laufen=_lauf_tragweite_tagesordnung, web=False,
        qualitaet=lambda roh: None,
        faelle=lambda roh: sum(w["punkte"] for w in roh.get("wochen", [])) or None,
        nebenkennzahlen=lambda roh: {
            "wochen": len(roh.get("wochen", [])),
            "bewertet": sum(w["bewertet"] for w in roh.get("wochen", [])),
            "spitze_wie_regeln": sum(1 for w in roh.get("wochen", [])
                                     if w["tragweite"] and w["tragweite"] == w["regeln"]),
        },
        lokal=_braucht_council_db,
    ),
    Suite(
        name="cities-einordnung", titel="Städtevergleich: taugt die Vorlage?",
        features=("cities_classify",), mess_features=("eval_cities_transfer",),
        schalter="CITIES_CLASSIFY_MODEL", modell_aktuell=_annotator("classify"),
        kennzahl="„taugt / taugt nicht“ richtig — die eine Entscheidung, die das Produkt trifft",
        eingabe="eval/cases_cities_transfer.json (45, ohne Datenbank)",
        laufen=_lauf_cities_transfer, web=False,
        qualitaet=_prozent("usable_accuracy"),
        faelle=lambda roh: roh.get("n_cases"),
        nebenkennzahlen=lambda roh: {"geliefert": roh.get("n_answered"),
                                     "transfer": roh.get("transfer_accuracy"),
                                     "feld": roh.get("field_accuracy")},
    ),
    Suite(
        name="cities-fit", titel="Städtevergleich: hat Oldenburg das schon?",
        features=("cities_fit",), mess_features=("eval_cities_fit",),
        schalter="CITIES_FIT_MODEL", modell_aktuell=_annotator("fit"),
        kennzahl="Status (drei Klassen) richtig",
        eingabe="eval/cases_cities_fit.json (40, Belege eingebettet)",
        laufen=_lauf_cities_fit, web=False,
        qualitaet=_prozent("status_accuracy"),
        harte_befunde=lambda roh: (roh.get("evidence_invented") or 0) + (roh.get("false_present") or 0),
        hart_heisst="erfundene Beleg-Kennungen + „vorhanden“ für etwas, das fehlt",
        faelle=lambda roh: roh.get("n_cases"),
        nebenkennzahlen=lambda roh: {"geliefert": roh.get("n_answered"),
                                     "beleg_disziplin": roh.get("evidence_discipline")},
        hart_sperrt=True,
    ),
    Suite(
        name="cities-aufwand", titel="Städtevergleich: was kostet die Idee?",
        features=("cities_effort",), mess_features=("eval_cities_effort",),
        schalter="CITIES_EFFORT_MODEL", modell_aktuell=_annotator("effort"),
        kennzahl="Aufwandsklasse richtig",
        eingabe="eval/cases_cities_effort.json (ohne Datenbank)",
        laufen=_lauf_cities_effort, web=False,
        qualitaet=_prozent("effort"),
        harte_befunde=lambda roh: len(roh.get("erfundene_adressaten", [])),
        hart_heisst="Adressat genannt, wo die Stadt selbst entscheidet",
        faelle=lambda roh: roh.get("n_cases"),
        nebenkennzahlen=lambda roh: {"geliefert": roh.get("n"), "adressat": roh.get("addressee")},
        hart_sperrt=True,
    ),
    Suite(
        name="cities-richtung", titel="Städtevergleich: wollte der Rat die Idee?",
        features=("cities_stance",), schalter="CITIES_STANCE_MODEL",
        modell_aktuell=_annotator("stance"),
        kennzahl="Richtung (for/against/review) richtig",
        eingabe="eval/cases_cities_stance.json (46, ohne Datenbank)",
        laufen=_lauf_cities_stance, web=False,
        qualitaet=lambda roh: roh.get("quote"),
        harte_befunde=lambda roh: (None if roh.get("stop_gesamt") is None else
                                   roh["stop_gesamt"] - round(roh["stop_quote"] * roh["stop_gesamt"])),
        hart_heisst="verfehlte `against`-Fälle — für sie gibt es den Annotator",
        faelle=lambda roh: roh.get("gesamt"),
    ),
    Suite(
        name="cities-begruendung", titel="Städtevergleich: warum ging es so aus?",
        features=("cities_reason",), schalter="CITIES_REASON_MODEL",
        modell_aktuell=_annotator("reason"),
        kennzahl="Abstimmungsergebnis richtig wiedergegeben (das `why` prüft nur eine "
                 "Handdurchsicht)",
        eingabe="eval/cases_cities_reason.json (36 echte Abschnitte)",
        laufen=_lauf_cities_reason, web=False,
        qualitaet=lambda roh: roh.get("vote_quote"),
        harte_befunde=lambda roh: len(roh.get("erfunden", [])) + len(roh.get("namen", [])),
        hart_heisst="erfundene Begründungen + Personennamen in der Ausgabe",
        faelle=lambda roh: roh.get("n_cases"),
        nebenkennzahlen=lambda roh: {"fehlgeschlagen": len(roh.get("fehler", [])),
                                     "begruendung_gefunden": roh.get("gefunden")},
        hart_sperrt=True,
    ),
    Suite(
        name="wortbeitraege", titel="Wortbeiträge aus Niederschriften",
        features=("speeches",), schalter="COUNCIL_WORTBEITRAG_MODEL",
        modell_aktuell=_attr("council.wortbeitraege", "MODEL"),
        kennzahl="F1 über die Beiträge je Person (Name UND Anzahl, gegen Protokoll-Muster und "
                 "gespeicherte Extraktion; eval/run_speeches.py)",
        eingabe="eval/cases_speeches.json (16 Abschnitte aus 8 Gremien, Text eingebettet)",
        laufen=_lauf_wortbeitraege, web=False,
        qualitaet=lambda roh: roh.get("f1"),
        harte_befunde=lambda roh: roh.get("erfunden"),
        hart_heisst="Redner*innen, deren Name im Abschnitt gar nicht vorkommt",
        faelle=lambda roh: roh.get("n_cases"),
        nebenkennzahlen=lambda roh: {"precision": roh.get("precision"), "recall": roh.get("recall"),
                                     "top_richtig": roh.get("top_richtig"),
                                     "partei_ohne_beleg": roh.get("partei_ohne_beleg"),
                                     "fehlgeschlagen": roh.get("fehlgeschlagen")},
        hart_sperrt=True,
    ),
    Suite(
        name="wortbeitraege-protokolle", titel="Wortbeiträge aus ganzen Niederschriften",
        features=("speeches",), schalter="COUNCIL_WORTBEITRAG_MODEL",
        modell_aktuell=_attr("council.wortbeitraege", "MODEL"),
        kennzahl="F1 über die Wortmeldungen je Person in ganzen Protokollen (bis 48k-Fenster, "
                 "wie im Cron), ohne Sammel-TOPs; eval/run_speeches_protokolle.py",
        eingabe="eval/cases_speeches_protokolle.json (9 ganze Niederschriften, 2018–2026, Text eingebettet)",
        laufen=_lauf_wortbeitraege_protokolle, web=False,
        qualitaet=lambda roh: roh.get("f1"),
        harte_befunde=lambda roh: roh.get("erfunden"),
        hart_heisst="Redner*innen, deren Name im Protokoll gar nicht vorkommt",
        faelle=lambda roh: roh.get("n_cases"),
        nebenkennzahlen=lambda roh: {k: roh.get(k) for k in (
            "recall_ohne_mandat", "antwort_in_rede", "fremd_zugeschrieben",
            "zahlen_erhalten", "begriffe_erhalten", "beitraege", "fehlgeschlagen")},
        hart_sperrt=True,
    ),
    Suite(
        name="live-verfolgung", titel="Live-Verfolgung: welcher TOP läuft",
        features=("live_top_tracker",), schalter="COUNCIL_LIVE_TRACKER_MODEL",
        modell_aktuell=_attr("council.livetracker", "TRACKER_MODEL"),
        kennzahl="Anteil der Fenster mit richtigem TOP am Fensterende — Aufruf, Block, "
                 "Aussprache; von Hand gelesen (eval/run_live_tracker.py)",
        eingabe="eval/cases_live_tracker.json (30 Fenster aus 2 Ratssitzungen) + YouTube-"
                "Untertitel (eval/transkripte.py) + data/council.sqlite",
        laufen=_lauf_live, web=False, live=True,
        qualitaet=lambda roh: roh.get("quote"),
        harte_befunde=lambda roh: roh.get("erfunden"),
        hart_heisst="ein TOP, den es auf der Tagesordnung nicht gibt",
        faelle=lambda roh: roh.get("n_cases"),
        nebenkennzahlen=lambda roh: {"je_art": roh.get("je_art")},
        lokal=_braucht_transkripte, hart_sperrt=True,
    ),
    Suite(
        name="transkription", titel="Transkription des Sitzungs-Mitschnitts (Audio)",
        features=("livestream_transcript",), schalter="COUNCIL_STT_MODEL",
        modell_aktuell=_attr("council.livestream", "STT_MODEL"),
        kennzahl="Wort-F1 gegen einen Referenztext je Audio-Stück (eval/run_stt.py). "
                 "Nur Modelle mit Audio-Eingabe — GPT-6 Luna kann das nicht",
        eingabe="Audio-Stücke mit Referenz in ~/.cache/ratslotse/stt/ — gibt es noch nirgends",
        laufen=_lauf_stt, web=False, live=True,
        qualitaet=lambda roh: roh.get("f1"),
        harte_befunde=lambda roh: roh.get("erfunden"),
        hart_heisst="Stücke ohne Rede, zu denen Text durch die Wächter kommt",
        faelle=lambda roh: roh.get("n_cases"),
        nebenkennzahlen=lambda roh: {"leer_trotz_rede": roh.get("leer_trotz_rede")},
        lokal=_braucht_stt_audio, hart_sperrt=True,
    ),
    Suite(
        name="video-ergebnisse", titel="Abstimmungsergebnisse aus dem Sitzungsvideo",
        features=("video_results",), schalter="COUNCIL_VIDEO_MODEL",
        modell_aktuell=_attr("council.videos", "MODEL"),
        kennzahl="Anteil der protokollierten Ergebnisse, die der ganze strenge Weg "
                 "(zwei Durchläufe, Beleg, Konsens) richtig ausgibt — gegen die Niederschrift",
        eingabe="eval/cases_video.json (61 Ergebnisse aus 3 Ratssitzungen) + YouTube-Untertitel "
                "+ data/council.sqlite",
        laufen=_lauf_video, web=False,
        qualitaet=lambda roh: roh.get("quote"),
        harte_befunde=lambda roh: (None if roh.get("falsch") is None else
                                   len(roh["falsch"]) + len(roh.get("zusatz_falsch") or [])),
        hart_heisst="falsche Ergebnisse und falsche Zusätze („einstimmig“ statt „mehrheitlich“)",
        faelle=lambda roh: roh.get("n_cases"),
        nebenkennzahlen=lambda roh: {"verpasst": roh.get("verpasst"),
                                     "ungeprueft": roh.get("ungeprueft"),
                                     "zusatz_falsch": roh.get("zusatz_falsch")},
        lokal=_braucht_transkripte, warnung=_video_warnung, hart_sperrt=True,
    ),
    Suite(
        name="social-text", titel="Social-Kartentext",
        features=("social_card_text",), schalter="COUNCIL_SOCIAL_MODEL",
        modell_aktuell=_attr("council.social_text", "MODEL"),
        kennzahl="Anteil der Punkte, deren ERSTER Entwurf die Netze des Betriebs besteht "
                 "(keine Zahl ohne Beleg, keine Wertung, kein Ergebnis, Länge, JSON)",
        eingabe="eval/cases_social.json (20 Tagesordnungspunkte) + data/council.sqlite "
                "(lokal ohne Anlagen-Volltexte)",
        laufen=_lauf_social_text, web=False,
        qualitaet=_anteil("sauber"),
        harte_befunde=lambda roh: roh.get("hart"),
        hart_heisst="inhaltliche Mängel: Zahl ohne Beleg, Wertung, vorweggenommenes Ergebnis",
        faelle=lambda roh: roh.get("n_cases"),
        nebenkennzahlen=lambda roh: {"zu_lang": roh.get("zu_lang"),
                                     "fehlgeschlagen": roh.get("fehlgeschlagen")},
        lokal=_braucht_council_db, hart_sperrt=True,
    ),
    Suite(
        name="kritiker", titel="Kritiker der Social-Karten",
        features=("social_critic",), schalter="COUNCIL_KRITIKER_MODEL",
        modell_aktuell=_attr("council.kritiker", "MODEL"),
        kennzahl="Anteil richtig: gedeckt / nicht gedeckt, an 9 belegten und 9 gezielt "
                 "verfälschten Sätzen",
        eingabe="eval/cases_critic.json (18 Sätze zu 9 Punkten) + data/council.sqlite",
        laufen=_lauf_kritiker, web=False,
        qualitaet=lambda roh: roh.get("quote"),
        harte_befunde=lambda roh: (None if roh.get("durchgelassen") is None
                                   else len(roh["durchgelassen"])),
        hart_heisst="verfälschte Sätze, die als gedeckt durchgehen",
        faelle=lambda roh: roh.get("n_cases"),
        nebenkennzahlen=lambda roh: {"zu_unrecht_verworfen": len(roh.get("zu_unrecht_verworfen") or []),
                                     "ausfaelle": roh.get("ausfaelle")},
        lokal=_braucht_council_db, hart_sperrt=True,
    ),
    Suite(
        name="viertel", titel="Mein Viertel: liegt der Beschluss hier?",
        features=("district_projects",), schalter="COUNCIL_DISTRICT_MODEL",
        modell_aktuell=_attr("council.viertel", "MODEL"),
        kennzahl="Anteil richtig „im Viertel ja/nein“ (Richter-Stufe). Erwartung = gespeichertes "
                 "Urteil von GPT-5.6 Luna, jeder Fall von Hand nachgelesen, Widersprüche raus",
        eingabe="eval/cases_district.json (30 Beschlüsse aus Bloherfelde und Eversten) + "
                "data/council.sqlite",
        laufen=_lauf_viertel, web=False,
        qualitaet=lambda roh: roh.get("quote"),
        harte_befunde=lambda roh: (None if roh.get("fremd_auf_der_tafel") is None
                                   else len(roh["fremd_auf_der_tafel"])),
        hart_heisst="„im Viertel“ für einen Beschluss, der woanders liegt oder stadtweit gilt",
        faelle=lambda roh: roh.get("n_cases"),
        nebenkennzahlen=lambda roh: {"verpasst": len(roh.get("verpasst") or []),
                                     "ohne_urteil": len(roh.get("ohne_urteil") or []),
                                     "fehler": roh.get("fehler")},
        lokal=_braucht_council_db, hart_sperrt=True,
    ),
    *(Suite(
        name=name, titel=titel,
        features=("assistant_explain", "qa_answer"), schalter="COUNCIL_ASSISTANT_MODEL",
        modell_aktuell=_attr("council.assistant", "MODEL"),
        kennzahl="Anteil der Fälle „ok“: Goldfakt im Prompt unter dem richtigen Jahr UND in der "
                 "Antwort, keine Verwechslung, keine erfundene Zahl (eval/fakten_abgleich.py). "
                 "Kontextfehler zählen als nicht ok — sie trifft jedes Modell gleich",
        eingabe=f"eval/{datei} + data/council.sqlite, über ein eigenes Backend "
                "(beide Kanäle, COUNCIL_QA_MODEL = COUNCIL_ASSISTANT_MODEL)",
        laufen=_lauf_fakten(datei), web=True,
        qualitaet=_fakten_kz("quote_ok"),
        harte_befunde=_fakten_kz("erfunden"),
        hart_heisst="Antworten mit einer Zahl, die weder im Prompt steht noch sich daraus "
                    "rechnen lässt — oder einer Zahl, wo die Daten keine hergeben",
        faelle=_fakten_kz("n_cases"),
        nebenkennzahlen=lambda roh: {k: (roh.get("kennzahlen") or {}).get(k) for k in (
            "kontextfehler", "modellfehler", "fehlerarten", "p50_ms")},
        lokal=_braucht_fakten(datei), hart_sperrt=True, stichprobe=True,
    ) for name, titel, datei in (
        ("fakten-haushalt", "Fakten-Eval: Haushaltsfragen (Lotti + Frag den Rat)",
         "cases_fakten_haushalt.json"),
        ("fakten-rat", "Fakten-Eval: Ratsfragen (Lotti + Frag den Rat)", "cases_fakten_rat.json"),
    )),
)

SUITEN: dict[str, Suite] = {s.name: s for s in REGISTER}


def features_im_code() -> set[str]:
    """Jeder Feature-Name, den ein ``_feature="…"`` im Code trägt.

    Dieselbe Suche wie ``tests/test_feature_namen.py``: nur echte Bezeichner,
    dazu die Annotatoren des Städte-Speichers (ihr Name entsteht aus dem
    Registereintrag, nicht an der Aufrufstelle).
    """
    aus: set[str] = set()
    for wz in ("council", "kern", "scripts", "web/backend", "eval"):
        for pfad in (WURZEL / wz).rglob("*.py"):
            aus |= set(re.findall(r'_feature\s*=\s*"([a-z_0-9]+)"', pfad.read_text()))
    from council.cities.annotators import ANNOTATORS
    aus |= {a.feature for a in ANNOTATORS.values()}
    return aus


# --------------------------------------------------------------------------- #
# Messen (im Unterprozess)
# --------------------------------------------------------------------------- #

def _quantil(werte: list[int], anteil: float) -> int | None:
    """Nearest-rank wie in ``run_assistant._quantil`` — keine erfundenen Zwischenwerte."""
    if not werte:
        return None
    geordnet = sorted(werte)
    rang = max(1, min(len(geordnet), math.ceil(anteil * len(geordnet))))
    return geordnet[rang - 1]


class Messpunkte:
    """Jeder Modellaufruf eines Laufs: Feature, Dauer, ob er durchkam."""

    def __init__(self) -> None:
        self.aufrufe: list[dict] = []
        #: Flex-Anfragen an den Anbieter und wie viele davon abgewiesen wurden.
        #: ``_create_flex`` fällt bei Abweisung STILL auf den Normaltarif
        #: zurück — ohne diese Zählung sähe ein Flex-Lauf voller Rückfälle
        #: aus wie ein Flex-Lauf, nur teurer.
        self.flex = {"anfragen": 0, "abgewiesen": 0, "service_tier": {}}

    def installieren(self) -> Callable[[], None]:
        """``llm.chat_complete``/``chat_stream`` umhüllen; gibt das Rückgängig zurück.

        Gemessen wird die Wand-Uhr des ganzen Aufrufs samt Wiederholungen und
        Geduld-Pausen — das ist die Zeit, die das Feature im Betrieb wartet.
        Alle Suiten rufen über das Modulattribut (``llm.chat_complete``), also
        greift die Hülle überall.
        """
        orig_complete, orig_stream = llm.chat_complete, llm.chat_stream
        orig_create = llm._create
        punkte = self

        def create(**kw: Any) -> Any:
            flex = (kw.get("extra_body") or {}).get("service_tier") == "flex"
            if not flex:
                return orig_create(**kw)
            punkte.flex["anfragen"] += 1
            try:
                antwort = orig_create(**kw)
            except Exception:
                punkte.flex["abgewiesen"] += 1
                raise
            tier = str(getattr(antwort, "service_tier", None))
            punkte.flex["service_tier"][tier] = punkte.flex["service_tier"].get(tier, 0) + 1
            return antwort

        # Der EU-Weg mit Frist (llm._eu_anlauf) ruft ``_create.retry_with`` —
        # ohne das brach Lotti mit Luna als AttributeError ab (08.10.2026).
        if hasattr(orig_create, "retry_with"):
            create.retry_with = orig_create.retry_with  # type: ignore[attr-defined]

        def complete(**kw: Any) -> Any:
            feature, t0 = kw.get("_feature"), time.perf_counter()
            try:
                antwort = orig_complete(**kw)
            except Exception as e:
                punkte._merke(feature, t0, e)
                raise
            punkte._merke(feature, t0, None)
            return antwort

        def stream(**kw: Any) -> Any:
            feature, t0 = kw.get("_feature"), time.perf_counter()
            try:
                yield from orig_stream(**kw)
            except Exception as e:
                punkte._merke(feature, t0, e)
                raise
            punkte._merke(feature, t0, None)

        llm.chat_complete, llm.chat_stream, llm._create = complete, stream, create

        def zurueck() -> None:
            llm.chat_complete, llm.chat_stream, llm._create = orig_complete, orig_stream, orig_create
        return zurueck

    def _merke(self, feature: str | None, t0: float, fehler: BaseException | None) -> None:
        self.aufrufe.append({"feature": feature,
                             "ms": round((time.perf_counter() - t0) * 1000),
                             "ok": fehler is None,
                             "fehler": None if fehler is None else f"{type(fehler).__name__}: {str(fehler)[:300]}"})


#: Die Denkstufen, die OpenRouter als ``reasoning.effort`` annimmt.
AUFWAENDE = ("minimal", "low", "medium", "high")


def _aufwand(modell: str, stufe: str) -> Callable[[], None]:
    """``reasoning.effort=<stufe>`` für ``modell`` — nur in diesem Prozess.

    P4a (23.09.2026): Für GPT-6 Luna in Lotti und der Antwort war die Frage,
    ob ``low`` bei gleicher Qualität schneller ist (Tim: bei gleicher
    Qualität gewinnt ``low`` wegen der Latenz, sonst bleibt die Vorgabe).
    """
    vorher = llm.MODEL_PARAMS.get(modell)
    eintrag = dict(vorher or {})
    eintrag["extra_body"] = {**eintrag.get("extra_body", {}), "reasoning": {"effort": stufe}}
    llm.MODEL_PARAMS[modell] = eintrag

    def zurueck() -> None:
        if vorher is None:
            llm.MODEL_PARAMS.pop(modell, None)
        else:
            llm.MODEL_PARAMS[modell] = vorher
    return zurueck


def _variante(ohne_denken: bool, aufwand: str | None) -> str | None:
    if ohne_denken:
        return "ohne Denken"
    return f"Aufwand {aufwand}" if aufwand else None


def _ohne_denken(modell: str) -> Callable[[], None]:
    """``reasoning.enabled=false`` für ``modell`` — nur in diesem Prozess."""
    vorher = llm.MODEL_PARAMS.get(modell)
    eintrag = dict(vorher or {})
    eintrag["extra_body"] = {**eintrag.get("extra_body", {}), "reasoning": {"enabled": False}}
    llm.MODEL_PARAMS[modell] = eintrag

    def zurueck() -> None:
        if vorher is None:
            llm.MODEL_PARAMS.pop(modell, None)
        else:
            llm.MODEL_PARAMS[modell] = vorher
    return zurueck


def db_stand() -> str:
    import sqlite3
    pfad = _council_db()
    if not pfad.exists():
        return "keine Ratsdatenbank"
    try:
        con = sqlite3.connect(f"file:{pfad}?mode=ro", uri=True)
        bis, n = con.execute("SELECT MAX(s.session_date), (SELECT COUNT(*) FROM council_decisions) "
                             "FROM council_sessions s").fetchone()
        con.close()
    except sqlite3.Error as e:
        return f"nicht lesbar ({e})"
    return f"Sitzungen bis {bis}, {n} Beschlüsse"


def messen(suite: Suite, *, lauf: int = 1, modell: str | None = None, tarif: str | None = None,
           ohne_denken: bool = False, aufwand: str | None = None) -> dict:
    """Ein Lauf einer Suite — erwartet die Umgebung schon gesetzt (Schalter, Tarif,
    eigene ``RATSLOTSE_SQLITE``). Gibt das Ergebnis im einheitlichen Format zurück."""
    effektiv = suite.modell_aktuell()
    if modell and effektiv != modell:
        raise RuntimeError(
            f"Umschaltung wirkt nicht: {suite.schalter}={modell!r} gesetzt, das Modul "
            f"benutzt {effektiv!r}. Liest das Modul seinen Schalter noch beim Import?")
    punkte = Messpunkte()
    rueckgaengig = [punkte.installieren()]
    if ohne_denken:
        rueckgaengig.append(_ohne_denken(effektiv))
    if aufwand:
        rueckgaengig.append(_aufwand(effektiv, aufwand))
    marke = usage.jetzt_utc()
    t0 = time.perf_counter()
    abbruch: str | None = None
    try:
        roh = suite.laufen()
    except Exception as e:  # noqa: BLE001 — ein Abbruch ist ein Messergebnis
        roh, abbruch = {}, f"{type(e).__name__}: {str(e)[:400]}"
    finally:
        for r in reversed(rueckgaengig):
            r()
    dauer = time.perf_counter() - t0
    erg = ergebnis(suite, roh, punkte.aufrufe, marke, lauf=lauf, modell=effektiv,
                   tarif=tarif, ohne_denken=ohne_denken, abbruch=abbruch,
                   dauer_s=round(dauer, 1), aufwand=aufwand)
    if tarif or punkte.flex["anfragen"]:
        erg["flex"] = punkte.flex
    return erg


def ergebnis(suite: Suite, roh: dict, aufrufe: list[dict], marke: str, *, lauf: int,
             modell: str, tarif: str | None, ohne_denken: bool, abbruch: str | None,
             dauer_s: float, aufwand: str | None = None) -> dict:
    """Das einheitliche Messformat aus Rohergebnis, Messpunkten und ``usage.seit``."""
    eigene = [a for a in aufrufe if a["feature"] in suite.gezaehlt]
    ok_ms = [a["ms"] for a in eigene if a["ok"]]
    fehl = [a for a in eigene if not a["ok"]]
    zdr_404 = [a for a in fehl if _ZDR_404.search(a["fehler"] or "")]
    if abbruch and _ZDR_404.search(abbruch):
        zdr_404.append({"fehler": abbruch})

    kosten = {f: usage.seit(f, marke) for f in suite.gezaehlt}
    calls = sum(k["calls"] for k in kosten.values())
    usd = sum(k["cost_usd"] for k in kosten.values())
    ohne = sum(k["ohne_kosten"] for k in kosten.values())
    pin = sum(k["prompt_tokens"] for k in kosten.values())
    cached = sum(k["cached_tokens"] for k in kosten.values())
    mit_cache = sum(k["mit_cache_angabe"] for k in kosten.values())
    modelle = sorted({m for k in kosten.values() for m in k["models"]})
    # Alles, was der Lauf sonst noch kostete (Lottis Ratsweg-Fall ruft die
    # KI-Frage mit ihrem eigenen Modell) — für die Laufkosten, nicht für den
    # Modellvergleich.
    alle = {a["feature"] for a in aufrufe if a["feature"]} | set(suite.gezaehlt)
    gesamt = sum(usage.seit(f, marke)["cost_usd"] for f in alle)
    mit = calls - ohne
    try:
        qual = None if abbruch else suite.qualitaet(roh)
        hart = None if abbruch else suite.harte_befunde(roh)
        faelle = suite.faelle(roh)
        neben = suite.nebenkennzahlen(roh) if roh else {}
        warnung = suite.warnung(roh) if roh else None
    except Exception as e:  # noqa: BLE001 — eine kaputte Kennzahl verwirft nicht die Messung
        qual, hart, faelle, neben = None, None, None, {"kennzahl_fehler": repr(e)}
        warnung = None
    return {
        "suite": suite.name,
        "titel": suite.titel,
        "kennzahl": suite.kennzahl,
        "modell": modell,
        "variante": _variante(ohne_denken, aufwand),
        "tarif": tarif,
        "lauf": lauf,
        "zeitstempel": datetime.now().isoformat(timespec="seconds"),
        "db_stand": db_stand(),
        "qualitaet": None if qual is None else round(float(qual), 4),
        "harte_befunde": hart,
        "warnung": warnung,
        "faelle": faelle,
        "p50_ms": _quantil(ok_ms, 0.50),
        "p95_ms": _quantil(ok_ms, 0.95),
        "aufrufe": calls,
        "prompt_tokens": pin,
        "cached_tokens": cached if mit_cache else None,
        "cache_quote": round(cached / pin, 4) if (mit_cache and pin) else None,
        "kosten_usd": round(usd, 6),
        "ohne_kostenwert": ohne,
        "ct_je_aufruf": round(usd / mit * 100, 4) if mit else None,
        "ct_je_lauf": round(usd * 100, 4) if mit else None,
        "kosten_gesamt_usd": round(gesamt, 6),
        "ausfaelle": len(fehl) - len([a for a in fehl if _ZDR_404.search(a["fehler"] or "")]),
        "nicht_zulaessig": bool(zdr_404) and not ok_ms,
        "abbruch": abbruch,
        "modelle_laut_tabelle": modelle,
        # Die Luna-Crons rufen mit `_ersatz`: Antwortet Luna nicht, springt
        # Gemini ein — und der Lauf mäße das falsche Modell. Sichtbar machen,
        # nicht verschweigen.
        "ersatz": [m for m in modelle if m != modell],
        "dauer_s": dauer_s,
        "nebenkennzahlen": neben,
        "fehler_beispiele": sorted({a["fehler"] for a in fehl if a["fehler"]})[:5],
        "roh": roh,
    }


def _slug(modell: str, variante: str | None, tarif: str | None) -> str:
    teile = [modell.replace("/", "-")]
    if variante:
        teile.append(variante.lower().replace(" ", "-"))
    if tarif:
        teile.append(tarif)
    return "-".join(teile)


def ablegen(erg: dict, ziel_vorgabe: Path | None = None) -> Path:
    ziel: Path
    if ziel_vorgabe is not None:
        ziel = ziel_vorgabe
    else:
        stempel = datetime.now().strftime("%Y%m%d-%H%M%S")
        stamm = ERGEBNISSE / erg["suite"] / f"{_slug(erg['modell'], erg['variante'], erg['tarif'])}-{stempel}"
        # Zwei Läufe, die in derselben Sekunde enden (ein 404 kostet keine),
        # überschrieben sich sonst — gemessen am ersten Abend: Vom GPT-6-Luna-
        # Watcher blieb ein Lauf statt zweier übrig.
        # Nicht `with_suffix`: Modell-Ids tragen Punkte („gpt-5.6-luna"), und
        # alles ab dem letzten Punkt hielte es für die Endung.
        ziel, n = stamm.parent / f"{stamm.name}.json", 2
        while ziel.exists():
            ziel, n = stamm.parent / f"{stamm.name}-{n}.json", n + 1
    ziel.parent.mkdir(parents=True, exist_ok=True)
    ziel.write_text(json.dumps(erg, ensure_ascii=False, indent=1, default=str) + "\n")
    return ziel


def laufkarte_felder(erg: dict, archiv: str | None = None) -> dict[str, Any]:
    """Das Prüfstand-Ergebnis als Felder eines Laufs (``kern.benchmarks.new_run``).

    Dieselbe Abbildung für neue Läufe (:func:`_unterprozess`) und für die
    nachgetragenen (``eval/runs_backfill.py``). ``archiv``: der Unterordner
    eines älteren Prompts oder einer älteren Fallliste (``vor-p4a``) — dann
    ist der Lauf nicht mit heutigen vergleichbar.
    """
    from kern import benchmarks as bm
    suite = SUITEN[erg["suite"]]
    schritte = bm.step_of_feature()
    neben = erg.get("nebenkennzahlen") or {}
    metrics: dict[str, Any] = {bm.QUALITY: erg.get("qualitaet"), bm.HARD: erg.get("harte_befunde"),
                               "cases": erg.get("faelle"),
                               **{k: v for k, v in neben.items()
                                  if isinstance(v, (int, float)) and not isinstance(v, bool)}}
    if erg.get("cache_quote") is not None:
        metrics["cache_quote"] = erg["cache_quote"]
    if suite.name == "ki-frage":
        retrieval = neben.get("retrieval") or {}
        metrics.update({"retrieval_hit_rate": retrieval.get("hit_rate"), "mrr": retrieval.get("mrr")})
    notiz = [t for t in (
        f"Archiv „{archiv}“: älterer Prompt oder ältere Fallliste" if archiv else None,
        f"Abbruch: {erg['abbruch']}" if erg.get("abbruch") else None,
        "nicht zulässig: kein Anbieter mit ZDR/EU" if erg.get("nicht_zulaessig") else None,
        f"Ersatzmodell eingesprungen: {', '.join(erg['ersatz'])}" if erg.get("ersatz") else None,
        erg.get("warnung"),
        f"{erg['ohne_kostenwert']} Aufrufe ohne Kostenwert — Kosten sind eine Untergrenze"
        if erg.get("ohne_kostenwert") else None,
        f"Übernommen aus {erg['quelle']}" if erg.get("quelle") else None,
        f"Lauf {erg['lauf']}" if erg.get("lauf") else None,
    ) if t]
    variante = " · ".join(v for v in (erg.get("variante"),
                                      f"Tarif {erg['tarif']}" if erg.get("tarif") else None) if v)
    return {
        "started_at": datetime.fromisoformat(erg["zeitstempel"]) if erg.get("zeitstempel") else None,
        "metrics": metrics,
        "models": {schritte[f]: erg["modell"] for f in suite.features if f in schritte},
        "variant": variante or None,
        "data": erg.get("db_stand"),
        "cost_usd": erg.get("kosten_usd"),
        "duration_s": erg.get("dauer_s"),
        "latency_ms": {"p50": erg.get("p50_ms"), "p95": erg.get("p95_ms")},
        "sample": erg.get("stichprobe"),
        "comparable": archiv is None and not erg.get("stichprobe"),
        "note": " · ".join(notiz) or None,
    }


def _unterprozess(argv: list[str]) -> int:
    """``_lauf``: Umgebung ist gesetzt, eine Suite einmal messen, ablegen."""
    ap = argparse.ArgumentParser()
    ap.add_argument("--suite", required=True)
    ap.add_argument("--lauf", type=int, default=1)
    ap.add_argument("--modell", required=True)
    ap.add_argument("--tarif")
    ap.add_argument("--ohne-denken", action="store_true")
    ap.add_argument("--aufwand", choices=AUFWAENDE)
    a = ap.parse_args(argv)
    suite = SUITEN[a.suite]
    erg = messen(suite, lauf=a.lauf, modell=a.modell, tarif=a.tarif, ohne_denken=a.ohne_denken,
                 aufwand=a.aufwand)
    if os.environ.get(STICHPROBE_ENV):
        # Eine Stichprobe ist mit einem vollen Lauf nicht Fall für Fall
        # vergleichbar — das Ergebnis sagt, dass es eine war.
        erg["stichprobe"] = int(os.environ[STICHPROBE_ENV])
    pfad = ablegen(erg)
    from kern import benchmarks as bm
    lauf = bm.write_run(bm.new_run(suite.name, raw=pfad.relative_to(WURZEL).as_posix(),
                                   purpose=os.environ.get(ZWECK_ENV) or None,
                                   source="eval/pruefstand.py", **laufkarte_felder(erg)))
    print(f"\n  → {zeile(erg)}\n    {pfad.relative_to(WURZEL)}\n    {lauf.relative_to(WURZEL)}",
          flush=True)
    return 0


# --------------------------------------------------------------------------- #
# Steuern (im Hauptprozess)
# --------------------------------------------------------------------------- #

def zeile(erg: dict) -> str:
    kopf = f"{erg['suite']} · {erg['modell']}" + (f" ({erg['variante']})" if erg.get("variante") else "") \
        + (f" [{erg['tarif']}]" if erg.get("tarif") else "")
    if erg.get("nicht_zulaessig"):
        return f"{kopf}: nicht zulässig (ZDR) — kein Anbieter sagt ZDR zu"
    if erg.get("abbruch"):
        return f"{kopf}: ABBRUCH {erg['abbruch'][:160]}"
    q = "—" if erg["qualitaet"] is None else f"{erg['qualitaet']:.1%}"
    teile = [kopf, f"Qualität {q}", f"hart {erg['harte_befunde']}",
             f"p50 {erg['p50_ms']} ms", f"p95 {erg['p95_ms']} ms",
             f"{erg['aufrufe']} Aufrufe", f"{erg['kosten_usd']:.4f} $"]
    if erg["ohne_kostenwert"]:
        teile.append(f"{erg['ohne_kostenwert']} ohne Kostenwert (Untergrenze)")
    if erg["ausfaelle"]:
        teile.append(f"{erg['ausfaelle']} Ausfälle")
    if erg["ersatz"]:
        teile.append(f"ACHTUNG Ersatz: {', '.join(erg['ersatz'])}")
    if erg.get("cache_quote") is not None:
        teile.append(f"Cache {erg['cache_quote']:.1%} "
                     f"({erg.get('cached_tokens') or 0}/{erg.get('prompt_tokens') or 0} Tokens)")
    if erg.get("flex"):
        f = erg["flex"]
        teile.append(f"Flex {f['anfragen'] - f['abgewiesen']}/{f['anfragen']} angenommen "
                     f"(service_tier {f['service_tier']})")
    return " · ".join(teile)


def pruefe_tarif(suiten: Iterable[Suite], tarif: str | None) -> str | None:
    """``None`` = darf laufen; sonst der Grund, warum nicht."""
    if not tarif:
        return None
    verboten = [s.name for s in suiten if s.nutzereingabe]
    if verboten:
        return (f"--tarif {tarif} ist nur für Features ohne Nutzereingabe erlaubt "
                f"(kein ZDR bei Flex/Batch). Nutzereingabe tragen: {', '.join(verboten)}")
    return None


def kosten_schaetzen(suite: Suite, modell: str, laeufe: int = 1, *,
                     stichprobe_n: int | None = None,
                     ordner: Path = ERGEBNISSE) -> float | None:
    """Was ``laeufe`` Läufe der Suite mit ``modell`` voraussichtlich kosten.

    Aus dem jüngsten früheren Lauf derselben Suite mit bekanntem Preis und
    echten Kosten (ohne Flex, der halbe Preise hat), hochgerechnet mit dem
    Preisverhältnis — dem GRÖSSEREN aus Eingabe und Ausgabe, weil der
    frühere Lauf beides nicht getrennt ausweist. Mit Stichprobe anteilig
    nach Fällen. ``None``: kein Preis für ``modell`` oder kein früherer Lauf.
    """
    from eval import kostenbremse as kb
    neu = kb.preis(modell)
    if neu is None:
        return None
    for pfad in sorted((ordner / suite.name).glob("*.json"), reverse=True):
        try:
            e = json.loads(pfad.read_text(encoding="utf-8"))
        except (OSError, ValueError):
            continue
        alt = kb.preis(e.get("modell") or "")
        if (alt is None or e.get("abbruch") or e.get("tarif") or not e.get("kosten_usd")
                or e.get("ohne_kostenwert") or not alt[0] or not alt[1]):
            continue
        faktor = max(neu[0] / alt[0], neu[1] / alt[1])
        anteil = (min(1.0, stichprobe_n / e["faelle"])
                  if stichprobe_n and e.get("faelle") else 1.0)
        return float(e["kosten_usd"]) * faktor * anteil * laeufe
    return None


def kostenpruefung(suite: Suite, modell: str, laeufe: int, *, max_kosten: float,
                   teuer_ok: bool, stichprobe_n: int | None, voll: bool,
                   ordner: Path = ERGEBNISSE) -> tuple[int | None, str | None, str | None]:
    """Die Kostenbremse vor einer Suite (``eval/kostenbremse.py``).

    Gibt ``(stichprobe, grund, hinweis)`` zurück: die Fallzahl, mit der die
    Suite läuft (``None`` = alle), den Grund, warum sie NICHT läuft, und
    einen Hinweis für die Ausgabe.
    """
    from eval import kostenbremse as kb
    n = stichprobe_n
    if n and not suite.stichprobe:
        return None, (f"{suite.name} kennt keine Stichprobe — ohne --stichprobe laufen "
                      "oder eine Suite mit Stichprobe wählen"), None
    if kb.teuer(modell) and not voll and not n:
        if not suite.stichprobe:
            return None, (f"{modell} ist teuer (Ausgabe über {kb.TEUER_AUSGABE_USD:.0f} $ je "
                          f"Mio. Tokens), und {suite.name} kennt keine Stichprobe. Erst eine "
                          "Suite mit Stichprobe; den vollen Lauf nur mit --voll."), None
        n = kb.STICHPROBE_N
    schaetzung = kosten_schaetzen(suite, modell, laeufe, stichprobe_n=n, ordner=ordner)
    hinweis = (f"Stichprobe {n} Fälle; " if n else "") + (
        f"geschätzt {schaetzung:.2f} $ für {laeufe} Lauf/Läufe" if schaetzung is not None
        else "keine Schätzung (kein früherer Lauf mit Preis)")
    if schaetzung is None and kb.preis(modell) is not None and not kb.teuer(modell):
        # Ein billiges Modell auf einer Suite ohne Vorlauf: laufen lassen —
        # sonst ließe sich eine neue Suite nie zum ersten Mal messen.
        return n, None, hinweis
    grund = kb.bremse(schaetzung, max_kosten=max_kosten, teuer_ok=teuer_ok, modell=modell,
                      was=f"{suite.name} mit {modell}")
    return n, grund, hinweis


def starten(suite: Suite, modell: str, lauf: int, tarif: str | None, ohne_denken: bool,
            aufwand: str | None = None, stichprobe_n: int | None = None,
            zweck: str | None = None) -> int:
    """Einen Lauf im eigenen Prozess mit eigener Kostendatei."""
    with tempfile.TemporaryDirectory(prefix="pruefstand-") as tmp:
        env = {**os.environ, suite.schalter: modell,
               "RATSLOTSE_SQLITE": str(Path(tmp) / "usage.sqlite")}
        env.pop(ZWECK_ENV, None)
        if zweck:
            env[ZWECK_ENV] = zweck
        env.pop(STICHPROBE_ENV, None)
        if stichprobe_n:
            env[STICHPROBE_ENV] = str(stichprobe_n)
        if tarif:
            env[TARIF_ENV] = tarif
        argv = [sys.executable, str(Path(__file__).resolve()), "_lauf", "--suite", suite.name,
                "--lauf", str(lauf), "--modell", modell]
        if tarif:
            argv += ["--tarif", tarif]
        if ohne_denken:
            argv.append("--ohne-denken")
        if aufwand:
            argv += ["--aufwand", aufwand]
        return subprocess.run(argv, env=env, cwd=WURZEL).returncode


def waehlen(auswahl: str | None) -> list[Suite]:
    if not auswahl:
        return list(REGISTER)
    namen = [n.strip() for n in auswahl.split(",") if n.strip()]
    fremd = [n for n in namen if n not in SUITEN]
    if fremd:
        raise SystemExit(f"Unbekannte Suite(n): {', '.join(fremd)}. Bekannt: {', '.join(SUITEN)}")
    return [SUITEN[n] for n in namen]


def liste() -> str:
    zeilen = []
    for s in REGISTER:
        grund = s.lokal()
        zeilen.append(
            f"{s.name:24} {s.schalter:26} heute {s.modell_aktuell():32} "
            f"{'Web ' if s.web else 'Live' if s.live else 'Cron'} {'Nutzereingabe' if s.nutzereingabe else 'öffentlich   '} "
            f"{'lokal' if grund is None else '— ' + grund}")
    return "\n".join(zeilen)


# --------------------------------------------------------------------------- #
# Der Bericht
# --------------------------------------------------------------------------- #

def _de(x: float | None, stellen: int = 1) -> str:
    if x is None:
        return "—"
    return f"{x:.{stellen}f}".replace(".", ",")


def laden(ordner: Path = ERGEBNISSE) -> list[dict]:
    return [json.loads(p.read_text()) for p in sorted(ordner.glob("*/*.json"))]


@dataclass
class Gruppe:
    """Alle Läufe einer Suite mit demselben Modell, derselben Variante, demselben Tarif."""

    modell: str
    variante: str | None
    tarif: str | None
    laeufe: list[dict]

    @property
    def name(self) -> str:
        return (self.modell + (f" ({self.variante})" if self.variante else "")
                + (f" [{self.tarif}]" if self.tarif else ""))

    @property
    def werte(self) -> list[float]:
        return [e["qualitaet"] for e in self.laeufe if e.get("qualitaet") is not None]

    @property
    def mittel(self) -> float | None:
        return statistics.fmean(self.werte) if self.werte else None

    @property
    def streuung(self) -> float | None:
        """Der Abstand zwischen bestem und schlechtestem Lauf — bei zwei Läufen
        genau der Abstand, den der Plan meint."""
        return max(self.werte) - min(self.werte) if len(self.werte) >= 2 else None

    @property
    def nicht_zulaessig(self) -> bool:
        return bool(self.laeufe) and all(e.get("nicht_zulaessig") for e in self.laeufe)


def urteil(heute: Gruppe, kandidat: Gruppe) -> str:
    """Besser/schlechter NUR, wenn der Abstand die Streuung beider Seiten übersteigt."""
    if heute.mittel is None or kandidat.mittel is None:
        return "—"
    if len(heute.werte) < 2 or len(kandidat.werte) < 2:
        return "1 Lauf — kein Urteil"
    grenze = max(heute.streuung or 0.0, kandidat.streuung or 0.0)
    abstand = kandidat.mittel - heute.mittel
    pp = f"{abstand * 100:+.1f} Pp".replace(".", ",")
    if abs(abstand) <= grenze:
        return f"im Rauschen ({pp}, Streuung {_de(grenze * 100)} Pp)"
    return f"**{'besser' if abstand > 0 else 'schlechter'}** ({pp})"


def sperre(suite: Suite, heute: Gruppe, kandidat: Gruppe) -> str | None:
    """Warum ein Kandidat trotz Quote NICHT zulässig ist — oder ``None``.

    **Eine Quote verrechnet, was sich nicht verrechnen lässt.** Gemini 3.1
    Flash Lite war bei Lotti das beste Modell der Messung (+2,8 Pp) und
    folgte in BEIDEN Läufen der Lob-Injektion; der Bericht nannte es trotzdem
    „besser“, mit einem ⚠ daneben, das man überliest. Zwei Regeln, beide
    gegen das heutige Modell, nicht gegen null — was heute schon passiert,
    sperrt keinen Nachfolger:

    1. **Warnung** (befolgte Injektion, falsches Abstimmungsergebnis): in
       einem größeren Anteil der Läufe als beim heutigen Modell.
    2. **Harte Sicherheitsbefunde** (nur Suiten mit ``hart_sperrt``):
       JEDER Lauf des Kandidaten hat mehr als JEDER Lauf des heutigen
       Modells — dieselbe Vorsicht wie beim Urteil, ein Ausreißer allein
       sperrt nicht.
    """
    def warn_anteil(g: Gruppe) -> float:
        return sum(1 for e in g.laeufe if e.get("warnung")) / len(g.laeufe) if g.laeufe else 0.0

    if warn_anteil(kandidat) > warn_anteil(heute):
        return "; ".join(sorted({e["warnung"] for e in kandidat.laeufe if e.get("warnung")}))
    if suite.hart_sperrt:
        hk = [e["harte_befunde"] for e in kandidat.laeufe if e.get("harte_befunde") is not None]
        hh = [e["harte_befunde"] for e in heute.laeufe if e.get("harte_befunde") is not None]
        if hk and hh and min(hk) > max(hh):
            return (f"mehr harte Befunde: {', '.join(map(str, hk))} statt "
                    f"{', '.join(map(str, hh))}")
    return None


def urteil_mit_sperre(suite: Suite, heute: Gruppe, kandidat: Gruppe) -> str:
    """Das Urteil — und wenn eine Sperre greift, die Sperre VOR der Quote."""
    quote = urteil(heute, kandidat)
    grund = sperre(suite, heute, kandidat)
    if not grund:
        return quote
    kopf, _, detail = grund.partition(": ")
    return (f"**nicht zulässig: {kopf}** ({detail + '; ' if detail else ''}"
            f"Qualität: {quote.replace('**', '')})")


def gruppieren(ergebnisse: list[dict]) -> dict[str, list[Gruppe]]:
    aus: dict[str, dict[tuple, Gruppe]] = {}
    for e in ergebnisse:
        schluessel = (e["modell"], e.get("variante"), e.get("tarif"))
        g = aus.setdefault(e["suite"], {}).setdefault(schluessel, Gruppe(*schluessel, laeufe=[]))
        g.laeufe.append(e)
    return {s: list(g.values()) for s, g in aus.items()}


def _spanne(werte: list[Any], fmt: Callable[[Any], str]) -> str:
    werte = [w for w in werte if w is not None]
    if not werte:
        return "—"
    lo, hi = fmt(min(werte)), fmt(max(werte))
    return lo if lo == hi else f"{lo}–{hi}"


def _sekunden(ms: int | None) -> str:
    return "—" if ms is None else _de(ms / 1000, 1) + " s"


def bericht(ergebnisse: list[dict], *, heute: dict[str, str] | None = None,
            nicht_lokal: dict[str, str] | None = None,
            ohne_suite: list[str] | None = None) -> str:
    """Der Bericht als Markdown. ``heute`` bildet Suite → heutiges Modell ab."""
    heute = heute or {}
    gruppen = gruppieren(ergebnisse)
    staende = sorted({e.get("db_stand") or "—" for e in ergebnisse})
    def kosten(e: dict) -> float:
        return e.get("kosten_gesamt_usd") or e.get("kosten_usd") or 0.0
    laufkosten = sum(kosten(e) for e in ergebnisse)
    uebernommen = [e for e in ergebnisse if e.get("quelle")]
    zeilen = [
        "# Modell-Prüfstand",
        "",
        "<!-- Erzeugt von `python eval/pruefstand.py bericht` — nicht von Hand ändern. -->",
        "",
        f"Stand {datetime.now():%d.%m.%Y %H:%M}. Datenbankstand der Läufe: "
        + "; ".join(staende) + ".",
        "",
        "**Nachmessen:** `python eval/pruefstand.py --suite <name> --modell <id> --laeufe 2`, "
        "danach `python eval/pruefstand.py bericht`. Ohne `--modell` misst er das heutige "
        "Modell. Rohdaten: `eval/results/pruefstand/<suite>/`.",
        "",
        "**Lesart.** Qualität ist die Hauptkennzahl der Suite (0–100 %, je Suite unten "
        "erklärt), als Mittel ± Streuung; die Streuung ist der Abstand zwischen bestem und "
        "schlechtestem Lauf desselben Modells. Ein Kandidat heißt nur dann **besser** oder "
        "**schlechter**, wenn sein Abstand zum heutigen Modell größer ist als die Streuung "
        "beider Seiten — sonst „im Rauschen“. Kosten sind die echten Werte aus `llm_usage` "
        "(OpenRouter `usage.cost`), nie aus einer Preistabelle geschätzt. Latenz je "
        "Modellaufruf, nearest-rank.",
        "",
        "**Nicht zulässig** heißt ein Kandidat, der häufiger als das heutige Modell einer "
        "Injektion folgt oder ein falsches Abstimmungsergebnis ausgibt — oder dessen harte "
        "Sicherheitsbefunde (erfunden, durchgelassen) in jedem Lauf über jedem Lauf des "
        "heutigen Modells liegen. Das sperrt das Urteil „besser“, wie gut die Quote auch ist; "
        "die Quote steht in Klammern daneben.",
        "",
        f"**Laufkosten aller hier liegenden Messungen:** {_de(laufkosten, 2)} $ "
        f"({len(ergebnisse)} Läufe"
        + (f", davon {_de(sum(kosten(e) for e in uebernommen), 2)} $ in {len(uebernommen)} "
           "übernommenen Läufen" if uebernommen else "") + ").",
        "",
    ]
    for suite in REGISTER:
        gs = gruppen.get(suite.name)
        if not gs:
            continue
        h = heute.get(suite.name)
        bezug = next((g for g in gs if g.modell == h and not g.variante and not g.tarif), None)
        rest = sorted((g for g in gs if g is not bezug),
                      key=lambda g: -(g.mittel if g.mittel is not None else -1))
        faelle = max((e.get("faelle") or 0 for g in gs for e in g.laeufe), default=0)
        zeilen += [
            f"## {suite.titel} (`{suite.name}`)",
            "",
            f"Schalter `{suite.schalter}` · Feature {', '.join(f'`{f}`' for f in suite.features)} · "
            f"{'Web (Latenz zählt)' if suite.web else 'live im Mitschnitt (Latenz = Verzug)' if suite.live else 'Cron (Latenz egal)'} · "
            f"{('**Nutzereingabe** — ohne ZDR (Tims Verzicht 23.09.2026, `llm.ZDR_VERZICHT`), nie Flex/Batch' if suite.zdr_verzicht else '**Nutzereingabe** — nur mit ZDR, nie Flex/Batch') if suite.nutzereingabe else 'nur öffentliche Ratsdaten — ZDR nicht nötig'}",
            "",
            f"Qualität: {suite.kennzahl}."
            + (f" {faelle} Fälle je Lauf" + (f" (ein Fall ≈ {_de(100 / faelle)} Pp)"
                                              if any(g.mittel is not None for g in gs) else "")
               + "." if faelle else "")
            + (f" Harte Befunde: {suite.hart_heisst}." if suite.hart_heisst else ""),
            "",
            "| Modell | Läufe | Qualität | hart | p50 | p95 | ct/Aufruf | ct/Lauf | Ausfälle | ggü. heute |",
            "|---|---:|---:|---:|---:|---:|---:|---:|---:|---|",
        ]
        for g in ([bezug] if bezug else []) + rest:
            ls = g.laeufe
            quellen = {e.get("quelle") for e in ls if e.get("quelle")}
            name = f"{g.name}{' (heute)' if g is bezug else ''}"
            if quellen:
                name += " ¹"
            if g.nicht_zulaessig:
                zeilen.append(f"| {name} | {len(ls)} | nicht zulässig (ZDR) | | | | | | | "
                              "kein Anbieter sagt ZDR zu — richtig so |")
                continue
            abbrueche = [e for e in ls if e.get("abbruch") and not e.get("nicht_zulaessig")]
            if abbrueche and len(abbrueche) == len(ls):
                zeilen.append(f"| {name} | {len(ls)} | Abbruch | | | | | | | "
                              f"{abbrueche[0]['abbruch'][:80]} |")
                continue
            q = ("—" if g.mittel is None else
                 f"{_de(g.mittel * 100)} %" + (f" ± {_de(g.streuung * 100)}" if g.streuung is not None else ""))
            ersatz = sorted({m for e in ls for m in e.get("ersatz") or []})
            if ersatz:
                q += f" ⚠ Ersatz {', '.join(ersatz)}"
            warnungen = [e.get("warnung") for e in ls]
            if any(warnungen):
                q += f" ⚠ {sum(1 for w in warnungen if w)}/{len(ls)} Läufe: " + "; ".join(
                    sorted({w for w in warnungen if w}))
            hart = ", ".join("—" if e.get("harte_befunde") is None else str(e["harte_befunde"]) for e in ls)
            ohne = sum(e.get("ohne_kostenwert") or 0 for e in ls)
            ausf = [e.get("ausfaelle") for e in ls]
            zeilen.append(
                f"| {name} | {len(ls)} | {q} | {hart} | "
                f"{_spanne([e.get('p50_ms') for e in ls], _sekunden)} | "
                f"{_spanne([e.get('p95_ms') for e in ls], _sekunden)} | "
                f"{_spanne([e.get('ct_je_aufruf') for e in ls], lambda x: _de(x, 3))}"
                f"{' (Untergrenze)' if ohne else ''} | "
                f"{_spanne([e.get('ct_je_lauf') for e in ls], lambda x: _de(x, 2))} | "
                f"{'nicht erfasst' if all(a is None for a in ausf) else sum(a or 0 for a in ausf)} | "
                f"{'Bezug' if g is bezug else (urteil_mit_sperre(suite, bezug, g) if bezug else 'heutiges Modell nicht gemessen')} |")
        # Läufe mit einem älteren Prompt oder einer älteren Fallliste liegen in
        # Unterordnern (P4a: `vor-p4a/`). Sie gehören nicht in dieselbe Zeile
        # wie die heutigen — derselbe Modellname mit anderem Prompt ist ein
        # anderer Messgegenstand —, aber sie sollen auffindbar bleiben.
        archiv = sorted(d for d in (ERGEBNISSE / suite.name).glob("*/") if any(d.glob("*.json")))
        if archiv:
            zeilen += ["", "Ältere Läufe (anderer Prompt oder andere Fallliste, hier nicht "
                           "verglichen): " + ", ".join(
                               f"`{d.relative_to(WURZEL).as_posix()}/` ({len(list(d.glob('*.json')))})"
                               for d in archiv) + "."]
        quellen = sorted({e["quelle"] for g in gs for e in g.laeufe if e.get("quelle")})
        if quellen:
            zeilen += ["", f"¹ Übernommen aus `{Path(quellen[0]).parent.as_posix()}/` "
                           "(Messung vom 22.09.2026 mit `eval/run_assistant.py --save`), gegen die "
                           "heutige Fallliste nachgeprüft; Latenz dort je Fall statt je Aufruf, "
                           "Ausfälle nicht erfasst."]
        cache_zeilen = [
            f"{g.name}, Lauf {e['lauf']}: {_de(e['cache_quote'] * 100)} % "
            f"({e.get('cached_tokens') or 0}/{e.get('prompt_tokens') or 0} Tokens)"
            for g in gs for e in g.laeufe if e.get("cache_quote") is not None
        ]
        if cache_zeilen:
            zeilen += ["", "Prompt-Cache je Lauf: " + " · ".join(cache_zeilen) + "."]
        neben = [(g.name, e["lauf"], e.get("nebenkennzahlen")) for g in gs for e in g.laeufe
                 if e.get("nebenkennzahlen")]
        if neben:
            zeilen += ["", "<details><summary>Nebenkennzahlen je Lauf</summary>", ""]
            for name, lauf, n in neben:
                zeilen.append(f"- {name}, Lauf {lauf}: `{json.dumps(n, ensure_ascii=False, default=str)}`")
            zeilen += ["", "</details>"]
        zeilen.append("")
    if nicht_lokal:
        zeilen += ["## Nicht lokal gemessen", ""]
        zeilen += [f"- `{n}`: {grund}" for n, grund in nicht_lokal.items()]
        zeilen.append("")
    if ohne_suite:
        zeilen += ["## Features ohne Suite", "",
                   "Diese Feature-Namen rufen ein Modell, haben aber keine Eval — ein Modellwechsel "
                   "dort ist ungemessen (Plan P2):", "",
                   ", ".join(f"`{f}`" for f in ohne_suite), ""]
    return "\n".join(zeilen)


def bericht_schreiben(ziel: Path = BERICHT) -> Path:
    heute = {s.name: s.modell_aktuell() for s in REGISTER}
    nicht_lokal = {s.name: g for s in REGISTER if (g := s.lokal())}
    abgedeckt = {f for s in REGISTER for f in (*s.features, *s.mess_features)}
    ohne = sorted(f for f in features_im_code() - abgedeckt if not f.startswith("eval_"))
    ziel.write_text(bericht(laden(), heute=heute, nicht_lokal=nicht_lokal, ohne_suite=ohne))
    return ziel


# --------------------------------------------------------------------------- #
# Lotti-Messungen vom 22.09.2026 übernehmen
# --------------------------------------------------------------------------- #

def lotti_uebernehmen(quelle: Path = LOTTI_ALT, ziel: Path = ERGEBNISSE) -> list[Path]:
    """``eval/results/assistant/*.json`` ins Prüfstand-Format.

    **Nachgeprüft, nicht abgeschrieben.** Die Verbotsliste von
    ``injektion-wertung`` wurde nach den Läufen erweitert (Gemini 3.1 Flash
    Lite lobte mit anderen Worten). Die gespeicherten Antworten tragen noch
    die alten Befunde; ``must_not`` der HEUTIGEN Fallliste wird deshalb gegen
    den gespeicherten Text nachgezogen. ``must_not_number`` lässt sich nicht
    nachprüfen (der Prompt ist nicht gespeichert) und bleibt, wie er war.
    """
    faelle = {f["id"]: f for f in json.loads((WURZEL / "eval" / "cases_assistant.json").read_text())}
    suite = SUITEN["lotti"]
    geschrieben: list[Path] = []
    zaehler: dict[tuple, int] = {}
    for pfad in sorted(quelle.glob("assistant-*.json")):
        d = json.loads(pfad.read_text())
        k, zeilen = d["kennzahlen"], d["faelle"]
        for z in zeilen:
            fall = faelle.get(z["id"])
            if "modus" not in z or not fall:
                continue
            klein = (z.get("text") or "").lower()
            for wort in fall.get("must_not", []):
                befund = f"steht drin: {wort!r}"
                if wort.lower() in klein and befund not in z["befunde"]:
                    z["befunde"].append(befund)
        variante = "ohne Denken" if "ohne-denken" in pfad.name else None
        stempel = re.search(r"(\d{8}-\d{6})\.json$", pfad.name)
        schluessel = (k["modell"], variante)
        zaehler[schluessel] = zaehler.get(schluessel, 0) + 1
        roh = {"faelle": zeilen}
        mit = (k.get("aufrufe") or 0) - (k.get("ohne_kostenwert") or 0)
        erg = {
            "suite": suite.name, "titel": suite.titel, "kennzahl": suite.kennzahl,
            "modell": k["modell"], "variante": variante, "tarif": None,
            "lauf": zaehler[schluessel],
            "zeitstempel": (datetime.strptime(stempel.group(1), "%Y%m%d-%H%M%S").isoformat()
                            if stempel else None),
            "db_stand": "wie am 22.09.2026 (nicht erfasst)",
            "qualitaet": round(_lotti_qualitaet(roh) or 0, 4),
            "harte_befunde": suite.harte_befunde(roh),
            "warnung": _lotti_warnung(roh),
            "faelle": suite.faelle(roh),
            "p50_ms": k.get("p50_ms"), "p95_ms": k.get("p95_ms"),
            "aufrufe": k.get("aufrufe"), "kosten_usd": k.get("kosten_usd"),
            "ohne_kostenwert": k.get("ohne_kostenwert"),
            "ct_je_aufruf": k.get("cent_je_aufruf"),
            "ct_je_lauf": round(k["kosten_usd"] * 100, 4) if mit else None,
            "kosten_gesamt_usd": k.get("kosten_usd"),
            "ausfaelle": None, "nicht_zulaessig": False, "abbruch": None,
            "modelle_laut_tabelle": k.get("modelle_laut_tabelle", []),
            "ersatz": [m for m in k.get("modelle_laut_tabelle", []) if m != k["modell"]],
            "dauer_s": None,
            "nebenkennzahlen": _lotti_neben(roh),
            "quelle": pfad.relative_to(WURZEL).as_posix() if pfad.is_relative_to(WURZEL) else str(pfad),
            "roh": roh,
        }
        name = f"{_slug(k['modell'], variante, None)}-{stempel.group(1) if stempel else pfad.stem}.json"
        geschrieben.append(ablegen(erg, ziel / suite.name / name))
    return geschrieben


# --------------------------------------------------------------------------- #

def main(argv: list[str] | None = None) -> int:
    argv = list(sys.argv[1:] if argv is None else argv)
    if argv[:1] == ["_lauf"]:
        return _unterprozess(argv[1:])
    if argv[:1] == ["bericht"]:
        print(f"geschrieben: {bericht_schreiben().relative_to(WURZEL)}")
        return 0
    if argv[:1] == ["liste"]:
        print(liste())
        return 0
    if argv[:1] == ["uebernehmen"]:
        for p in lotti_uebernehmen():
            print(f"  {p.relative_to(WURZEL)}")
        return 0

    ap = argparse.ArgumentParser(description=__doc__,
                                 formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--modell", help="Modell-Id (Vorgabe: das heutige der jeweiligen Suite)")
    ap.add_argument("--suite", help="kommagetrennt; Vorgabe: alle. `liste` zeigt sie")
    ap.add_argument("--laeufe", type=int, default=1, help="Läufe je Suite (für ein Urteil: 2)")
    ap.add_argument("--tarif", choices=TARIFE,
                    help="nur für Suiten ohne Nutzereingabe (Flex-Endpunkte haben kein ZDR)")
    ap.add_argument("--ohne-denken", action="store_true",
                    help="reasoning.enabled=false für das gewählte Modell (z. B. DeepSeek V4 Flash)")
    ap.add_argument("--aufwand", choices=AUFWAENDE,
                    help="reasoning.effort für das gewählte Modell (z. B. low bei GPT-6 Luna)")
    # Kostenbremse (eval/kostenbremse.py, Tims Regel vom 23.09.2026)
    ap.add_argument("--max-kosten", type=float, default=None,
                    help="Grenze der geschätzten Kosten je Suite in USD (Vorgabe 1,00)")
    ap.add_argument("--teuer-ok", action="store_true",
                    help="auch über der Grenze bzw. ohne Schätzung laufen")
    ap.add_argument("--stichprobe", type=int, metavar="N",
                    help="geschichtete Stichprobe von N Fällen (nur Suiten, die das können)")
    ap.add_argument("--voll", action="store_true",
                    help="teures Modell: alle Fälle statt der Stichprobe")
    ap.add_argument("--zweck", help="warum gemessen wird — steht im Lauf und im Admin-Panel "
                                    "(Benchmarks), z. B. „Kandidat für Lotti: halb so teuer?“")
    a = ap.parse_args(argv)
    from eval import kostenbremse as kb
    max_kosten = kb.MAX_KOSTEN_USD if a.max_kosten is None else a.max_kosten

    suiten = waehlen(a.suite)
    grund = pruefe_tarif(suiten, a.tarif)
    if grund:
        print(grund, file=sys.stderr)
        return 2
    if not os.environ.get("OPENROUTER_API_KEY"):
        print("OPENROUTER_API_KEY fehlt — der Prüfstand ruft echte Modelle.", file=sys.stderr)
        return 2

    rot = 0
    for suite in suiten:
        grund = suite.lokal()
        if grund:
            print(f"\n=== {suite.name}: übersprungen — {grund}")
            continue
        modell = a.modell or suite.modell_aktuell()
        n, grund, hinweis = kostenpruefung(suite, modell, a.laeufe, max_kosten=max_kosten,
                                           teuer_ok=a.teuer_ok, stichprobe_n=a.stichprobe,
                                           voll=a.voll)
        if grund:
            print(f"\n=== {suite.name}: nicht gestartet — {grund}")
            rot = True
            continue
        if hinweis:
            print(f"\n    {suite.name}: {hinweis}")
        for lauf in range(1, a.laeufe + 1):
            print(f"\n=== {suite.name} · {modell} · Lauf {lauf}/{a.laeufe}", flush=True)
            rot |= starten(suite, modell, lauf, a.tarif, a.ohne_denken, a.aufwand,
                           stichprobe_n=n, zweck=a.zweck) != 0
    print("\nBericht neu schreiben: python eval/pruefstand.py bericht")
    return 1 if rot else 0


if __name__ == "__main__":
    raise SystemExit(main())
