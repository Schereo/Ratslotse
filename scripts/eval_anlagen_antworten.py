"""Do the answers get better with the passage index? Paired, per question.

The passage recall (``eval/anlagen_stellen.py miss-alle``) says whether the
right place reaches the prompt. This script asks what the reader gets: one
run of the thorough research per gold question (``deepresearch._run``, real
search, without the report), then **two reports from the same material** that
differ only in the attachment block:

- *vorher* — today's attachment channel (``embeddings.search_anlagen``),
- *nachher* — the passage index (``attachment_passages.search``, flag
  ``anlagen-stellen``), with the research's expanded words.

Two separate runs would differ already in the decomposition; this way the
only difference is the attachments. A judge reads each report against the
gold fact (``fakt`` in ``eval/cases_anlagen_stellen.json``). The follow-up
loop stays off — it would add its own variance; its attachment tools are
measured with ``--nachfassen``: one run with the flag and the loop on, *nachher*
is its report, *vorher* the same material with today's attachment channel.

    python scripts/eval_anlagen_antworten.py --label erste [--nur id,id] [--richter agy:claude-opus-5-5-medium]

``--satz nutzer`` is the counter-check: the reader questions of
``eval/cases_gold_nutzer.json``, almost none of which has its answer in an
attachment. There the index must not make the report **worse**. Judged with
the prompt and the pass rule of ``scripts/eval_deep_gold.py``. Follow-up
questions are left out (the thorough research takes single questions), and
the set's ``wege`` is ignored: it was built for the fast question, so read
only the difference between the two reports, not the level. Holdout cases are
printed as a sum, never one by one.

Costs: the decomposition and two reports per question on the local key
(about 1.2 ct per question); the judge on the subscription (``agy``, only
public council data and our own gold facts). Results:
``data/eval_gold/anlagen-antworten-<label>.json``.
"""
from __future__ import annotations

import argparse
import json
import os
import re
import sys
import tempfile
import time
import uuid
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

WURZEL = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(WURZEL))
sys.path.insert(0, str(WURZEL / "web" / "backend"))

COUNCIL_DB = os.environ.get("COUNCIL_DB") or str(WURZEL / "data" / "council.sqlite")
GOLD = WURZEL / "eval" / "cases_anlagen_stellen.json"
FRISCH = WURZEL / "eval" / "cases_anlagen_frisch.json"
AUSGABE = WURZEL / "data" / "eval_gold"
#: The same cache as ``eval/anlagen_stellen.py miss-alle`` (scripts may not
#: import eval/): the research's expanded words per question.
BEGRIFFE = AUSGABE / "anlagen_stellen_begriffe.json"


def trifft(text: str, fall: dict, dok: str = "") -> bool:
    """Does the passage carry the gold fact — from a document that may answer?"""
    if fall.get("dok") and not re.search(fall["dok"], dok, re.I):
        return False
    t = " ".join(text.replace("\xad", "").split())
    return any(re.search(rx, t, re.I) for rx in fall["stelle"])


def begriffe(faelle: list[dict]) -> dict[str, str]:
    from council import qa

    cache = json.loads(BEGRIFFE.read_text(encoding="utf-8")) if BEGRIFFE.exists() else {}
    neu = [f for f in faelle if f["question"] not in cache]
    for f in neu:
        facetten = qa.deep_zerlege(f["question"])
        cache[f["question"]] = " ".join(dict.fromkeys(
            " ".join(x["terms"] for x in facetten).split()))[:300]
    if neu:
        BEGRIFFE.parent.mkdir(parents=True, exist_ok=True)
        BEGRIFFE.write_text(json.dumps(cache, ensure_ascii=False, indent=1), encoding="utf-8")
    return cache

RICHTER_PROMPT = """Du prüfst einen Recherche-Bericht über Oldenburger Ratsvorgänge gegen einen handgeprüften Fakt.

FRAGE: {frage}

FAKT (aus einer Anlage der Ratsunterlagen): {fakt}

BERICHT:
<<<
{bericht}
>>>

Steht der Fakt im Bericht? „ja“: der Kern des Fakts (die Zahl, der Grund, die Regel) steht so drin.
„teilweise“: ein Teil davon oder ungenau. „nein“: fehlt, oder der Bericht sagt, er habe es nicht gefunden.
Widerspricht der Bericht dem Fakt (andere Zahl für dieselbe Sache), ist das „falsch“.

Antworte NUR mit JSON: {{"urteil": "ja|teilweise|nein|falsch", "zitat": "kurzes Zitat aus dem Bericht oder leer"}}"""


def _richter(frage: str, fakt: str, bericht: str, modell: str) -> dict:
    prompt = RICHTER_PROMPT.format(frage=frage, fakt=fakt, bericht=bericht[:24000])
    if modell.startswith("agy:"):
        from scripts import abo_richter
        roh = abo_richter.ask(prompt, modell[len("agy:"):])
    else:
        from kern import llm
        roh = llm.chat_complete(model=modell, _feature="quality_judge", temperature=0, max_tokens=400,
                                timeout=120.0, response_format={"type": "json_object"},
                                messages=[{"role": "user", "content": prompt}]).choices[0].message.content
    roh = (roh or "").strip()
    m = re.search(r"\{.*\}", roh, re.S)
    try:
        return json.loads(m.group(0) if m else roh)
    except ValueError:
        return {"urteil": "?", "zitat": roh[:200]}


def _bericht(job, m: dict, anlagen: list[dict]) -> str:
    from council import qa
    return "".join(qa.deep_bericht_stream(
        job.suchfrage, m["candidates"], presse=m.get("press_releases"), debatten=m.get("debates"),
        geld=m.get("money"), planungen=m.get("planning_procedures"), anlagen=anlagen,
        stand=m.get("records_state"), model=job.model))


def _zitiert_stelle(bericht: str, anlagen: list[dict], fall: dict) -> bool:
    """Cites the report an [A<n>] whose text carries the gold passage?"""
    marken = {int(n) for n in re.findall(r"\[A(\d+)\]", bericht)}
    return any(a.get("nr") in marken and trifft(a.get("citation") or "", fall,
                                                f"{a.get('label')} | {a.get('template_title')}")
               for a in anlagen)


def lauf(label: str, nur: str | None, richter: str, gold: Path = GOLD,
         nachfassen: bool = False, max_usd: float = 1.3) -> Path:
    from app import deepresearch

    from council import attachment_passages as ap
    from council import embeddings as emb
    from council import qa
    from council.store import CouncilStore
    from kern import features, llm

    # dev's flags, without the one under test: the old channel runs in _run.
    # With the follow-up loop it is the other way round: the loop only has its
    # attachment tools behind the flag, so *nachher* is the product path whole.
    os.environ["FEATURE_FLAGS"] = ",".join(
        k for k in features.FEATURES if nachfassen or k != "anlagen-stellen")
    faelle = json.loads(gold.read_text(encoding="utf-8"))
    if nur:
        wahl = set(nur.split(","))
        faelle = [f for f in faelle if f["id"] in wahl]
    worte = {} if nachfassen else begriffe(faelle)
    kanal: dict[str, list[dict]] = {}    # the channel's own passages and terms, before the loop
    if nachfassen:
        suche = ap.search

        def mitlesen(store_, question, **k):
            found = suche(store_, question, **k)
            if "terms" in k and question not in kanal:
                kanal[question], worte[question] = found, k["terms"]
            return found

        ap.search = mitlesen
    store = CouncilStore(COUNCIL_DB)
    deepresearch._schreiben_und_abschliessen = lambda job, *a, **k: deepresearch._finish(job)
    out = AUSGABE / f"anlagen-antworten-{label}.json"
    out.parent.mkdir(parents=True, exist_ok=True)
    # Resumable: a run with the same label continues after the last question.
    ergebnisse = json.loads(out.read_text(encoding="utf-8")) if out.exists() else []
    fertig = {e["id"] for e in ergebnisse}
    faelle = [f for f in faelle if f["id"] not in fertig]
    with tempfile.TemporaryDirectory() as tmp:
        ratslotse_db = str(Path(tmp) / "ratslotse.sqlite")
        for f in faelle:
            if llm.session_cost()["usd"] >= max_usd:
                print(f"Kostengrenze {max_usd} $ erreicht — Rest offen.", flush=True)
                break
            job = deepresearch.DeepJob(id=uuid.uuid4().hex, user_id=0, question=f["question"],
                                       model=qa.deep_model_for(False), premium=False, agent=nachfassen)
            deepresearch._run(job, ratslotse_db, str(COUNCIL_DB))
            m = job.material or {}
            if not m.get("candidates"):
                print(f"{f['id']}: kein Material", flush=True)
                continue
            t0 = time.monotonic()
            if nachfassen:
                neu = m.get("attachments") or []
                hits = emb.search_anlagen(store, job.suchfrage, worte.get(job.suchfrage, ""), top_k=6)
                alt = store.anlagen_by_ids([did for did, _s, _c in hits])
                for i, a in enumerate(alt):
                    a["citation"], a["nr"] = {d: c for d, _s, c in hits}.get(a["document_id"], ""), i + 1
            else:
                alt = m.get("attachments") or []
                neu = ap.attachment_rows(store, ap.search(store, job.suchfrage, k=8,
                                                         terms=worte.get(f["question"], ""),
                                                         min_relevance=ap.MIN_RELEVANCE))
                for i, a in enumerate(neu):
                    a["nr"] = i + 1
            sek = round(time.monotonic() - t0, 2)
            zeile: dict = {"id": f["id"], "art": f.get("art"), "suchfrage": job.suchfrage,
                     "suche_s_nachher": sek}
            if nachfassen:
                erste = {p["id"] for p in kanal.get(job.suchfrage, [])}
                dazu = [a for a in neu if a.get("passage_id") not in erste]
                zeile["nachgefasst"] = {"stellen": len(dazu), "goldstelle": any(
                    trifft(a.get("citation") or "", f, f"{a.get('label')} | {a.get('template_title')}")
                    for a in dazu)}
            try:
                with ThreadPoolExecutor(2) as pool:
                    texte = list(pool.map(_bericht, (job, job), (m, m), (alt, neu)))
                    berichte: dict[str, str] = dict(zip(("vorher", "nachher"), texte, strict=True))
                    geprueft = list(pool.map(_richter, [f["question"]] * 2, [f["fakt"]] * 2, texte,
                                             [richter] * 2))
                    urteile: dict[str, dict] = dict(zip(berichte, geprueft, strict=True))
            except Exception as exc:  # noqa: BLE001 — a dropped stream skips the case; rerun continues
                print(f"{f['id']}: übersprungen ({type(exc).__name__})", flush=True)
                if "quota" in str(exc).lower():
                    print("Richter-Kontingent leer — Lauf hält an.", flush=True)
                    break
                continue
            for name, anlagen in (("vorher", alt), ("nachher", neu)):
                bericht, urteil = berichte[name], urteile[name]
                zeile[name] = {
                    "urteil": urteil.get("urteil"), "zitat": urteil.get("zitat"),
                    "stelle_im_prompt": any(trifft(a.get("citation") or "", f,
                                                   f"{a.get('label')} | {a.get('template_title')}")
                                            for a in anlagen),
                    "stelle_zitiert": _zitiert_stelle(bericht, anlagen, f),
                    "anlagen": len(anlagen),
                    "anlagen_zeichen": sum(len((a.get("citation") or "")[:qa.ANLAGEN_ZEICHEN]) for a in anlagen),
                    "bericht_zeichen": len(bericht), "bericht": bericht,
                }
            print(f"{f['id']:32s} vorher {zeile['vorher']['urteil']:10s} nachher {zeile['nachher']['urteil']:10s}"
                  f" [{llm.session_cost()['usd']:.3f} $]", flush=True)
            ergebnisse.append(zeile)
            out.write_text(json.dumps(ergebnisse, ensure_ascii=False, indent=1), encoding="utf-8")
    zusammenfassen(ergebnisse)
    print(f"→ {out}")
    return out


def lauf_nutzer(label: str, nur: str | None, richter: str, max_usd: float) -> Path:
    """The counter-check on the reader questions: two reports per question
    from the same material, judged fact by fact."""
    from app import deepresearch

    from council import attachment_passages as ap
    from council import embeddings as emb
    from council import qa
    from council.store import CouncilStore
    from kern import features, llm
    from scripts import eval_deep_gold as gold

    os.environ["FEATURE_FLAGS"] = ",".join(k for k in features.FEATURES if k != "anlagen-stellen")
    gold.JUDGE_MODEL = richter
    faelle = [f for f in gold.faelle_laden("nutzer") if not f.get("verlauf")]
    if nur:
        faelle = [f for f in faelle if f["id"] in set(nur.split(","))]
    out = AUSGABE / f"anlagen-nutzer-{label}.json"
    out.parent.mkdir(parents=True, exist_ok=True)
    ergebnisse = json.loads(out.read_text(encoding="utf-8")) if out.exists() else []
    fertig = {e["id"] for e in ergebnisse}
    store = CouncilStore(COUNCIL_DB)
    deepresearch._schreiben_und_abschliessen = lambda job, *a, **k: deepresearch._finish(job)
    # The research's own terms: exactly what the flag's path would search with.
    worte: dict[str, str] = {}
    alt_suche = emb.search_anlagen

    def mitlesen(store_, query, expanded, *a, **k):
        worte[query] = expanded
        return alt_suche(store_, query, expanded, *a, **k)

    emb.search_anlagen = mitlesen
    with tempfile.TemporaryDirectory() as tmp, ThreadPoolExecutor(2) as pool:
        for f in faelle:
            if f["id"] in fertig:
                continue
            if llm.session_cost()["usd"] >= max_usd:
                print(f"Kostengrenze {max_usd} $ erreicht — Rest offen.", flush=True)
                break
            try:
                job = deepresearch.DeepJob(id=uuid.uuid4().hex, user_id=0, question=f["question"],
                                           model=qa.deep_model_for(False), premium=False, agent=False)
                deepresearch._run(job, str(Path(tmp) / "ratslotse.sqlite"), str(COUNCIL_DB))
                m = job.material or {}
                if not m.get("candidates"):
                    print("ein Fall ohne Material", flush=True)
                    continue
                alt = m.get("attachments") or []
                t0 = time.monotonic()
                neu = ap.attachment_rows(store, ap.search(store, job.suchfrage, k=8,
                                                         terms=worte.get(job.suchfrage, ""),
                                                         min_relevance=ap.MIN_RELEVANCE))
                sek = round(time.monotonic() - t0, 2)
                for i, a in enumerate(neu):
                    a["nr"] = i + 1
                berichte: dict[str, str] = dict(zip(("vorher", "nachher"),
                                    pool.map(_bericht, (job, job), (m, m), (alt, neu)), strict=True))
                urteile: dict[str, dict] = dict(zip(berichte, pool.map(gold._judge, (f, f), berichte.values()),
                                   strict=True))
            except Exception as exc:  # noqa: BLE001 — skipped cases run again with the same label
                print(f"ein Fall übersprungen ({type(exc).__name__}: {str(exc)[:120]})", flush=True)
                if "quota" in str(exc).lower():   # every further pair would be paid for and lost
                    print("Richter-Kontingent leer — Lauf hält an.", flush=True)
                    break
                continue
            zeile: dict = {"id": f["id"], "art": f.get("art"), "teil": f.get("teil"),
                           "suche_s_nachher": sek}
            for name, anlagen in (("vorher", alt), ("nachher", neu)):
                text = berichte[name]
                zeile[name] = {"wertung": gold._bewerten(f, urteile[name]), "urteil": urteile[name],
                               "anlagen": len(anlagen),
                               "anlagen_zeichen": sum(len((a.get("citation") or "")[:qa.ANLAGEN_ZEICHEN])
                                                      for a in anlagen),
                               "anlagen_zitiert": len(set(re.findall(r"\[A(\d+)\]", text))),
                               "bericht_zeichen": len(text), "bericht": text}
            ergebnisse.append(zeile)
            out.write_text(json.dumps(ergebnisse, ensure_ascii=False, indent=1), encoding="utf-8")
            wer = "(Holdout)" if f.get("teil") == "holdout" else (
                f"{f['id']}: " + " → ".join(f"{zeile[s]['wertung']['abdeckung']:.0%}"
                                            for s in ("vorher", "nachher")))
            print(f"{len(ergebnisse):3d}/{len(faelle)} {wer}  [{llm.session_cost()['usd']:.3f} $]", flush=True)
    zusammenfassen_nutzer(ergebnisse)
    print(f"→ {out}")
    return out


def zusammenfassen_nutzer(ergebnisse: list[dict]) -> None:
    for titel, teil in (("alle", ergebnisse),
                        ("Optimierung", [e for e in ergebnisse if e["teil"] != "holdout"]),
                        ("Holdout", [e for e in ergebnisse if e["teil"] == "holdout"])):
        if not teil:
            continue
        n = len(teil)
        w = {s: [e[s]["wertung"] for e in teil] for s in ("vorher", "nachher")}
        print(f"\n{titel}: {n} Fragen{'':14s}{'vorher':>10s}{'nachher':>10s}")
        for name, wert in (("bestanden", lambda x: sum(z["bestanden"] for z in x)),
                           ("Abdeckung", lambda x: f"{sum(z['abdeckung'] for z in x) / len(x):.1%}"),
                           ("wichtige Fakten", lambda x: f"{sum(z['wichtig'] for z in x) / len(x):.1%}"),
                           ("Verstöße", lambda x: sum(len(z["verstoesse"]) for z in x))):
            print(f"  {name:26s}{wert(w['vorher']):>10}{wert(w['nachher']):>10}")
        for feld in ("anlagen_zeichen", "anlagen_zitiert", "bericht_zeichen"):
            print(f"  {feld:26s}" + "".join(f"{sum(e[s][feld] for e in teil) / n:>10.1f}"
                                            for s in ("vorher", "nachher")))
        paare = list(zip(w["vorher"], w["nachher"], strict=True))
        print(f"  Abdeckung besser {sum(b['abdeckung'] > a['abdeckung'] for a, b in paare)}, "
              f"schlechter {sum(b['abdeckung'] < a['abdeckung'] for a, b in paare)}; "
              f"neu bestanden {sum(b['bestanden'] and not a['bestanden'] for a, b in paare)}, "
              f"neu durchgefallen {sum(a['bestanden'] and not b['bestanden'] for a, b in paare)}")


def zusammenfassen(ergebnisse: list[dict]) -> None:
    n = len(ergebnisse)
    print(f"\n{n} Fragen, je zwei Berichte aus demselben Material\n")
    print(f"{'':28s}{'vorher':>10s}{'nachher':>10s}")
    for schluessel, titel in (("ja", "Fakt im Bericht"), ("teilweise", "teilweise"),
                              ("falsch", "falsch"), ("nein", "fehlt")):
        print(f"{titel:28s}" + "".join(f"{sum(1 for e in ergebnisse if e[s]['urteil'] == schluessel):>10d}"
                                       for s in ("vorher", "nachher")))
    for feld, titel in (("stelle_im_prompt", "Stelle im Prompt"), ("stelle_zitiert", "Stelle zitiert [A]")):
        print(f"{titel:28s}" + "".join(f"{sum(1 for e in ergebnisse if e[s][feld]):>10d}"
                                       for s in ("vorher", "nachher")))
    for feld, titel in (("anlagen_zeichen", "Anlagen-Zeichen im Prompt"), ("bericht_zeichen", "Bericht, Zeichen")):
        print(f"{titel:28s}" + "".join(f"{sum(e[s][feld] for e in ergebnisse) // max(n, 1):>10d}"
                                       for s in ("vorher", "nachher")))
    if nach := [e["nachgefasst"] for e in ergebnisse if "nachgefasst" in e]:
        print(f"Nachfassen: Stellen dazu bei {sum(1 for x in nach if x['stellen'])} Fragen "
              f"({sum(x['stellen'] for x in nach)} Stellen), darunter die Goldstelle bei "
              f"{sum(1 for x in nach if x['goldstelle'])}")
    print(f"{'Suche nachher, s/Frage':28s}{'':>10s}"
          f"{sum(e['suche_s_nachher'] for e in ergebnisse) / max(n, 1):>10.1f}")


def main() -> None:
    ap_ = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap_.add_argument("--label", required=True)
    ap_.add_argument("--nur", default=None, help="nur diese Fälle (ids, durch Komma)")
    ap_.add_argument("--richter", default="agy:claude-opus-5-5-medium")
    ap_.add_argument("--zeig", default=None, help="gespeicherte Ergebnisdatei nur zusammenfassen")
    ap_.add_argument("--satz", choices=("anlagen", "frisch", "nutzer"), default="anlagen",
                     help="frisch: die ungesehenen Anlagen-Fragen; nutzer: die Gegenprobe an den Leserfragen")
    ap_.add_argument("--max-usd", type=float, default=1.3, help="Kostengrenze des Laufs")
    ap_.add_argument("--nachfassen", action="store_true",
                     help="mit der Nachfass-Schleife und ihren Anlagen-Werkzeugen (nicht --satz nutzer)")
    a = ap_.parse_args()
    if a.satz == "nutzer":
        if a.zeig:
            zusammenfassen_nutzer(json.loads(Path(a.zeig).read_text(encoding="utf-8")))
        else:
            lauf_nutzer(a.label, a.nur, a.richter, a.max_usd)
        return
    if a.zeig:
        zusammenfassen(json.loads(Path(a.zeig).read_text(encoding="utf-8")))
        return
    lauf(a.label, a.nur, a.richter, FRISCH if a.satz == "frisch" else GOLD, a.nachfassen, a.max_usd)


if __name__ == "__main__":
    main()
