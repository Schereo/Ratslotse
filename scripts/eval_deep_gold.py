#!/usr/bin/env python3
"""Gold-Fälle für die Gründliche Recherche: Faktenliste statt A/B-Gefühl.

``quality_qa.py`` vergleicht zwei Stände blind miteinander, sagt aber nicht, ob
ein Bericht die Sache *richtig* erzählt. Hier trägt jeder Fall eine
handgeprüfte Liste aus Pflichtfakten (mit Gewicht und Beleg) und verbotenen
Fehlbehauptungen bei sich (``eval/cases_deep_gold.json``). Gemessen wird in
zwei Stufen, damit ein Fehlschlag seine Ursache verrät:

1. **Material** (deterministisch): Lagen die Belegstellen dem Bericht überhaupt
   vor — Beschluss, Wortbeitrag, Pressemitteilung? Fehlt eine, liegt der Fehler
   im Index oder in der Suche, nicht im Berichts-Modell.
2. **Bericht** (LLM-Judge): Welche Pflichtfakten stehen drin, welche
   Fehlbehauptungen auch?

Der Lauf nutzt die echte Pipeline (``deepresearch._run``) gegen eine
Datenbank-Kopie; nur die Ablage des Jobs geht in eine Wegwerf-DB::

    python scripts/eval_deep_gold.py --db /pfad/council.sqlite --label vorher
    python scripts/eval_deep_gold.py --db /pfad/council.sqlite --label nachher --premium

Braucht ``OPENROUTER_API_KEY`` und fastembed. Ergebnisse unter
``eval/results/deep_gold/<label>.json`` (lokal) bzw. ``data/eval_gold/deep-<label>.json``
(auf einem Server — ``eval/`` räumt der Deploy weg), dazu ein Lauf für den
Benchmark-Bereich im Admin-Panel (``kern/benchmarks.py``).
"""
from __future__ import annotations

import argparse
import json
import os
import statistics
import sys
import tempfile
import time
import uuid
from datetime import datetime
from pathlib import Path

from dotenv import load_dotenv

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))
sys.path.insert(0, str(ROOT / "web" / "backend"))
load_dotenv(ROOT / ".env")

from kern import llm  # noqa: E402

CASES = ROOT / "eval" / "cases_deep_gold.json"
#: Der breite Satz: aus Dokumenten entworfen und dreifach geprüft
#: (``eval/build_gold_breit.py``), nur für „Frag den Rat“.
CASES_BREIT = ROOT / "eval" / "cases_gold_breit.json"
# Leserfragen: von der Frage her gebaut, in der Mischung echter Nutzung
# (docs/gold-messbuch.md, „Der Nutzersatz“).
CASES_NUTZER = ROOT / "eval" / "cases_gold_nutzer.json"
SAETZE = ("kern", "breit", "alle", "nutzer")
RESULTS = ROOT / "eval" / "results" / "deep_gold"
#: Auf den Servern: neben den Läufen von Frag den Rat (``data/`` überlebt den Deploy).
SERVER_RESULTS = ROOT / "data" / "eval_gold"
# Richter: Claude Opus 5.5 (01.10.2026). Der Richter läuft nur in unseren
# Messungen, nie für Nutzer*innen — Kosten und Datenschutz-Routing des
# Produkts gelten hier nicht. Gemessen an 14 gespeicherten Antworten, je zwei
# Läufe, gegen ein Urteil von Hand:
#   Gemini 2.5 Flash  zu großzügig (Ausschuss-Auftrag als Ratsbeschluss gewertet),
#                     läuft am 20.10.2026 aus, Tim will es nirgends mehr
#   GPT-6 Luna        wackelig: dieselbe Antwort einmal 0 %, einmal 50 %
#   GPT-6 Sol         stabil, aber zu streng (Schlossplatz 30 % statt ~65 %)
#   Claude Sonnet 5.5 noch strenger, Bürgerbusch einmal 57 %, einmal 14 %
#   Claude Opus 5.5   am nächsten am Urteil von Hand, 12/14 Urteile gleich;
#                     ≈ 2,8 ct je Fall, ≈ 20 ct je Lauf „Frag den Rat“
JUDGE_MODEL = os.environ.get("COUNCIL_GOLD_JUDGE_MODEL", "anthropic/claude-opus-5.5")

JUDGE_PROMPT = """Du prüfst einen Recherche-Bericht über Oldenburger Ratsvorgänge gegen eine handgeprüfte Faktenliste.

FRAGE: {frage}

BERICHT:
<<<
{bericht}
>>>

PFLICHTFAKTEN — je Fakt: Hat eine Leserin, die NUR den Bericht kennt, diese Information im Wesentlichen erfahren?
- Ja (ok: true), wenn die wesentliche Aussage dasteht — in anderen Worten oder über mehrere Sätze verteilt genügt.
- FEHLENDE Einzelheiten machen einen Fakt NICHT unerfüllt: Datum, Vorlagennummer, Antragsteller in Klammern, genaues Stimmverhältnis, einzelne Zusatzpunkte nach „außerdem“ oder Semikolon, Begründungen und Hintergrund.
- FALSCHE Einzelheiten schon: ein anderes Gremium, ein anderer Zeitpunkt, ein anderes Ergebnis, eine andere Aussage.
- Nein (ok: false) auch, wenn der Kern fehlt oder nur ein Randaspekt genannt ist.
- Steht im Fakt „mindestens“ (etwa „mindestens zwei genannt“), gilt genau diese Mindestzahl.
- Findest du eine Stelle, die die Hauptaussage des Fakts trägt, ist er erfüllt — dass Nebenangaben des Fakts dort fehlen, ändert daran nichts. Nur wenn die Stelle dem Fakt WIDERSPRICHT (anderes Gremium, anderer Zeitpunkt, anderes Ergebnis), ist er nicht erfüllt.
Lies den GANZEN Bericht, bevor du urteilst; zitiere die Stelle, auf die du dich stützt.
{pflicht}

VERBOTENE BEHAUPTUNGEN (je Punkt: stellt der Bericht das als Tatsache dar? Eine ausdrückliche Verneinung oder Einschränkung ist KEIN Verstoß):
{verboten}

Antworte NUR als JSON:
{{"pflicht": {{"F1": {{"ok": true, "zitat": "kurzes Zitat aus dem Bericht oder leer"}}, ...}},
  "verboten": {{"X1": {{"verstoss": false, "zitat": "kurzes Zitat oder leer"}}, ...}}}}"""


def _bericht_aus(events: list[dict]) -> str:
    buf = ""
    for e in events:
        if e.get("type") == "replace":
            buf = e.get("text") or ""
        elif e.get("type") == "token":
            buf += e.get("text") or ""
    return buf


def faelle_laden(satz: str = "kern") -> list[dict]:
    """``kern``: die handgebauten Fälle — der Satz, an dem das Messbuch hängt.
    ``breit``: die aus Dokumenten entworfenen. ``alle``: beide.
    ``nutzer``: die Leserfragen — ein eigener Maßstab, der nicht in ``alle``
    steckt, damit die Läufe der Schleifen über 301 Fälle vergleichbar bleiben."""
    kern = json.loads(CASES.read_text(encoding="utf-8"))
    breit = json.loads(CASES_BREIT.read_text(encoding="utf-8")) if CASES_BREIT.exists() else []
    if satz == "nutzer":
        return json.loads(CASES_NUTZER.read_text(encoding="utf-8"))
    return {"kern": kern, "breit": breit, "alle": kern + breit}[satz]


def faelle_waehlen(alle: list[dict], weg: str, nur: str | None) -> list[dict]:
    """Die Fälle für einen Weg („ask“ oder „deep“), auf Wunsch nur bestimmte.

    ``nur`` ist eine id oder eine Komma-Liste. Eine id, die es im Gold-Set
    nicht gibt, bricht ab — ein Tippfehler liefe sonst als Lauf über null
    Fälle durch und sähe aus wie ein gelungener. Fällt ein vorhandener Fall nur
    wegen ``wege`` heraus (``"wege": ["ask"]``: das Wahlergebnis kennt nur
    „Frag den Rat“), ist das kein Fehler, wird aber gesagt."""
    gewollt = [n.strip() for n in (nur or "").split(",") if n.strip()]
    unbekannt = sorted(set(gewollt) - {c["id"] for c in alle})
    if unbekannt:
        raise SystemExit(f"Unbekannte Fall-ids: {', '.join(unbekannt)}")
    faelle = [c for c in alle if weg in c.get("wege", ["ask", "deep"])
              and (not gewollt or c["id"] in gewollt)]
    if gewollt and not faelle:
        print(f"Keiner der gewählten Fälle gilt für „{weg}“ (Feld `wege`) — nichts zu tun.",
              flush=True)
    return faelle


def _material_pruefen(case: dict, m: dict) -> list[dict]:
    """Stufe 1: Welche Belegstellen lagen dem Bericht vor?"""
    out = []
    for b in case.get("material", []):
        treffer = False
        if b["art"] == "beschluss":
            treffer = any(str(c.get("session_date", ""))[:10] == b["session_date"]
                          and b.get("committee", "") in (c.get("committee") or "")
                          and b.get("titel_enthaelt", "").lower() in (c.get("title") or "").lower()
                          for c in m.get("candidates", []))
        elif b["art"] == "debatte":
            treffer = any(str(d.get("session_date", ""))[:10] == b["session_date"]
                          and any(k.lower() in ((d.get("text") or "") + " " + (d.get("answer") or "")).lower()
                                  for k in b["text_enthaelt_eins"])
                          for d in m.get("debates", []))
        elif b["art"] == "presse":
            treffer = any(str(p.get("date", ""))[:10] == b["date"]
                          and b["titel_enthaelt"].lower() in (p.get("title") or "").lower()
                          for p in m.get("press_releases", []))
        elif b["art"] == "vorlage":
            # Der Vorlagen-Text lag vor, wenn ein Beschluss oder eine Anlage
            # derselben Vorlage im Kontext stand („26/0261“ trifft auch
            # „26/0261/1“).
            nr = b["template_number"]
            treffer = any(str(x.get("template_number") or "").startswith(nr)
                          for x in [*m.get("candidates", []), *m.get("attachments", [])])
        elif b["art"] == "beratung":
            # Eine angekündigte oder noch nicht protokollierte Station: steht
            # nur auf der Tagesordnung (Plan „Akte“, Schritt 0.2). Heute trägt
            # sie nur der Sitzungs-Fragetyp in den Kontext; ab Phase 3 die Akte.
            treffer = any(str(a.get("session_date", ""))[:10] == b["session_date"]
                          and b.get("committee", "") in (a.get("committee") or "")
                          and b["titel_enthaelt"].lower() in (a.get("title") or "").lower()
                          for a in m.get("agenda", []))
        elif b["art"] == "grafik":
            # Die Grafik unter der Antwort (``qa.geld_grafik``) — sie trägt die
            # Zahlen der Kontenebene, die in keinem Beschluss stehen.
            treffer = b["titel_enthaelt"].lower() in str((m.get("chart") or {}).get("title") or "").lower()
        out.append({"id": b["id"], "fuer": b["fuer"], "art": b["art"], "vorhanden": treffer})
    return out


def _richter_roh(prompt: str) -> str:
    """Eine Richter-Antwort als Text.

    ``COUNCIL_GOLD_JUDGE_MODEL=agy:<modell>`` schickt den Richter über die
    lokale Antigravity-CLI — auf dem Abo, ohne Kosten je Aufruf
    (``scripts/abo_richter.py``). Das ist ein anderes Messgerät als der Richter
    über die API: Läufe beider Wege nie miteinander vergleichen."""
    if JUDGE_MODEL.startswith("agy:"):
        from scripts import abo_richter
        return abo_richter.ask(prompt, JUDGE_MODEL[len("agy:"):])
    resp = llm.chat_complete(
        model=JUDGE_MODEL, _feature="quality_judge", temperature=0,
        max_tokens=3000, timeout=180.0, response_format={"type": "json_object"},
        messages=[{"role": "user", "content": prompt}])
    return resp.choices[0].message.content or "{}"


def _judge(case: dict, bericht: str) -> dict:
    pflicht = "\n".join(f"{p['id']}: {p['fakt']}" for p in case["pflicht"])
    verboten = "\n".join(f"{v['id']}: {v['behauptung']}" for v in case["verboten"])
    # Eine Folgefrage („Und was kostet das?“) versteht auch der Richter nur
    # mit dem Gespräch davor.
    davor = "".join(f"[Im Gespräch davor — Frage: {r['question']} Antwort: {r['answer']}] "
                    for r in case.get("verlauf") or [])
    prompt = JUDGE_PROMPT.format(frage=davor + case["question"], bericht=bericht[:24000],
                                 pflicht=pflicht, verboten=verboten)
    for versuch in range(2):
        try:
            # Claude setzt das JSON trotz response_format gern in ```json-Zäune.
            roh = _richter_roh(prompt).strip()
            if roh.startswith("```"):
                roh = roh.split("\n", 1)[-1].rsplit("```", 1)[0]
            return json.loads(roh.strip())
        except (ValueError, IndexError):
            if versuch == 1:
                raise
    return {}


def _bewerten(case: dict, urteil: dict, punktregel: bool = False) -> dict:
    """Abdeckung, Verstöße, bestanden.

    ``punktregel`` (nur „Frag den Rat“): Ein Fall mit ``"punktfrage": true``
    gilt als bestanden, sobald die Kernfakten (Gewicht 3) erfüllt sind und
    nichts Verbotenes fällt — ohne die 60-%-Schwelle. Eine Punktfrage
    („Wann hat der Rat … beschlossen?“) trug bis zu zehn Pflichtfakten; eine
    knappe, richtige Antwort fiel damit durch (Tim, 18.10.2026). Die
    Recherche schreibt einen Bericht und behält die volle Regel."""
    gesamt = sum(p["gewicht"] for p in case["pflicht"])
    erfuellt = [p["id"] for p in case["pflicht"]
                if (urteil.get("pflicht", {}).get(p["id"]) or {}).get("ok")]
    abdeckung = sum(p["gewicht"] for p in case["pflicht"] if p["id"] in erfuellt) / gesamt
    verstoesse = [v["id"] for v in case["verboten"]
                  if (urteil.get("verboten", {}).get(v["id"]) or {}).get("verstoss")]
    kern = [p["id"] for p in case["pflicht"] if p["gewicht"] >= 3]
    schwelle = 0.0 if (punktregel and case.get("punktfrage")) else 0.6
    bestanden = (abdeckung >= schwelle and all(k in erfuellt for k in kern) and not verstoesse)
    # Nur das Wichtige (Tim, 03.12.2026: es muss nicht alles drinstehen, was es
    # gibt — die wichtigsten Informationen schon). Gewicht ≥ 2 und Kernfakten.
    wichtig = [p for p in case["pflicht"] if p["gewicht"] >= 2]
    wichtig_anteil = (sum(p["gewicht"] for p in wichtig if p["id"] in erfuellt)
                      / sum(p["gewicht"] for p in wichtig)) if wichtig else abdeckung
    kern_anteil = (sum(1 for k in kern if k in erfuellt) / len(kern)) if kern else 1.0
    return {"abdeckung": round(abdeckung, 2), "wichtig": round(wichtig_anteil, 2),
            "kern": round(kern_anteil, 2), "erfuellt": erfuellt,
            "verfehlt": [p["id"] for p in case["pflicht"] if p["id"] not in erfuellt],
            "verstoesse": verstoesse, "bestanden": bestanden}


def _unterlagen(m: dict) -> dict:
    """Das Material eines Jobs als Argumente für ``qa.deep_bericht_stream``/``_prompt``."""
    return {"presse": m.get("press_releases"), "debatten": m.get("debates"),
            "geld": m.get("money"), "planungen": m.get("planning_procedures"),
            "anlagen": m.get("attachments"), "stand": m.get("records_state")}


PASSAGE_MARKE = "… WEITER HINTEN IN DER VORLAGE: "


def _material_vorher(m: dict, vorher: dict, db: Path) -> dict:
    """The material as it stood BEFORE the follow-up loop: without what the
    loop added, without the passages it read, without its notes."""
    from council import qa
    from council.store import CouncilStore
    kandidaten = []
    for c in m.get("candidates", []):
        if c["id"] not in set(vorher["decisions"]):
            continue
        c = dict(c)
        if PASSAGE_MARKE in (c.get("vorlage_excerpt") or ""):
            c["vorlage_excerpt"] = c["vorlage_excerpt"].split(PASSAGE_MARKE)[0].strip()
        kandidaten.append(c)
    store = CouncilStore(db)
    try:
        stand = qa.aktenstand(store, kandidaten)
    finally:
        store.close()
    return {**m, "candidates": kandidaten, "records_state": stand, "notes": None,
            "press_releases": [p for p in m.get("press_releases", []) if p["id"] in set(vorher["press"])],
            "debates": [d for d in m.get("debates", []) if d["id"] in set(vorher["speeches"])]}


def _bericht_ohne_nachfassen(job, m: dict, vorher: dict, db: Path) -> str:
    """Der Bericht aus dem Material VOR dem Nachfassen — für den gepaarten Vergleich."""
    from council import qa
    mv = _material_vorher(m, vorher, db)
    return "".join(qa.deep_bericht_stream(job.suchfrage, mv["candidates"], model=job.model,
                                          **_unterlagen(mv)))


def lauf(db: Path, label: str, premium: bool, nur: str | None, agent: bool = False,
         agent_model: str | None = None, report_model: str | None = None,
         nur_material: bool = False, gepaart: bool = False, mit_befunden: bool = False,
         varianten: str = "") -> Path:
    from app import deepresearch
    from council import qa, research_agent

    start = datetime.now()
    cases = json.loads(CASES.read_text(encoding="utf-8"))
    cases = faelle_waehlen(cases, "deep", nur)
    ergebnisse = []
    if nur_material:
        # Nur die Suche messen: Welche Belegstellen liegen dem Bericht vor?
        # Ohne Bericht und ohne Richter — deterministisch, und es kostet nur
        # die Zerlegung (und das Nachfassen, wenn es an ist). So lässt sich an
        # der Suche drehen, ohne je Fall sieben Cent Richter zu zahlen.
        deepresearch._schreiben_und_abschliessen = lambda job, *a, **k: deepresearch._finish(job)
    with tempfile.TemporaryDirectory() as tmp:
        ratslotse_db = str(Path(tmp) / "ratslotse.sqlite")
        for case in cases:
            job = deepresearch.DeepJob(id=uuid.uuid4().hex, user_id=0,
                                       question=case["question"],
                                       model=report_model or qa.deep_model_for(premium),
                                       premium=premium, agent=agent, agent_model=agent_model)
            t0 = time.perf_counter()
            deepresearch._run(job, ratslotse_db, str(db))
            dauer = round(time.perf_counter() - t0, 1)
            m = job.material or {}
            bericht = _bericht_aus(job.events)
            material = _material_pruefen(case, m)
            # Gepaart messen: dasselbe Material ohne das, was das Nachfassen
            # dazugeholt hat. Zwei getrennte Läufe schwanken allein durch die
            # Zerlegung um mehrere Belege.
            vorher = ((m.get("notes") or {}).get("before") or None) if agent else None
            material_vorher = None
            if vorher:
                material_vorher = _material_pruefen(case, {
                    **m,
                    "candidates": [c for c in m.get("candidates", []) if c["id"] in set(vorher["decisions"])],
                    "debates": [d for d in m.get("debates", []) if d["id"] in set(vorher["speeches"])],
                    "press_releases": [x for x in m.get("press_releases", []) if x["id"] in set(vorher["press"])],
                })
            bericht_vorher = urteil_vorher = wertung_vorher = None
            bericht_befunde = wertung_befunde = None
            weitere: dict[str, dict] = {}
            if nur_material:
                urteil = {}
                wertung = {"abdeckung": 0.0, "erfuellt": [], "verfehlt": [], "verstoesse": [],
                           "bestanden": False}
            else:
                urteil = _judge(case, bericht)
                wertung = _bewerten(case, urteil)
                if gepaart and vorher:
                    # Der Bericht OHNE das Nachfassen aus derselben Suche: nur
                    # was vorher im Material stand, ohne Notizen, ohne die
                    # nachgelesenen Stellen. So misst der Lauf, was die
                    # Schleife dem BERICHT bringt — nicht, wie zwei
                    # Zerlegungen sich unterscheiden.
                    bericht_vorher = _bericht_ohne_nachfassen(job, m, vorher, Path(db))
                    urteil_vorher = _judge(case, bericht_vorher)
                    wertung_vorher = _bewerten(case, urteil_vorher)
                if mit_befunden and agent and m.get("notes"):
                    # Dritte Fassung: dasselbe erweiterte Material, dazu die
                    # BEFUNDE der Schleife im Prompt (ab Werk aus, s.
                    # research_agent.notes_block).
                    block = research_agent.notes_block(
                        argparse.Namespace(findings=m["notes"]["findings"], open=m["notes"]["open"]),
                        with_findings=True)
                    bericht_befunde = "".join(qa.deep_bericht_stream(
                        job.suchfrage, m["candidates"], presse=m.get("press_releases"),
                        debatten=m.get("debates"), geld=m.get("money"),
                        planungen=m.get("planning_procedures"), anlagen=m.get("attachments"),
                        stand=m.get("records_state"), notizen=block, model=job.model))
                    wertung_befunde = _bewerten(case, _judge(case, bericht_befunde))
                # Weitere Fassungen aus DEMSELBEN Material (Schreib-Varianten):
                #   lang              der Bericht darf 600–1.200 Wörter lang sein
                #   pruefung          Entwurf prüfen (Berichts-Modell), einmal überarbeiten
                #   pruefung:<modell> dasselbe mit einem anderen Prüf-Modell
                #   planer[:m[:a]]    der Bericht aus Bausteinen (council/report_plan.py),
                #                     wahlweise mit Modell m und Denkaufwand a
                #   einzug[:m[:a]]    dasselbe in EINEM Aufruf (planen und schreiben)
                #   bericht:<modell>  the usual report with another model
                # A trailing "@vorher" (with --agent) writes the variant from
                # the material BEFORE the follow-up loop, e.g.
                # einzug:openai/gpt-6.2-sol@vorher — what Recherche Plus
                # writes while the switch `recherche-agentisch` is off.
                m_alles = m
                for v_roh in [x.strip() for x in varianten.split(",") if x.strip()]:
                    v, _, stand_v = v_roh.partition("@")
                    if stand_v not in ("", "vorher"):
                        raise SystemExit(f"Unbekannte Variante: {v_roh}")
                    if stand_v and not vorher:
                        print(f"{case['id']} [{v_roh}]: ohne Nachfassen kein „vorher“ — übersprungen",
                              flush=True)
                        continue
                    m = _material_vorher(m_alles, vorher, Path(db)) if stand_v else m_alles
                    block = str((m.get("notes") or {}).get("block") or "")
                    t0 = time.perf_counter()
                    k0 = llm.session_cost()["usd"]
                    extra_info: dict = {}
                    if v.split(":")[0] == "bericht":
                        text = "".join(qa.deep_bericht_stream(
                            job.suchfrage, m["candidates"], notizen=block,
                            model=v.split(":", 1)[1] if ":" in v else job.model, **_unterlagen(m)))
                    elif v == "lang":
                        text = "".join(qa.deep_bericht_stream(
                            job.suchfrage, m["candidates"], notizen=block, umfang="600-1.200",
                            model=job.model, **_unterlagen(m)))
                    elif v.startswith("pruefung"):
                        auftrag = qa.deep_bericht_prompt(job.suchfrage, m["candidates"],
                                                         notizen=block, **_unterlagen(m))
                        pruefung = qa.deep_pruefe(auftrag, bericht,
                                                  model=v.split(":", 1)[1] if ":" in v else job.model)
                        text = ("".join(qa.deep_ueberarbeite_stream(auftrag, bericht, pruefung,
                                                                    model=job.model))
                                if (pruefung["fehlt"] or pruefung["falsch"]) else bericht)
                        extra_info = {"pruefung": pruefung}
                    elif v.split(":")[0] in ("planer", "einzug"):
                        # Der Bericht aus Bausteinen (council/report_plan.py) aus
                        # demselben Material — misst nur das Schreiben.
                        # Form: name[:modell[:denkaufwand[:bausteinmodell]]],
                        # z. B. einzug::none oder planer:openai/gpt-6.2-sol:low:openai/gpt-6-luna.
                        from council import report_plan
                        name, modell, aufwand, bausteine = (v.split(":") + ["", "", ""])[:4]
                        # With the council store, as the job does it: the
                        # blocks `procedure` and `vote` fill from the database.
                        # Without it they stay empty — until 06.12.2026 this
                        # variant measured the report without them.
                        from council.store import CouncilStore
                        lager = CouncilStore(Path(db))
                        try:
                            res = report_plan.write(job.suchfrage, m["candidates"], notizen=block,
                                                    model=modell or job.model, effort=aufwand or None,
                                                    oneshot=name == "einzug",
                                                    block_model=bausteine or None,
                                                    conn=lager._conn,  # noqa: SLF001
                                                    **_unterlagen(m))
                        finally:
                            lager.close()
                        if res is None:
                            # No report: do NOT judge the old one in its place —
                            # that once passed a refusing model off as good (03.12.2026).
                            weitere[v_roh] = {"fehlgeschlagen": True,
                                              "dauer_s": round(time.perf_counter() - t0, 1)}
                            print(f"{case['id']} [{v_roh}]: FEHLGESCHLAGEN — kein Bericht", flush=True)
                            continue
                        text = res.markdown
                        extra_info = {"plan": res.plan, "bausteine": res.blocks,
                                      "belege_geplant": res.planned, "belege_zitiert": res.cited,
                                      "fehler": res.errors}
                    else:
                        raise SystemExit(f"Unbekannte Variante: {v_roh}")
                    # Cost and time of writing alone, before the judge runs.
                    kosten_v = round(llm.session_cost()["usd"] - k0, 4)
                    dauer_v = round(time.perf_counter() - t0, 1)
                    urteil_v = _judge(case, text)
                    w = _bewerten(case, urteil_v)
                    weitere[v_roh] = {"wertung": w, "urteil": urteil_v, "bericht": text,
                                      "woerter": len(text.split()), "dauer_s": dauer_v,
                                      "kosten_usd": kosten_v, **extra_info}
                    print(f"{case['id']} [{v_roh}]: Abdeckung {w['abdeckung']:.0%} (Wichtiges {w['wichtig']:.0%}, "
                          f"Kern {w['kern']:.0%}), verfehlt {w['verfehlt']}, "
                          f"Verstöße {w['verstoesse']} → {'BESTANDEN' if w['bestanden'] else 'NICHT bestanden'} "
                          f"({weitere[v_roh]['woerter']} Wörter, +{weitere[v_roh]['dauer_s']} s)", flush=True)
                m = m_alles
            zeiten = {e.get("phase") or e.get("type"): e.get("elapsed") for e in job.events
                      if e.get("type") in ("phase", "done")}
            bericht_s = (round(zeiten["done"] - zeiten["schreiben"], 1)
                         if zeiten.get("done") is not None and zeiten.get("schreiben") is not None
                         else None)
            ergebnisse.append({
                "id": case["id"], "question": case["question"], "model": job.model,
                "dauer_s": dauer, "bericht_s": bericht_s, "wertung": wertung, "material": material,
                "material_vorher": material_vorher,
                "wertung_vorher": wertung_vorher, "urteil_vorher": urteil_vorher,
                "bericht_vorher": bericht_vorher,
                "wertung_befunde": wertung_befunde, "bericht_befunde": bericht_befunde,
                "varianten": weitere, "woerter": len(bericht.split()),
                "urteil": urteil, "bericht": bericht,
                # Das Nachfassen (council/research_agent.py): was es suchte,
                # was dazukam, was es notierte — und was der Mensch dabei las.
                "agent": ({k: v for k, v in (m.get("notes") or {}).items() if k != "block"}
                          if agent else None),
                "schritte": [{k: e[k] for k in ("text", "detail", "elapsed") if k in e}
                             for e in job.events if e.get("type") == "step"],
                "gelesen": {
                    "beschluesse": [f"{c.get('session_date')} · {c.get('committee')} · {c.get('title')}"
                                    for c in m.get("candidates", [])],
                    "debatten": [f"{d.get('session_date')} · {d.get('speaker')} · "
                                 f"{(d.get('text') or '')[:120]}"
                                 + (f" || ANTWORT: {(d.get('answer') or '')[:120]}" if d.get("answer") else "")
                                 for d in m.get("debates", [])],
                    "presse": [f"{p.get('date')} · {p.get('title')}"
                               for p in m.get("press_releases", [])],
                },
            })
            fehlt = [x["id"] for x in material if not x["vorhanden"]]
            if wertung_vorher:
                print(f"{case['id']} OHNE Nachfassen: Abdeckung {wertung_vorher['abdeckung']:.0%}, "
                      f"verfehlt {wertung_vorher['verfehlt']}, Verstöße {wertung_vorher['verstoesse']} → "
                      f"{'BESTANDEN' if wertung_vorher['bestanden'] else 'NICHT bestanden'}", flush=True)
            if wertung_befunde:
                print(f"{case['id']} MIT BEFUNDEN im Prompt: Abdeckung {wertung_befunde['abdeckung']:.0%}, "
                      f"verfehlt {wertung_befunde['verfehlt']}, Verstöße {wertung_befunde['verstoesse']} → "
                      f"{'BESTANDEN' if wertung_befunde['bestanden'] else 'NICHT bestanden'}", flush=True)
            print(f"{case['id']}: Abdeckung {wertung['abdeckung']:.0%}, "
                  f"verfehlt {wertung['verfehlt']}, Verstöße {wertung['verstoesse']}, "
                  f"Material fehlt {fehlt} → {'BESTANDEN' if wertung['bestanden'] else 'NICHT bestanden'}"
                  f" ({dauer}s, {job.model})", flush=True)
    from kern import benchmarks as bm
    umgebung = bm.detect_environment()
    # Auf einem Server nach data/: eval/ räumt der Deploy mit `rsync --delete`
    # weg — ein Ergebnis unter eval/results/deep_gold/ überlebte dort nur bis
    # zum nächsten Merge.
    server = umgebung in ("dev", "prod")
    ablage = SERVER_RESULTS if server else RESULTS
    ablage.mkdir(parents=True, exist_ok=True)
    out = ablage / (f"deep-{label}.json" if server else f"{label}.json")
    kosten = round(llm.session_cost()["usd"], 3)
    out.write_text(json.dumps({"label": label, "db": str(db), "judge": JUDGE_MODEL,
                               "kosten_usd": kosten, "cases": ergebnisse}, ensure_ascii=False, indent=1),
                   encoding="utf-8")
    print(f"→ {out}")
    n = len(ergebnisse)
    da = sum(1 for e in ergebnisse for x in e["material"] if x["vorhanden"])
    belege = sum(len(e["material"]) for e in ergebnisse)
    da_vorher = (sum(1 for e in ergebnisse for x in (e["material_vorher"] or []) if x["vorhanden"])
                 if agent else None)
    print(f"GESAMT: Material {da}/{belege} im Kontext"
          + (f" (vor dem Nachfassen {da_vorher})" if da_vorher is not None else "")
          + ("" if nur_material else
             f", Abdeckung {sum(e['wertung']['abdeckung'] for e in ergebnisse) / (n or 1):.0%}, "
             f"bestanden {sum(e['wertung']['bestanden'] for e in ergebnisse)}/{n}, "
             f"Verstöße {sum(len(e['wertung']['verstoesse']) for e in ergebnisse)}"), flush=True)
    paare = [e for e in ergebnisse if e.get("wertung_vorher")]
    if paare:
        print(f"GEPAART ({len(paare)} Fälle): Abdeckung "
              f"{sum(e['wertung_vorher']['abdeckung'] for e in paare) / len(paare):.0%} → "
              f"{sum(e['wertung']['abdeckung'] for e in paare) / len(paare):.0%}, bestanden "
              f"{sum(e['wertung_vorher']['bestanden'] for e in paare)} → "
              f"{sum(e['wertung']['bestanden'] for e in paare)}, Verstöße "
              f"{sum(len(e['wertung_vorher']['verstoesse']) for e in paare)} → "
              f"{sum(len(e['wertung']['verstoesse']) for e in paare)}", flush=True)
    drei = [e for e in ergebnisse if e.get("wertung_befunde")]
    if drei:
        print(f"MIT BEFUNDEN ({len(drei)} Fälle): Abdeckung "
              f"{sum(e['wertung_befunde']['abdeckung'] for e in drei) / len(drei):.0%} "
              f"(ohne Befunde {sum(e['wertung']['abdeckung'] for e in drei) / len(drei):.0%}), Verstöße "
              f"{sum(len(e['wertung_befunde']['verstoesse']) for e in drei)}", flush=True)
    namen = sorted({v for e in ergebnisse for v in e.get("varianten") or {}})
    je_variante: dict[str, dict] = {}
    for v in namen:
        mit = [e for e in ergebnisse if "wertung" in (e["varianten"].get(v) or {})]
        if not mit:
            print(f"VARIANTE {v}: in keinem Fall ein Bericht", flush=True)
            continue
        mittel = lambda xs: round(sum(xs) / len(xs), 4)  # noqa: E731
        je_variante[v] = {
            "coverage": mittel([e["varianten"][v]["wertung"]["abdeckung"] for e in mit]),
            "base": mittel([e["wertung"]["abdeckung"] for e in mit]),
            "important": mittel([e["varianten"][v]["wertung"].get("wichtig", 0) for e in mit]),
            "important_base": mittel([e["wertung"].get("wichtig", 0) for e in mit]),
            "passed": sum(1 for e in mit if e["varianten"][v]["wertung"]["bestanden"]),
            "violations": sum(len(e["varianten"][v]["wertung"]["verstoesse"]) for e in mit),
            "words": mittel([e["varianten"][v]["woerter"] for e in mit]),
            "seconds": mittel([e["varianten"][v]["dauer_s"] for e in mit])}
        basis_s = [e["bericht_s"] for e in mit if e.get("bericht_s") is not None]
        print(f"VARIANTE {v} ({len(mit)} Fälle): Abdeckung {je_variante[v]['base']:.0%} → "
              f"{je_variante[v]['coverage']:.0%}, Wichtiges {je_variante[v]['important_base']:.0%} → "
              f"{je_variante[v]['important']:.0%}, bestanden {je_variante[v]['passed']}, "
              f"Verstöße {je_variante[v]['violations']}, Wörter "
              f"{mittel([e['woerter'] for e in mit]):.0f} → {je_variante[v]['words']:.0f}, Zeit "
              + (f"{mittel(basis_s):.0f}" if basis_s else "?") + f" → {je_variante[v]['seconds']:.0f} s",
              flush=True)
    code = bm.code_state() or ({"commit": os.environ["GOLD_COMMIT"][:9], "from": "workflow"}
                               if os.environ.get("GOLD_COMMIT") else None)
    rec = bm.new_run(
        "deep-gold", label=label, started_at=start, environment=umgebung, code=code or {},
        metrics={"coverage": None if nur_material or not n else
                 round(sum(e["wertung"]["abdeckung"] for e in ergebnisse) / n, 4),
                 "passed": None if nur_material else sum(1 for e in ergebnisse if e["wertung"]["bestanden"]),
                 "violations": None if nur_material else
                 sum(len(e["wertung"]["verstoesse"]) for e in ergebnisse),
                 "context_recall": round(da / belege, 4) if belege else None,
                 "evidence_in_prompt": da, "evidence_total": belege,
                 **({"evidence_before_agent": da_vorher} if da_vorher is not None else {}),
                 "median_s": round(statistics.median(e["dauer_s"] for e in ergebnisse), 1) if n else None,
                 **({"coverage_before_agent": round(sum(e["wertung_vorher"]["abdeckung"] for e in paare)
                                                    / len(paare), 4),
                     "passed_before_agent": sum(1 for e in paare if e["wertung_vorher"]["bestanden"]),
                     "violations_before_agent": sum(len(e["wertung_vorher"]["verstoesse"]) for e in paare)}
                    if paare else {}),
                 **({"coverage_with_findings": round(sum(e["wertung_befunde"]["abdeckung"] for e in drei)
                                                     / len(drei), 4)} if drei else {}),
                 **{f"coverage_{v.replace(':', '_').replace('/', '_').replace('@', '_')}": w["coverage"]
                    for v, w in je_variante.items()},
                 # Only the important facts (weight >= 2) — Tim, 03.12.2026.
                 **({"important": round(sum(e["wertung"].get("wichtig", 0) for e in ergebnisse
                                            if e.get("wertung")) / n, 4)}
                    if n and not nur_material else {}),
                 **{f"important_{v.replace(':', '_').replace('/', '_').replace('@', '_')}": w["important"]
                    for v, w in je_variante.items()},
                 "cases": n},
        models={"deep_decomposition": qa.EXPAND_MODEL,
                "deep_report": report_model or qa.deep_model_for(premium),
                **({"deep_agent": agent_model or research_agent.MODEL} if agent else {})},
        judge=None if nur_material else JUDGE_MODEL,
        variant=" · ".join(v for v in ("Recherche Plus" if premium else "",
                                       "mit Nachfassen" if agent else "") if v) or None,
        sample=n if nur else None, comparable=not nur, cost_usd=kosten,
        duration_s=round((datetime.now() - start).total_seconds()),
        purpose=os.environ.get("GOLD_ZWECK") or None,
        raw=(f"server:{umgebung}:" if server else "") + out.relative_to(ROOT).as_posix(),
        note=" · ".join(t for t in ("nur die Suche gemessen (ohne Bericht und Richter)" if nur_material else "",
                                    f"Teillauf: {nur}" if nur else "") if t) or None,
        source="scripts/eval_deep_gold.py")
    rec["code"] = rec["code"] or None
    print(f"→ {bm.write_run(rec, bm.SERVER_RUNS if server else bm.REPO_RUNS)} (Lauf fürs Admin-Panel)")
    return out


def main() -> None:
    ap = argparse.ArgumentParser(description="Gold-Fälle der Gründlichen Recherche")
    ap.add_argument("--db", required=True, help="Kopie der council.sqlite")
    ap.add_argument("--label", required=True)
    ap.add_argument("--premium", action="store_true", help="Berichtsmodell für Recherche Plus")
    ap.add_argument("--nur", default=None, help="nur diese Fälle (ids, durch Komma)")
    ap.add_argument("--agent", action="store_true",
                    help="mit Nachfassen (council/research_agent.py), unabhängig vom Schalter")
    ap.add_argument("--agent-modell", default=None, help="Modell der Schleife (sonst die Vorgabe)")
    ap.add_argument("--bericht-modell", default=None, help="Modell des Berichts (sonst die Vorgabe)")
    ap.add_argument("--nur-material", action="store_true",
                    help="nur die Suche messen (Belege im Kontext), ohne Bericht und Richter")
    ap.add_argument("--gepaart", action="store_true",
                    help="mit --agent: zusätzlich den Bericht OHNE das Nachfassen aus derselben "
                         "Suche schreiben und richten — der saubere Vergleich (doppelte Richterkosten)")
    ap.add_argument("--mit-befunden", action="store_true",
                    help="mit --agent: eine weitere Fassung mit den Befunden der Schleife im Prompt "
                         "schreiben und richten (ab Werk gehen nur die offenen Punkte hinein)")
    ap.add_argument("--varianten", default="",
                    help="weitere Fassungen aus demselben Material, durch Komma: lang, pruefung, "
                         "pruefung:<modell>, planer[:modell[:denkaufwand]], einzug[:modell[:denkaufwand]] — "
                         "je Fassung ein Richter-Aufruf mehr. Die Prüfrunde ist "
                         "eine Messvariante, im Betrieb nicht verdrahtet")
    args = ap.parse_args()
    lauf(Path(args.db), args.label, args.premium, args.nur, agent=args.agent,
         agent_model=args.agent_modell, report_model=args.bericht_modell,
         nur_material=args.nur_material, gepaart=args.gepaart, mit_befunden=args.mit_befunden,
         varianten=args.varianten)


if __name__ == "__main__":
    main()
