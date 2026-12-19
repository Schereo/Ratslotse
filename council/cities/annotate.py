"""Einen Annotator über den Bestand laufen lassen.

Drei Dinge, die der Probelauf gelehrt hat und die hier fest eingebaut sind:

1. **Modelle lassen in Batches Einträge aus.** Ein Lauf über 45 Vorlagen
   lieferte 33. Deshalb gibt es einen Nachlauf, der die Ausgelassenen einzeln
   nachreicht.
2. **Antworten kommen nicht immer als reines JSON.** Mal mit ```json-Zaun, mal
   mit führendem Leerzeichen, mal mit Vorrede. Der Parser probiert drei Wege,
   bevor er aufgibt.
3. **Eine leere Antwort ist kein Fehler des Servers, sondern ein zu knappes
   Token-Budget.** Sie kommt mit Status 200. Ein Batch, der so scheitert, darf
   den Lauf nicht abbrechen — er landet im Nachlauf.

Geschrieben wird aus **einem** Thread: Die Aufrufe laufen parallel, die
Datenbank sieht genau einen Schreiber.
"""
from __future__ import annotations

import hashlib
import json
import logging
import re
import threading
import time
from collections.abc import Iterator, Sequence
from concurrent.futures import ThreadPoolExecutor
from typing import Any

from pydantic import ValidationError

from council.cities.annotators import LLM_TIMEOUT_S, USABLE, Annotator
from council.cities.store import CitiesStore
from council.topics import POLICY_FIELDS
from kern import llm, prompts
from kern.stopp import Grund, Stopp

logger = logging.getLogger("council.cities.annotate")

#: Wie viele Aufrufe gleichzeitig unterwegs sind. Zwölf waren im Probelauf der
#: Punkt, an dem OpenRouter nicht mehr schneller wurde.
WORKERS = 8


def field_list() -> str:
    """Die Themenfelder für den Prompt — dieselben wie in Oldenburg.

    Eine eigene Liste für fremde Städte wäre der sichere Weg, den Vergleich
    unmöglich zu machen.
    """
    return "\n".join(f'- {k}: {label} — {desc}' for k, (label, desc) in POLICY_FIELDS.items())


def parse_json(content: str) -> dict:
    """Modellantwort zu einem dict — auch wenn sie nicht sauber ankommt.

    Gibt **immer** ein Objekt zurück oder wirft. Eine Liste an der Wurzel ist
    gültiges JSON und wäre bis hierher durchgerutscht; der Aufrufer greift
    danach mit ``.get`` zu und stürbe an einer Stelle, die nichts mehr über
    die Ursache weiß.
    """
    text = (content or "").strip()
    if not text:
        raise ValueError("leere Antwort (meist: Token-Budget beim Denken verbraucht)")
    for kandidat in _kandidaten(text):
        try:
            daten = json.loads(kandidat)
        except ValueError:
            continue
        if isinstance(daten, dict):
            return daten
    raise ValueError(f"unlesbare Antwort: {text[:120]!r}")


def call_cost(antwort: Any) -> float:
    """Was DIESER Aufruf gekostet hat (OpenRouters ``usage.cost``, USD).

    **Vor dem Lesen der Antwort abrechnen, nicht danach.** Eine leere oder
    unlesbare Antwort ist bezahlt wie jede andere — bei einem Aufruf, der sich
    festgedacht hat, sogar am teuersten. Bis 11/2026 stand die Abrechnung an
    jeder Aufrufstelle hinter ``parse_json``; wer dort scheiterte, kostete
    nichts. Im Wochenlauf vom 09.11.2026 meldete der Lauf 2,02 $ und hielt an
    seiner Grenze von 2 $ an — ``llm_usage`` zeigte 2,89 $.
    """
    verbrauch = getattr(antwort, "usage", None)
    return float(getattr(verbrauch, "cost", 0) or 0) if verbrauch else 0.0


def _kandidaten(text: str) -> Iterator[str]:
    """Der Text selbst, ohne Zaun, und der erste geschweifte Block darin."""
    yield text
    if text.startswith("```"):
        ohne = text.strip("`").strip()
        if ohne[:4].lower() == "json":
            ohne = ohne[4:].strip()
        yield ohne
    treffer = re.search(r"\{.*\}", text, re.S)
    if treffer:
        yield treffer.group(0)


def source_hash(paper: dict, text: str | None, ann: Annotator) -> str:
    """Woraus die Annotation entstanden ist.

    Ändert sich einer der Bestandteile — Titel, Datum, Art, Textanfang, die
    Fassung des Annotators oder sein Prompt —, gilt die alte Annotation als
    veraltet und der nächste Lauf rechnet sie neu. Alles andere bleibt liegen;
    genau das macht einen Wochenlauf billig.
    """
    teile = [
        paper.get("name") or "", paper.get("date") or "", paper.get("paper_type_raw") or "",
        (text or "")[:ann.input_chars], ann.version,
        prompts.get(ann.prompt_system)[:200],
    ]
    return hashlib.sha256("␟".join(teile).encode("utf-8")).hexdigest()


def batch_text(rows: Sequence[dict], texte: dict[str, str], ann: Annotator) -> str:
    zeilen = []
    for r in rows:
        text = (texte.get(r["id"]) or "").replace("\n", " ")[:ann.input_chars]
        zeilen.append(
            f"id {r['id']}\n"
            f"  Stadt: {r['body_id']}\n"
            f"  Art: {r.get('paper_type_raw') or r.get('kind')}\n"
            f"  Datum: {r.get('date') or 'unbekannt'}\n"
            f"  Titel: {r.get('name')}\n"
            f"  Text: {text}")
    return "\n\n".join(zeilen)


def run(main: CitiesStore, ann: Annotator, body_id: str | None = None,
        limit: int | None = None, workers: int = WORKERS,
        stopp: Stopp | None = None, nur_neu: bool = False) -> dict:
    """Alles annotieren, was noch keine oder eine veraltete Annotation hat.

    ``stopp`` wird an jeder Stapelgrenze gefragt (s. ``kern/stopp.py``): Wartet
    ein Deploy oder ist die Frist um, hört der Lauf auf und behält, was schon
    geschrieben ist. ``nur_neu`` lässt aus, was nur wegen eines
    Versionssprungs offen ist — das ist ein Backfill und kein Wochenlauf.
    """
    # Fenster und Vorlagenarten je Stadt — eine Regel, drei Aufrufer
    # (hier, `fit.candidates_for`, und der Bericht in `cities_backfill`).
    from council.cities import auswahl
    f = auswahl.fenster(body_id)
    kandidaten = auswahl.papiere(main, body_id)
    if ann.only_usable:
        # Manche Fragen stellen sich an einem Bebauungsplan gar nicht. Der
        # Filter ist derselbe wie bei `fit.candidates_for` — eine Regel, zwei
        # Aufrufer; ein zweites `transfer in USABLE` woanders liefe irgendwann
        # auseinander.
        uebertragbar = main.annotations_for("classify", "2")
        kandidaten = [p for p in kandidaten
                      if (uebertragbar.get(p["id"]) or {}).get("transfer") in USABLE]
    texte = {p["id"]: (main.text_for_paper(p["id"]) or "") for p in kandidaten}
    hashes = {p["id"]: source_hash(p, texte.get(p["id"]), ann) for p in kandidaten}

    offen = main.annotations_missing("paper", ann.key, ann.version, body_id=body_id,
                                     source_hashes=hashes,
                                     since=f.since, kinds=f.kinds,
                                     nur_neu=nur_neu)
    # Nur, was die Auswahl zugelassen hat. Über ALLE Städte (``body_id`` leer)
    # hat ``fenster`` kein gemeinsames Fenster, und die Abfrage oben lieferte
    # dann jede Vorlage ohne Urteil — gemessen am 03.10.2026 20.321, darunter
    # Hannovers Anfragen und alles vor 2023, die die Auswahl gerade
    # ausgeschlossen hat. Der Wochenlauf hätte davon 3.000 eingeordnet.
    offen = [p for p in offen if p["id"] in hashes]
    if limit:
        offen = offen[:limit]
    if not offen:
        return {"annotated": 0, "errors": 0, "cost_usd": 0.0, "seconds": 0}

    logger.info("%s/%s: %s Vorlagen einzuordnen", ann.key, ann.version, len(offen))
    # Jeder Annotator füllt seine eigenen Platzhalter; `render` ignoriert, was
    # sein Prompt nicht kennt. `classify` braucht die Themenfelder, `effort`
    # den Oldenburg-Steckbrief — ohne ihn hielte es die VWG für ein Amt.
    from council.cities.evidence import OLDENBURG_STECKBRIEF
    system = prompts.render(ann.prompt_system, fields=field_list(),
                            steckbrief=OLDENBURG_STECKBRIEF)
    sperre = threading.Lock()
    stand = {"annotated": 0, "errors": 0, "cost_usd": 0.0,
             "prompt_tokens": 0, "completion_tokens": 0}
    t0 = time.time()

    def einen_batch(chunk: list[dict]) -> tuple[list[tuple[str, dict, float]], list[str], str | None]:
        """Ein Batch ans Modell — **ohne** die Datenbank anzufassen.

        Gibt zurück: die geprüften Ergebnisse, die ausgelassenen ids und einen
        Fehlertext. Geschrieben wird ausschließlich im Hauptthread: Eine
        SQLite-Verbindung gehört dem Thread, der sie geöffnet hat, und ein
        Schreibversuch von anderswo wirft — was die Tests hier gefunden haben.
        """
        erwartet = {r["id"] for r in chunk}
        try:
            extra = {}
            antwort = llm.chat_complete(
                model=ann.model, response_format={"type": "json_object"},
                messages=[{"role": "system", "content": system},
                          {"role": "user", "content":
                              prompts.render(ann.prompt_user,
                                             items=batch_text(chunk, texte, ann))}],
                temperature=ann.temperature, **ann.token_args(),
                # Ohne Frist hing am 03.10.2026 ein einzelner Aufruf über zehn
                # Minuten und hielt den ganzen Lauf fest — dieselbe Lehre wie
                # bei `fit`, `idea_fit` und `reason`.
                extra_body=extra, timeout=LLM_TIMEOUT_S, _feature=ann.feature,
                _tarif="flex", _ersatz=llm.ersatz_fuer(ann.model))
        except Exception as e:  # noqa: BLE001 — ein Batch, nicht der Lauf
            return [], sorted(erwartet), f"{type(e).__name__}: {str(e)[:120]}"

        # Erst abrechnen, dann lesen (s. `call_cost`).
        verbrauch = getattr(antwort, "usage", None)
        kosten = call_cost(antwort)
        with sperre:
            if verbrauch:
                stand["prompt_tokens"] += verbrauch.prompt_tokens or 0
                stand["completion_tokens"] += verbrauch.completion_tokens or 0
                stand["cost_usd"] += kosten
        if stopp is not None:
            stopp.ausgeben(kosten)
        try:
            daten = parse_json(antwort.choices[0].message.content or "")
        except Exception as e:  # noqa: BLE001 — ein Batch, nicht der Lauf
            return [], sorted(erwartet), f"{type(e).__name__}: {str(e)[:120]}"

        fertig: list[tuple[str, dict, float]] = []
        ergebnisse = daten.get("results")
        for eintrag in ergebnisse if isinstance(ergebnisse, list) else []:
            # Gemessen am Bestandslauf: Ein Batch kam als Liste von Strings
            # zurück statt als Liste von Objekten. Der Zugriff warf im
            # Arbeitsthread, `pool.map` reichte das weiter — und riss den
            # ganzen Lauf um, nach 520 von 619 Batches.
            if not isinstance(eintrag, dict):
                continue
            kennung = str(eintrag.get("id", ""))
            if kennung not in erwartet:
                continue      # halluzinierte id — verwerfen
            try:
                nutzlast = ann.payload.model_validate(
                    {k: v for k, v in eintrag.items() if k != "id"})
            except ValidationError as e:
                logger.info("Antwort passt nicht zur Form (%s): %s", kennung, str(e)[:120])
                continue
            fertig.append((kennung, nutzlast.model_dump(), kosten / max(len(chunk), 1)))
        return fertig, sorted(erwartet - {k for k, _, _ in fertig}), None

    def schreiben(ergebnisse: list[tuple[str, dict, float]]) -> None:
        """Der EINE Schreiber — im Hauptthread, in einer Transaktion."""
        if not ergebnisse:
            return
        with main.transaction():
            for kennung, nutzlast, kosten in ergebnisse:
                main.put_annotation("paper", kennung, ann.key, ann.version, nutzlast,
                                    hashes.get(kennung, ""), model=ann.model,
                                    cost_usd=kosten)
        stand["annotated"] += len(ergebnisse)

    chunks = [offen[i:i + ann.batch_size] for i in range(0, len(offen), ann.batch_size)]
    ausgelassen: list[str] = []
    abbruch: Grund | None = None
    with ThreadPoolExecutor(workers) as pool:
        for n, (fertig, fehlend, fehler) in enumerate(pool.map(einen_batch, chunks), 1):
            schreiben(fertig)
            ausgelassen += fehlend
            if fehler:
                stand["errors"] += 1
                logger.info("Batch gescheitert: %s", fehler)
            if n % 20 == 0:
                logger.info("  %s/%s Batches · %.0fs · $%.4f",
                            n, len(chunks), time.time() - t0, stand["cost_usd"])
            abbruch = stopp.grund() if stopp else None
            if abbruch:
                # `pool.map` reicht ALLE Stapel sofort ein. Ohne
                # `cancel_futures` liefe der Rest trotzdem zu Ende, und das
                # Aufhören dauerte genauso lange wie das Weitermachen — dann
                # wäre für einen wartenden Deploy nichts gewonnen. Die bereits
                # LAUFENDEN Stapel (höchstens `workers`) werden noch fertig;
                # ihr Ergebnis geht verloren, ihr Geld ist ausgegeben. Der
                # Preis ist gemessen klein: acht Stapel gegen Stunden.
                pool.shutdown(wait=False, cancel_futures=True)
                break

    if abbruch:
        stand[f"abgebrochen_{abbruch.schluessel}"] = 1
        logger.info("%s/%s: %s", ann.key, ann.version, abbruch.text)
        stand["seconds"] = round(time.time() - t0)
        stand["skipped"] = len(ausgelassen)
        return stand

    # Nachlauf: Was das Modell ausgelassen hat, einzeln nachreichen. Im
    # Probelauf betraf das bis zu einem Viertel der Einträge.
    if ausgelassen:
        logger.info("Nachlauf für %s ausgelassene", len(ausgelassen))
        nach_id = {p["id"]: p for p in offen}
        einzeln = [[nach_id[i]] for i in ausgelassen if i in nach_id]
        with ThreadPoolExecutor(workers) as pool:
            for fertig, _fehlend, _fehler in pool.map(einen_batch, einzeln):
                schreiben(fertig)

    stand["seconds"] = round(time.time() - t0)
    stand["skipped"] = len(ausgelassen)
    logger.info("%s fertig: %s Stück, $%.4f, %ss",
                ann.key, stand["annotated"], stand["cost_usd"], stand["seconds"])
    return stand
