"""Chunks, Embeddings, Volltextindex und Nachbarschaften über Städte hinweg.

**Was hier entsteht, ist der eigentliche Vergleich.** Erst wenn ein
Oldenburger Beschluss und ein Osnabrücker Antrag im selben Vektorraum liegen,
kann der eine den anderen finden — und zwar in beide Richtungen: „Was haben
andere zu unserer Sache gemacht?" und „Was haben wir, was andere nicht haben?"
sind dieselbe Nachbarschaftsabfrage mit vertauschten Rollen.

**Das Modell steht im Schlüssel.** ``chunk_embeddings`` und
``object_embeddings`` sind auf ``(…, model)`` eindeutig, ``neighbors``
ebenfalls. So liegt ein besseres Modell neben dem heutigen, und ein Eval
vergleicht beide, bevor eins gewinnt — statt dass ein Wechsel den alten Index
löscht.

**fastembed ist bewusst keine Web-Abhängigkeit** (Wurzel-``CLAUDE.md``): Der
Import steht in den Funktionen, und nur Cron und Ops-Skripte rufen sie. Der
Web-Dienst liest ausschließlich die fertigen Tabellen.
"""
from __future__ import annotations

import hashlib
import json
import logging
import os
import time

from typing import TYPE_CHECKING

from council.cities.store import CitiesStore, text_hash

if TYPE_CHECKING:      # numpy ist zur Laufzeit erst im Cron da, nicht im Web
    import numpy as np

logger = logging.getLogger("council.cities.index")

#: Dasselbe Modell wie für die Oldenburger Beschlüsse — sonst lägen die beiden
#: Bestände in verschiedenen Räumen und könnten einander nicht finden.
EMBED_MODEL = os.environ.get("COUNCIL_EMBED_MODEL",
                             "sentence-transformers/paraphrase-multilingual-MiniLM-L12-v2")

CHUNK_SIZE = 1100
CHUNK_OVERLAP = 120
MAX_CHUNKS = 8
#: Kürzer als das ist ein Fenster nur Score-Verwässerung — außer es ist das
#: einzige (dieselbe Überlegung wie in ``council/embeddings.py``).
MIN_CHUNK_CHARS = 200

#: Ab dieser Ähnlichkeit gilt ein Papier als Nachbar. Der Median der
#: Ähnlichkeit zweier beliebiger deutscher Verwaltungstexte liegt bei 0,70
#: (Probelauf, gemessen) — die Schwelle trennt also nicht Themen, sondern nur
#: offensichtlich Unverwandtes ab. Was wirklich zusammengehört, entscheidet die
#: Reihenfolge, nicht die Schwelle.
#:
#: **Die Zahl gilt für DIESES Modell.** Ein anderes verschiebt die ganze
#: Skala, ohne mehr zu finden: ``paraphrase-multilingual-mpnet-base-v2``
#: (768 Dimensionen) legte am selben Bestand 20.523 von 47.372 Kanten über
#: 0,85, wo das heutige Modell 233 hat (gemessen 08.09.2026,
#: ``scripts/cities_modellvergleich.py``). Wer das Modell wechselt, misst die
#: Schwellen neu — hier UND in der Anzeige
#: (``ELSEWHERE_MIN_SCORE``, ``evidence.MIN_NEIGHBOR_SCORE``).
NEIGHBOR_MIN_SCORE = 0.55
NEIGHBOR_TOP_K = 8
_NEIGHBOR_ALGO = "v1"
_NEAR_EPS = 1e-4


def chunk(text: str) -> list[tuple[int, str, int, int]]:
    """``(index, text, start, ende)`` — überlappende Fenster über den Volltext."""
    sauber = (text or "").strip()
    if not sauber:
        return []
    out: list[tuple[int, str, int, int]] = []
    schritt = CHUNK_SIZE - CHUNK_OVERLAP
    for start in range(0, len(sauber), schritt):
        stueck = sauber[start:start + CHUNK_SIZE]
        beschnitten = stueck.strip()
        if beschnitten and (len(beschnitten) >= MIN_CHUNK_CHARS or start == 0):
            out.append((len(out), beschnitten, start, start + len(stueck)))
        if len(out) >= MAX_CHUNKS:
            break
    return out


def object_text(paper: dict, annotation: dict | None, text: str | None) -> str:
    """Der Text, aus dem der Objektvektor entsteht.

    Titel plus die Zusammenfassung des Modells plus das Instrument — dieselbe
    Form wie im Probelauf, damit die dort gemessenen Nachbarschaften
    vergleichbar bleiben. Ohne Annotation tritt der Textanfang an ihre Stelle.
    """
    teile = [paper.get("name") or ""]
    if annotation:
        teile += [annotation.get("summary") or "", annotation.get("instrument") or ""]
    elif text:
        teile.append(text[:400])
    return " ".join(t for t in teile if t).strip()[:600]


def _embed(texte: list[str]) -> np.ndarray:
    """L2-normierte Vektoren — Skalarprodukt ist damit der Kosinus."""
    from council.embeddings import embed  # lazy: fastembed ist keine Web-Abhängigkeit
    return embed(texte)


def build_chunks(main: CitiesStore, body_id: str | None = None,
                 limit: int | None = None) -> int:
    """Volltexte in Fenster schneiden — für alles, was noch keine hat."""
    n = 0
    with main.transaction():
        for datei in main.files_with_text(body_id=body_id, limit=limit):
            text = main.text_for_file_any(datei["id"])
            if not text:
                continue
            stuecke = chunk(text)
            if not stuecke:
                continue
            vorhandene = {c["chunk_idx"]: c["text_hash"] for c in main.chunks_for_file(datei["id"])}
            if all(vorhandene.get(i) == text_hash(t) for i, t, _s, _e in stuecke) \
                    and len(vorhandene) == len(stuecke):
                continue
            main.put_chunks(datei["id"], stuecke)
            n += len(stuecke)
    return n


def embed_chunks(main: CitiesStore, model: str = EMBED_MODEL,
                 batch: int = 256, limit: int | None = None) -> int:
    """Vektoren für alle Chunks, denen dieses Modell noch fehlt."""
    offen = main.chunks_without_embedding(model, limit)
    if not offen:
        return 0
    logger.info("%s Chunks einzubetten", len(offen))
    n = 0
    for start in range(0, len(offen), batch):
        block = offen[start:start + batch]
        vektoren = _embed([c["chunk_text"] for c in block])
        main.put_chunk_embeddings([
            (c["file_id"], c["chunk_idx"], model, c["text_hash"], vektoren[i].tobytes())
            for i, c in enumerate(block)])
        n += len(block)
        if start and start % (batch * 8) == 0:
            logger.info("  %s/%s", n, len(offen))
    return n


def embed_objects(main: CitiesStore, model: str = EMBED_MODEL,
                  body_id: str | None = None, batch: int = 256) -> int:
    """Ein Vektor je Papier — die Ebene, auf der Nachbarschaften entstehen."""
    from council.cities.annotators import get as get_annotator

    ann = get_annotator("classify")
    papiere = main.papers(body_id=body_id)
    annotationen = main.annotations_for(ann.key, ann.version)
    bekannt = main.object_embedding_hashes(model)

    offen: list[tuple[str, str, str]] = []   # (id, text, hash)
    for p in papiere:
        ann_payload = annotationen.get(p["id"])
        volltext = None if ann_payload else main.text_for_paper(p["id"])
        text = object_text(p, ann_payload, volltext)
        if not text:
            continue
        h = text_hash(text)
        if bekannt.get(p["id"]) != h:
            offen.append((p["id"], text, h))
    if not offen:
        return 0

    logger.info("%s Objektvektoren", len(offen))
    for start in range(0, len(offen), batch):
        block = offen[start:start + batch]
        vektoren = _embed([t for _i, t, _h in block])
        with main.transaction():
            for i, (kennung, _t, h) in enumerate(block):
                main.put_object_embedding("paper", kennung, model, h, vektoren[i].tobytes())
    return len(offen)


def build_fts(main: CitiesStore, body_id: str | None = None) -> int:
    """Volltextindex über Titel, Aktenzeichen, Text und Zusammenfassung."""
    from council.cities.annotators import get as get_annotator

    ann = get_annotator("classify")
    annotationen = main.annotations_for(ann.key, ann.version)
    n = 0
    papiere = main.papers(body_id=body_id)
    # **Nur, was sich geändert hat.** Bis 10/2026 schrieb jeder Lauf den
    # ganzen Index neu, und das Löschen einer Zeile sucht in einer FTS5-Tabelle
    # über eine Nicht-Schlüssel-Spalte die ganze Tabelle ab: Oldenburg allein
    # (6.464 Vorlagen) brauchte am 03.10.2026 22 Minuten, alle 60.000 knapp
    # eine Stunde — für einen täglichen Lauf, der fast nichts Neues hat. Der
    # Fingerabdruck (Titel, Aktenzeichen, Zusammenfassung, Textlänge) kostet
    # eine Abfrage; eine Textänderung ohne Längenänderung bleibt bis zur
    # nächsten Änderung liegen — für eine Volltextsuche verschmerzbar.
    vorhanden = main.fts_fingerprints(body_id)
    for start in range(0, len(papiere), 500):
        with main.transaction():
            for p in papiere[start:start + 500]:
                a = annotationen.get(p["id"]) or {}
                text = main.text_for_paper(p["id"])
                abdruck = (p["name"] or "", p.get("reference") or "", a.get("summary") or "",
                           len((text or "")[:20000]))
                if vorhanden.get(p["id"]) == abdruck:
                    continue
                main.fts_upsert(p["id"], p["body_id"], p["name"], p.get("reference"),
                                text, a.get("summary"))
                n += 1
    return n


def _parse_neighbor_marker(raw: str | None) -> dict | None:
    if not raw:
        return None
    try:
        data = json.loads(raw)
    except (ValueError, TypeError):
        return None
    return data if isinstance(data, dict) else None


def _top_k_row(scores_row: np.ndarray, self_idx: int, ids: list[str],
               stadt_ids: np.ndarray, top_k: int, min_score: float,
               cross_body_only: bool) -> list[tuple[str, str, float]]:
    import numpy as np

    if top_k <= 0:
        return []
    row = scores_row.copy()
    row[self_idx] = -np.inf
    if cross_body_only:
        row[stadt_ids == stadt_ids[self_idx]] = -np.inf
    cand = np.flatnonzero(row >= min_score)
    if cand.size == 0:
        return []
    if cand.size <= top_k:
        chosen = sorted(cand.tolist(), key=lambda j: (-float(row[j]), j))
    elif cand.size <= 4096:
        chosen = sorted(cand.tolist(), key=lambda j: (-float(row[j]), j))[:top_k]
    else:
        cand_scores = row[cand]
        thr = float(np.partition(cand_scores, cand.size - top_k)[cand.size - top_k])
        above = cand[cand_scores > thr].tolist()
        eq = sorted(cand[cand_scores == thr].tolist())
        above.sort(key=lambda j: (-float(row[j]), j))
        chosen = (above + eq)[:top_k]
    return [("paper", ids[j], float(row[j])) for j in chosen]


def build_neighbors(main: CitiesStore, model: str = EMBED_MODEL,
                    top_k: int = NEIGHBOR_TOP_K,
                    min_score: float = NEIGHBOR_MIN_SCORE,
                    cross_body_only: bool = True) -> int:
    """Für jedes Papier die nächsten Papiere ANDERER Städte.

    **Warum nur fremde.** Diese Tabelle beantwortet genau eine Frage: „Was
    haben andere zu dieser Sache gemacht?" Nachbarn in derselben Stadt
    beantworten sie nicht — und sie verdrängen die fremden aus den besten
    acht: Gemessen am Bestand zeigten 3.830 von 5.596 Oldenburger Kanten auf
    Oldenburg selbst, sodass manche Vorlage gar keinen fremden Nachbarn
    behielt. Ähnlichkeit innerhalb Oldenburgs rechnet ohnehin
    ``scripts/embed_decisions.py`` in die Rats-Datenbank.

    Drei exakte Modi mit identischem Ergebnis (deterministische Gleichstands-
    auflösung nach ``(-score, idx)``):
    - Modus 0: unveränderter Bestand → überspringen.
    - Modus 1: kleine Änderung (≤ max(500, 5 %)) → exaktes inkrementelles Update.
    - Modus 2: Erstlauf, Parameterwechsel, große Änderung oder fehlender
      Abschlussmarker → blockweiser Vollneuaufbau.
    """
    import numpy as np

    marker_key = f"neighbors_complete:{model}"
    marker_params = {
        "top_k": int(top_k),
        "min_score": float(min_score),
        "cross_body_only": bool(cross_body_only),
        "algo": _NEIGHBOR_ALGO,
    }
    ids, bodies, puffer = main.object_embeddings(model)
    marker_payload = json.dumps({**marker_params, "count": len(ids)}, sort_keys=True)

    if len(ids) < 2:
        prev_state = main.neighbor_state(model)
        cur_small: dict[str, tuple[str, str]] = {}
        if len(ids) == 1:
            cur_small[ids[0]] = (bodies[0], hashlib.sha256(puffer).hexdigest()[:16])
        existing_sources = list(main.neighbor_thresholds(model, "paper"))
        if existing_sources or prev_state != cur_small or main.meta_get(marker_key) != marker_payload:
            main.meta_delete(marker_key)
            if existing_sources:
                main.delete_neighbors_for_sources(model, "paper", existing_sources)
            with main.transaction():
                main.replace_neighbor_state(
                    model, [(oid, b, h) for oid, (b, h) in cur_small.items()])
                main.meta_set(marker_key, marker_payload)
        return 0

    matrix = np.frombuffer(puffer, dtype="float32").reshape(len(ids), -1)
    dim = matrix.shape[1]
    row_bytes = dim * 4
    view = memoryview(puffer)
    cur_state = {
        ids[i]: (
            bodies[i],
            hashlib.sha256(view[i * row_bytes:(i + 1) * row_bytes]).hexdigest()[:16],
        )
        for i in range(len(ids))
    }
    unique_bodies = {b: idx for idx, b in enumerate(sorted(set(bodies)))}

    prev_marker = _parse_neighbor_marker(main.meta_get(marker_key))
    prev_state = main.neighbor_state(model)
    marker_valid = (
        prev_marker is not None
        and prev_marker.get("top_k") == marker_params["top_k"]
        and prev_marker.get("min_score") == marker_params["min_score"]
        and prev_marker.get("cross_body_only") == marker_params["cross_body_only"]
        and prev_marker.get("algo") == marker_params["algo"]
        and prev_marker.get("count") == len(prev_state)
    )

    # Modus 0 — unveränderter Bestand überspringen.
    if marker_valid and prev_state == cur_state:
        existing_edges = main.neighbor_count(model)
        if existing_edges > 0 or (cross_body_only and len(unique_bodies) < 2):
            logger.info("Nachbarschaften unverändert (%s Papiere) — übersprungen", len(ids))
            return existing_edges

    stadt_ids = np.array([unique_bodies[b] for b in bodies], dtype=np.int32)
    removed = sorted(set(prev_state) - set(cur_state)) if marker_valid else []
    delta_ids = [oid for oid in ids if prev_state.get(oid) != cur_state[oid]] if marker_valid else []
    max_delta = max(500, int(0.05 * len(ids)))

    # Modus 1 — exaktes inkrementelles Update.
    if (
        marker_valid
        and prev_state
        and top_k > 0
        and 0 < len(delta_ids) + len(removed) <= max_delta
    ):
        t0 = time.time()
        pos = {oid: i for i, oid in enumerate(ids)}
        delta_set = set(delta_ids)
        dirty_targets = sorted(delta_set | set(removed))

        # Abschlussmarker vor dem ersten Schreibzugriff entfernen (Absturzsicherheit).
        main.meta_delete(marker_key)

        affected_ids = (
            main.neighbors_referencing(model, "paper", dirty_targets)
            - delta_set
            - set(removed)
        )
        thresholds = main.neighbor_thresholds(model, "paper")

        if removed:
            main.delete_neighbors_for_sources(model, "paper", removed)

        skip_mask = np.zeros(len(ids), dtype=bool)
        for oid in delta_ids:
            skip_mask[pos[oid]] = True
        for oid in affected_ids:
            if oid in pos:
                skip_mask[pos[oid]] = True

        thresh_array = np.full(len(ids), -np.inf, dtype=np.float32)
        for oid, (cnt, min_sc) in thresholds.items():
            if cnt >= top_k and oid in pos:
                thresh_array[pos[oid]] = np.float32(min_sc - _NEAR_EPS)
        floor = np.maximum(np.float32(min_score - _NEAR_EPS), thresh_array)

        cand_hits: dict[int, list[tuple[int, float]]] = {}
        for start in range(0, len(delta_ids), 256):
            sub_ids = delta_ids[start:start + 256]
            sub_idx = [pos[oid] for oid in sub_ids]
            block = matrix[sub_idx] @ matrix.T

            zeilen: list[tuple[str, list[tuple[str, str, float]]]] = []
            for local_i, d_idx in enumerate(sub_idx):
                treffer = _top_k_row(
                    block[local_i], d_idx, ids, stadt_ids,
                    top_k, min_score, cross_body_only,
                )
                zeilen.append((ids[d_idx], treffer))
            main.replace_neighbors_batch(model, "paper", zeilen)

            cand_rows = np.flatnonzero((~skip_mask) & (block.max(axis=0) >= floor))
            if cand_rows.size == 0:
                continue
            sub_scores = block[:, cand_rows].T.copy()
            if cross_body_only:
                sub_cities = stadt_ids[sub_idx]
                sub_scores[stadt_ids[cand_rows, None] == sub_cities[None, :]] = -np.inf
            for row_pos, j in enumerate(cand_rows.tolist()):
                scores_j = sub_scores[row_pos]
                hit_cols = np.flatnonzero(scores_j >= min_score - _NEAR_EPS)
                if hit_cols.size == 0:
                    continue
                if float(scores_j[hit_cols].max()) < float(thresh_array[j]):
                    continue
                hits = cand_hits.setdefault(j, [])
                for col in hit_cols.tolist():
                    hits.append((sub_idx[col], float(scores_j[col])))

        merge_hits: dict[str, list[tuple[int, float]]] = {}
        for j, hits in cand_hits.items():
            oid = ids[j]
            cnt, min_ex = thresholds.get(oid, (0, -np.inf))
            if any(abs(sc - min_score) <= _NEAR_EPS for _d, sc in hits):
                affected_ids.add(oid)
                continue
            if cnt >= top_k and any(abs(sc - min_ex) <= _NEAR_EPS for _d, sc in hits):
                affected_ids.add(oid)
                continue
            valid = [(d_idx, sc) for d_idx, sc in hits if sc >= min_score]
            if not valid:
                continue
            if cnt < top_k or max(sc for _d, sc in valid) > min_ex:
                merge_hits[oid] = valid

        merge_batch: list[tuple[str, list[tuple[str, str, float]]]] = []
        if merge_hits:
            existing_map = main.neighbors_for_sources(model, "paper", list(merge_hits))
            for oid, valid in merge_hits.items():
                existing = existing_map.get(oid, [])
                if any(b_id not in pos for _bk, b_id, _sc in existing):
                    affected_ids.add(oid)
                    continue
                if any(
                    abs(sc - ex_sc) <= _NEAR_EPS
                    for _d, sc in valid
                    for _bk, _bid, ex_sc in existing
                ):
                    affected_ids.add(oid)
                    continue
                by_bid: dict[str, tuple[str, float]] = {
                    b_id: (b_kind, sc) for b_kind, b_id, sc in existing
                }
                for d_idx, sc in valid:
                    by_bid[ids[d_idx]] = ("paper", sc)
                ordered = sorted(by_bid.items(), key=lambda kv: (-kv[1][1], pos[kv[0]]))[:top_k]
                merge_batch.append((oid, [(bk, b_id, sc) for b_id, (bk, sc) in ordered]))
            for start in range(0, len(merge_batch), 256):
                main.replace_neighbors_batch(model, "paper", merge_batch[start:start + 256])

        affected_list = sorted(oid for oid in affected_ids if oid in pos)
        for start in range(0, len(affected_list), 256):
            sub_ids = affected_list[start:start + 256]
            sub_idx = [pos[oid] for oid in sub_ids]
            block = matrix[sub_idx] @ matrix.T
            zeilen = []
            for local_i, row_i in enumerate(sub_idx):
                treffer = _top_k_row(
                    block[local_i], row_i, ids, stadt_ids,
                    top_k, min_score, cross_body_only,
                )
                zeilen.append((ids[row_i], treffer))
            main.replace_neighbors_batch(model, "paper", zeilen)

        upserts = [(oid, cur_state[oid][0], cur_state[oid][1]) for oid in delta_ids]
        with main.transaction():
            main.update_neighbor_state(model, upserts, removed)
            main.meta_set(marker_key, marker_payload)

        total_edges = main.neighbor_count(model)
        logger.info(
            "Nachbarschaften inkrementell: %s geändert/neu, %s entfernt, "
            "%s gemergt, %s neu gerechnet -> %s Kanten in %.1fs",
            len(delta_ids), len(removed), len(merge_batch), len(affected_list),
            total_edges, time.time() - t0,
        )
        return total_edges

    # Modus 2 — vollständiger blockweiser Neuaufbau.
    logger.info("Nachbarschaften über %s Papiere aus %s Städten%s",
                len(ids), len(unique_bodies), " (nur stadtübergreifend)" if cross_body_only else "")
    main.meta_delete(marker_key)

    n = 0
    t0 = time.time()
    for start in range(0, len(ids), 256):
        block = matrix[start:start + 256] @ matrix.T
        zeilen = []
        for zeile_idx, zeile in enumerate(block):
            i = start + zeile_idx
            treffer = _top_k_row(
                zeile, i, ids, stadt_ids, top_k, min_score, cross_body_only,
            )
            zeilen.append((ids[i], treffer))
        n += main.replace_neighbors_batch(model, "paper", zeilen)

    stale = sorted(set(main.neighbor_thresholds(model, "paper")) - set(ids))
    if stale:
        main.delete_neighbors_for_sources(model, "paper", stale)

    state_rows = [(oid, body, vhash) for oid, (body, vhash) in cur_state.items()]
    with main.transaction():
        main.replace_neighbor_state(model, state_rows)
        main.meta_set(marker_key, marker_payload)

    logger.info("%s Kanten in %.0fs", n, time.time() - t0)
    return n


def run(main: CitiesStore, body_id: str | None = None,
        model: str = EMBED_MODEL) -> dict:
    """Alle vier Schritte — in der Reihenfolge, in der sie aufeinander bauen."""
    zahlen = {
        "chunks": build_chunks(main, body_id),
        "chunk_vectors": embed_chunks(main, model),
        "object_vectors": embed_objects(main, model, body_id),
        "fts": build_fts(main, body_id),
    }
    # Nachbarschaften gehen IMMER über alle Städte — eine Stadt für sich
    # allein hat keine Nachbarn im Sinne dieses Speichers.
    zahlen["neighbors"] = build_neighbors(main, model)
    return zahlen
