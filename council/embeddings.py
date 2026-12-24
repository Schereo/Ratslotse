"""Semantic embeddings for council decisions (offline / script-time only).

Uses fastembed (ONNX, no torch) with a small multilingual model. This module is
imported ONLY by the offline backfill (scripts/embed_decisions.py) — fastembed is
deliberately NOT a web-service or test dependency, so the deploy pipeline stays
untouched. The web service only ever reads the precomputed ``council_similar``
neighbours.

Install for the backfill: ``pip install fastembed``.
"""
from __future__ import annotations

import contextlib
import contextvars
import os
import re
import threading
import time
import unicodedata
from typing import TYPE_CHECKING, Any

if TYPE_CHECKING:      # zur Laufzeit bleibt numpy lazy (Web-Dienst importiert das Modul)
    import numpy as np

# Multilingual (incl. German), 384-dim, ~220 MB — good German similarity, light.
MODEL = os.environ.get("COUNCIL_EMBED_MODEL", "sentence-transformers/paraphrase-multilingual-MiniLM-L12-v2")

_model = None


def _get_model():
    global _model
    if _model is None:
        from fastembed import TextEmbedding  # lazy: only when actually embedding
        _model = TextEmbedding(MODEL)
    return _model


# Mini-Cache für Einzeltext-Embeddings: Ein /ask embeddet die expandierte
# Frage sonst DREIMAL (Beschlüsse, Presse, Wortbeiträge) — gleicher Text,
# gleicher Vektor. Bewusst winzig (die letzten 8 Queries), Batches (Chunks)
# laufen daran vorbei.
_single_cache: dict[str, np.ndarray] = {}


def embed_local(texts: list[str]) -> np.ndarray:
    """Compute L2-normalised embeddings (N, dim) in-process via fastembed."""
    import numpy as np

    vecs = np.array(list(_get_model().embed(texts)), dtype="float32")
    norms = np.linalg.norm(vecs, axis=1, keepdims=True)
    norms[norms == 0] = 1.0
    return vecs / norms


def embed(texts: list[str]) -> np.ndarray:
    """Return L2-normalised embeddings (N, dim) as a float32 numpy array, so that a
    dot product equals cosine similarity."""
    if len(texts) == 1 and texts[0] in _single_cache:
        return _single_cache[texts[0]]
    from council import ml_client

    out = ml_client.remote_embed(texts) if ml_client.configured_url() else None
    if out is None:
        out = embed_local(texts)
    if len(texts) == 1:
        if len(_single_cache) >= 8:
            _single_cache.pop(next(iter(_single_cache)))
        _single_cache[texts[0]] = out
    return out


# Decision-vector matrix, cached per process and keyed an einer billigen
# Versionsabfrage (Anzahl + höchste id): Nach einem Re-Embedding lädt der
# nächste Aufruf die Matrix selbst neu — der Service-Neustart, den der alte
# Einmal-Cache erzwang, entfällt.
_matrix_cache: tuple | None = None  # (version, ids, mat)
_matrix_locks: dict[str, threading.Lock] = {
    name: threading.Lock()
    for name in ("decisions", "vorlagen", "presse", "anlagen", "wb", "wb_daten")
}


def _stream_vectors(count: int, rows_iter) -> tuple[list[Any], np.ndarray]:
    """Build a contiguous ``float32`` matrix directly from a row iterator."""
    import numpy as np

    ids: list[Any] = []
    mat: np.ndarray | None = None
    idx = 0
    dim = 0
    with contextlib.closing(rows_iter):
        for item_id, blob in rows_iter:
            vec = np.frombuffer(blob, dtype="float32")
            if mat is None:
                dim = int(vec.shape[0])
                mat = np.empty((max(count, 1), dim), dtype="float32")
            elif idx >= mat.shape[0]:
                grown = np.empty((max(mat.shape[0] * 2, idx + 1), dim), dtype="float32")
                grown[:idx] = mat[:idx]
                mat = grown
            mat[idx] = vec
            ids.append(item_id)
            idx += 1
    if mat is None or idx == 0:
        return [], np.zeros((0, 0), dtype="float32")
    if idx < mat.shape[0]:
        return ids, mat[:idx].copy()
    return ids, mat


def _stream_chunk_vectors(count: int, rows_iter) -> tuple[list[Any], np.ndarray, np.ndarray]:
    """Build ``(ids, chunk_idxs, matrix)`` without holding ``chunk_text`` in RAM."""
    import numpy as np

    ids: list[Any] = []
    chunk_idxs: np.ndarray | None = None
    mat: np.ndarray | None = None
    idx = 0
    dim = 0
    with contextlib.closing(rows_iter):
        for item_id, chunk_idx, blob in rows_iter:
            vec = np.frombuffer(blob, dtype="float32")
            if mat is None or chunk_idxs is None:
                dim = int(vec.shape[0])
                cap = max(count, 1)
                mat = np.empty((cap, dim), dtype="float32")
                chunk_idxs = np.empty(cap, dtype="int32")
            elif idx >= mat.shape[0]:
                new_cap = max(mat.shape[0] * 2, idx + 1)
                grown_mat = np.empty((new_cap, dim), dtype="float32")
                grown_mat[:idx] = mat[:idx]
                mat = grown_mat
                grown_idx = np.empty(new_cap, dtype="int32")
                grown_idx[:idx] = chunk_idxs[:idx]
                chunk_idxs = grown_idx
            mat[idx] = vec
            chunk_idxs[idx] = int(chunk_idx)
            ids.append(item_id)
            idx += 1
    if mat is None or chunk_idxs is None or idx == 0:
        return [], np.zeros(0, dtype="int32"), np.zeros((0, 0), dtype="float32")
    if idx < mat.shape[0]:
        return ids, chunk_idxs[:idx].copy(), mat[:idx].copy()
    return ids, chunk_idxs, mat


def _is_legacy_texts(second: object) -> bool:
    return not hasattr(second, "dtype")


def _matrix(store):
    global _matrix_cache
    version = store.embeddings_version()
    cache = _matrix_cache
    if cache is not None and cache[0] == version:
        return cache[1], cache[2]
    with _matrix_locks["decisions"]:
        cache = _matrix_cache
        if cache is not None and cache[0] == version:
            return cache[1], cache[2]
        if hasattr(store, "iter_decision_embeddings"):
            from council import vector_mmap

            mapped = vector_mmap.load_channel("decisions", version, model=MODEL)
            if mapped is not None:
                ids, mat = mapped
            else:
                count, rows_iter = store.iter_decision_embeddings()
                ids, mat = _stream_vectors(count, rows_iter)
        else:
            import numpy as np

            rows = store.get_embeddings()
            ids = [r["decision_id"] for r in rows]
            if rows:
                buf = b"".join(bytes(r["vector"]) for r in rows)
                mat = np.frombuffer(buf, dtype="float32").reshape(len(ids), -1)
            else:
                mat = np.zeros((0, 0), dtype="float32")
        _matrix_cache = (version, ids, mat)
        return ids, mat


# Multilingual cross-encoder reranker (incl. German). Lazy-loaded like the embedder;
# the web service falls back to pure vector order if fastembed/the model is missing.
RERANK_MODEL = os.environ.get("COUNCIL_RERANK_MODEL", "jinaai/jina-reranker-v2-base-multilingual")
_reranker = None


def _get_reranker():
    global _reranker
    if _reranker is None:
        from fastembed.rerank.cross_encoder import TextCrossEncoder  # lazy
        _reranker = TextCrossEncoder(RERANK_MODEL)
    return _reranker


# Zeichen-Deckel je Rerank-Paar: Die Cross-Encoder-Zeit skaliert mit der
# Tokenlänge — ungekürzt gingen bis zu ~700 Zeichen je Paar hinein. 260
# Zeichen tragen Titel + Kern der Fundstelle und halten die Trefferquote
# (Eval-geprüft); Env-Schalter für Vergleichsläufe.
PAIR_MAX_CHARS = int(os.environ.get("COUNCIL_PAIR_MAX_CHARS", "260"))


# Rerank-Cache: Der Cross-Encoder ist der mit Abstand teuerste Schritt der
# Suche — auf der Prod-VM gemessen 3,5 s für 119 Paare, also 86 % der
# Retrieval-Zeit (Vektor 21 ms, BM25 76 ms, Paar-Bau 2 ms). Mehr Threads
# helfen nicht: Der onnxruntime-Default nutzt bereits alle 8 Kerne (2,0 s;
# mit threads=4 wird es mit 3,1 s sogar langsamer), und Kandidaten zu
# streichen kostet nachweislich Trefferquote.
#
# Was bleibt, ist Wiederverwendung — und Fragen wiederholen sich wortgleich:
# Beispielfragen, Folgefragen-Chips, „nochmal versuchen", dieselbe Frage im
# zweiten Gespräch. Der Schlüssel enthält den Fingerabdruck des Paartextes;
# ändert sich der Vorlagen-Auszug eines Beschlusses, fällt sein Eintrag von
# selbst heraus, statt einen veralteten Wert zu liefern.
_RERANK_CACHE: dict[tuple, float] = {}
_RERANK_CACHE_MAX = 4000
_persistent_rerank_cache: contextvars.ContextVar[Any] = contextvars.ContextVar(
    "persistent_rerank_cache", default=None
)


@contextlib.contextmanager
def use_persistent_rerank_cache(cache: Any):
    token = _persistent_rerank_cache.set(cache)
    try:
        yield cache
    finally:
        _persistent_rerank_cache.reset(token)

# Batching without padding waste. Every batch is padded to its longest pair,
# so fastembed's default (64 pairs in the order they come) pads short pairs up
# to the longest of 64. Sorting the pairs by token length and scoring them in
# batches of 16 removes most of that padding; the scores stay bit-identical
# (attention masks the padding). Measured on the dev VM (Ryzen 3700X, 6 cores)
# over the pairs of 25 gold questions, ~110 pairs each, 04.12.2026:
#   fastembed default                 4072 ms
#   sorted by characters, batch 16    3924 ms
#   sorted by tokens, batch 16        3552 ms   <- this
#   own ONNX batches, batch 16        3484 ms   (not worth bypassing fastembed)
# Characters are a poor proxy for tokens, hence the tokenizer. int8 models
# were measured too: 1.1x faster, but they reorder ~9 % of the top 40.
RERANK_BATCH = 16


def _pair_lengths(reranker, query: str, texts: list[str]) -> list[int]:
    """Token length of each ``(query, text)`` pair, as the model will see it.

    Uses the tokenizer fastembed has already loaded (``TextCrossEncoder.model.
    tokenizer``, fastembed 0.8). If that attribute moves in a later version,
    character length stands in — slower, never wrong."""
    tokenizer = getattr(getattr(reranker, "model", None), "tokenizer", None)
    if tokenizer is not None:
        try:
            # The tokenizer pads to the longest pair; the mask holds the real length.
            return [sum(e.attention_mask) for e in tokenizer.encode_batch(
                [(query, t) for t in texts])]
        except Exception:  # noqa: BLE001 — only the order is at stake, not the scores
            pass
    return [len(t) for t in texts]


def score_local(query: str, texts: list[str], batch_size: int = RERANK_BATCH) -> list[float]:
    """Compute cross-encoder scores for ``texts`` in-process via fastembed."""
    if not texts:
        return []
    reranker = _get_reranker()
    lengths = _pair_lengths(reranker, query, texts)
    order = sorted(range(len(texts)), key=lengths.__getitem__)
    scores = [0.0] * len(texts)
    for k, s in zip(order, reranker.rerank(query, [texts[k] for k in order],
                                           batch_size=batch_size)):
        scores[k] = float(s)
    return scores


def _score(query: str, texts: list[str]) -> list[float]:
    """Cross-encoder scores for ``texts`` in their given order."""
    from council import ml_client

    remote = ml_client.remote_rerank(query, texts, batch_size=RERANK_BATCH) if ml_client.configured_url() else None
    if remote is not None:
        return remote
    return score_local(query, texts, batch_size=RERANK_BATCH)


def rerank(query: str, docs: list[tuple], max_chars: int | None = None) -> list[tuple]:
    """Reorder ``(id, text)`` candidates by cross-encoder relevance to ``query``.
    Returns ``[(id, score)]`` best first. Raises ImportError if fastembed is missing.

    ``max_chars`` hebt die Kappung der Texte an (Vorgabe ``PAIR_MAX_CHARS``): Eine
    Debatten-Aussage trägt ihre Gründe hinten."""
    if not docs:
        return []
    # Doppelte ids wären im Ergebnis ohnehin bedeutungslos — und würden den
    # Cache-Abgleich verfälschen.
    gekappt: list[tuple] = []
    gesehen: set = set()
    for i, t in docs:
        if i in gesehen:
            continue
        gesehen.add(i)
        gekappt.append((i, (t or "")[:max_chars or PAIR_MAX_CHARS]))

    werte: dict = {}
    offen: list[tuple] = []
    for i, t in gekappt:
        key = (query, i, hash(t))
        treffer = _RERANK_CACHE.get(key)
        if treffer is None:
            offen.append((key, i, t))
        else:
            werte[i] = treffer

    pcache = _persistent_rerank_cache.get()
    if offen and pcache is not None:
        int_offen = [e for e in offen if isinstance(e[1], int) and not isinstance(e[1], bool)]
        if int_offen:
            pc_hits = pcache.get_many(RERANK_MODEL, query, [(i, t) for _k, i, t in int_offen])
            rest: list[tuple] = []
            for entry in offen:
                key, i, _t = entry
                if isinstance(i, int) and not isinstance(i, bool) and i in pc_hits:
                    score = float(pc_hits[i])
                    werte[i] = score
                    if len(_RERANK_CACHE) >= _RERANK_CACHE_MAX:
                        _RERANK_CACHE.pop(next(iter(_RERANK_CACHE)))
                    _RERANK_CACHE[key] = score
                else:
                    rest.append(entry)
            offen = rest

    if offen:
        scores = _score(query, [t for _k, _i, t in offen])
        to_store: list[tuple[int, str, float]] = []
        for (key, i, t), s in zip(offen, scores):
            val = float(s)
            werte[i] = val
            if len(_RERANK_CACHE) >= _RERANK_CACHE_MAX:
                _RERANK_CACHE.pop(next(iter(_RERANK_CACHE)))
            _RERANK_CACHE[key] = val
            if pcache is not None and isinstance(i, int) and not isinstance(i, bool):
                to_store.append((i, t, val))
        if pcache is not None and to_store:
            pcache.put_many(RERANK_MODEL, query, to_store)
    return sorted(((i, werte[i]) for i, _ in gekappt), key=lambda x: -x[1])


# Wie viele Vorlagen-Treffer der Chunk-Suche in den Kandidaten-Pool einfließen
# und wie viele (jüngste) Beratungsstationen je getroffener Vorlage.
VORLAGE_POOL = 12
# Not-Deckel für die Cross-Encoder-Paare (0 = aus, der Default): Der Eval hat
# gezeigt, dass JEDER Kandidaten-Schnitt Trefferquote kostet (32 → −14, 48 →
# −10 Punkte) — der Reranker lebt davon, tief-rangige BM25-/Vorlagen-Treffer
# nach oben zu holen. Der schnellere Hebel ohne Qualitätsverlust ist der
# Zeichen-Deckel PAIR_MAX_CHARS. Dieser Schalter bleibt nur für Notfälle.
RERANK_MAX = int(os.environ.get("COUNCIL_RERANK_MAX", "0"))
#: Mit Ortsfilter holt die Volltextsuche so viele stadtweite Treffer, um daraus
#: die besten ``pool`` im Ort zu nehmen. Der größte Ortsfilter im Bestand hat
#: rund 220 Beschlüsse; acht Pools reichen, damit der Filter nicht leerläuft.
BM25_IM_ORT = 440
VORLAGE_STATIONS = 4


def hybrid_search(store, query: str, expanded: str, top_k: int = 25, pool: int = 45,
                  timings: dict | None = None,
                  varianten: list[str] | None = None,
                  anker_ids: list[int] | None = None,
                  allowed_ids: list[int] | None = None,
                  recency: bool = False) -> list[tuple]:
    """Hybrid retrieval (RAG-SOTA): vector candidates (on the expanded query) ∪
    Vorlagen-Chunk-Treffer (Sachverhalt/Begründung, auf Beschlüsse abgebildet) ∪
    BM25 candidates (FTS), reranked by a cross-encoder against the *original*
    question. Returns ``[(decision_id, score)]``. Degrades gracefully: no
    reranker → vector order plus BM25-only extras; no fastembed at all →
    caller's keyword fallback via search().

    Die Rerank-Paare enthalten neben Titel+Summary auch Beschlusstext und
    Vorlagen-Auszug — vorher bewertete der Cross-Encoder BM25-Treffer blind,
    deren Match allein im Vorlagentext lag.

    ``timings`` (optional) wird mit Millisekunden je Teilschritt befüllt
    (vektor_ms, bm25_ms, rerank_ms, paare) — die Eval-Suite und der /ask-Endpoint
    messen damit, welcher Schritt die Antwortzeit treibt."""
    # Notausschalter (und Baseline-Arm der Eval): "1" stellt das Retrieval von
    # vor diesem Ausbau nach — keine Vorlagen-Chunk-Treffer, Rerank-Paare nur
    # aus Titel+Summary. Zur Laufzeit gelesen, wirkt also ohne Neustart.
    klassisch = os.environ.get("COUNCIL_RETRIEVAL_KLASSISCH") == "1"
    t0 = time.perf_counter()
    qv = embed([expanded])[0]  # may raise ImportError → caller falls back
    # Mit Ortsfilter die besten Treffer IM Ort, nicht die besten der Stadt,
    # die zufällig auch im Ort liegen. Vorher kamen von 148 Innenstadt-
    # Beschlüssen 43 vor den Reranker, und die Rahmenplanung Nördliche
    # Innenstadt (er hätte sie auf Rang 8 gesetzt) war nicht darunter (Prod,
    # 23.11.2026).
    erlaubt = set(allowed_ids) if allowed_ids is not None else None
    vec = _search_vec(store, qv, top_k=pool, min_score=0.2, allowed=erlaubt)
    vor_ids: list[int] = []
    vor_chunk: dict[int, str] = {}  # decision_id → Fundstellen-Chunk der Vorlage
    if not klassisch:
        try:
            # Seit 12/2026 sind auch Vorlagen OHNE Beschluss eingebettet (für die
            # Zwischenzone). Dieser Kanal liefert aber Beschlüsse; eine Vorlage
            # ohne Beschluss belegte hier einen der zwölf Plätze und brachte
            # nichts. Deshalb weiter suchen und nur die mit Beschluss behalten.
            vor = search_vorlagen(store, qv, top_k=VORLAGE_POOL * 4)
            if vor:
                by_nr = store.decision_ids_for_vorlagen([nr for nr, _, _ in vor])
                vor = [v for v in vor if by_nr.get(v[0])][:VORLAGE_POOL]
                for nr, _, chunk in vor:
                    for did in by_nr.get(nr, [])[:VORLAGE_STATIONS]:
                        vor_ids.append(did)
                        vor_chunk.setdefault(did, chunk)
        except Exception:  # noqa: BLE001 — Chunk-Index (noch) nicht aufgebaut → ohne weiter
            pass
    t1 = time.perf_counter()
    if erlaubt is None:
        bm = store.search_decisions_fts(f"{query} {expanded}", limit=pool)
    else:
        bm = [h for h in store.search_decisions_fts(f"{query} {expanded}", limit=BM25_IM_ORT)
              if h[0] in erlaubt][:pool]
    t2 = time.perf_counter()
    bm_snippet = {i: s for i, _, s in bm if s}
    cand_ids = list(dict.fromkeys([i for i, _ in vec] + vor_ids + [i for i, _, _ in bm]))
    # Multi-Query (Task 32): Perspektiv-Varianten der Analyse steuern bis zu
    # 12 ZUSÄTZLICHE Kandidaten bei, die Haupt-Expansion und BM25 verfehlt
    # haben — gezielte Lückenfüller statt Pool-Flutung, damit der Rerank
    # nahezu konstant bleibt (~+0,5 s statt +1,5 s bei voller Union).
    if varianten and not klassisch:
        bereits = set(cand_ids)
        neue: list[int] = []
        for var in varianten[:2]:
            try:
                vv = embed([var])[0]
                for did, _s in _search_vec(store, vv, top_k=pool // 2, min_score=0.25,
                                           allowed=erlaubt):
                    if did not in bereits:
                        bereits.add(did)
                        neue.append(did)
            except Exception:  # noqa: BLE001 — Varianten sind Zusatz, nie Blocker
                pass
        cand_ids += neue[:12]
        if timings is not None:
            timings["varianten_neu"] = min(len(neue), 12)
    # Entitäts-Anker (Akkuratheits-Paket): Beschlüsse, die DETERMINISTISCH an
    # einer in der Frage erkannten Entität hängen (council_entity_links), in
    # den Rerank-Pool — der Cross-Encoder entscheidet fair mit, ob sie es in
    # die Antwort schaffen. Heilt Fälle, in denen die Semantik ein benanntes
    # Objekt (Brücke, Schule, Gelände) verfehlt.
    if anker_ids and not klassisch:
        bereits = set(cand_ids)
        anker_neu = [i for i in anker_ids if i not in bereits][:12]
        cand_ids += anker_neu
        if timings is not None:
            timings["anker_neu"] = len(anker_neu)
    if allowed_ids is not None:
        allowed = set(allowed_ids)
        cand_ids = [decision_id for decision_id in cand_ids if decision_id in allowed]
    if RERANK_MAX and len(cand_ids) > RERANK_MAX:
        # Reihum aus den drei Quellen (je score-sortiert) ziehen — so behalten
        # alle Kanäle ihre besten Kandidaten, statt dass der Zufall der
        # Union-Reihenfolge entscheidet, wer den Cross-Encoder sieht.
        quellen = [[i for i, _ in vec], list(vor_ids), [i for i, _, _ in bm]]
        gedeckelt: list[int] = []
        gesehen: set[int] = set()
        while len(gedeckelt) < RERANK_MAX and any(quellen):
            for q in quellen:
                while q:
                    i = q.pop(0)
                    if i not in gesehen:
                        gesehen.add(i)
                        gedeckelt.append(i)
                        break
                if len(gedeckelt) >= RERANK_MAX:
                    break
        cand_ids = gedeckelt
    if timings is not None:
        timings["vektor_ms"] = round((t1 - t0) * 1000)
        timings["bm25_ms"] = round((t2 - t1) * 1000)
        timings["paare"] = len(cand_ids)
    if not cand_ids:
        return []
    docs = store.get_decisions_by_ids(cand_ids)
    if klassisch:
        pairs = [(d["id"], f"{d.get('title') or ''}. {d.get('summary') or ''}") for d in docs]
    else:
        excerpts = _vorlage_excerpts(store, [d.get("template_number") or ""
                                             for d in docs if d["id"] not in vor_chunk])
        pairs = [(d["id"], _pair_text(d, excerpts, vor_chunk, bm_snippet)) for d in docs]
    try:
        ranked = rerank(query, pairs)
        if recency:
            # Sachstands-Fragen („Stand", „aktuell", „zuletzt"): jüngere
            # Beschlüsse bekommen einen kleinen Logit-Bonus — kippt nahe
            # Duelle zugunsten des frischen Stands, überstimmt aber nie einen
            # klar besseren Alt-Treffer. VOR dem top_k-Schnitt, damit frische
            # Grenzfälle nicht schon ausgeschieden sind.
            try:
                ranked = recency_boost(
                    ranked, store.session_dates_fuer([i for i, _ in ranked]))
            except Exception:  # noqa: BLE001 — Bonus ist Zusatz, nie Blocker
                pass
        ranked = serien_deckel(ranked, {d["id"]: d.get("title") for d in docs},
                               {d["id"]: d.get("committee") for d in docs})
        ranked = ranked[:top_k]
        if timings is not None:
            timings["rerank_ms"] = round((time.perf_counter() - t2) * 1000)
        return ranked
    except Exception:  # noqa: BLE001 — reranker model/dep missing → keep vector order
        seen = {i for i, _ in vec}
        order = [i for i, _ in vec] + [i for i in cand_ids if i not in seen]
        sc = dict(vec)
        return [(i, sc.get(i, 0.0)) for i in order[:top_k]]


#: So viele NEUE Kandidaten bringt die Nachrecherche höchstens in den Rerank.
NACHSUCHE_NEU_MAX = 20


def nachsuche(store, query: str, anfragen: list[str], schon: set[int],
              allowed_ids: list[int] | None = None) -> list[tuple]:
    """Nachrecherche: Kandidaten zu den Zusatzanfragen, die die erste Suche
    nicht hatte — gegen die ORIGINALFRAGE gerankt.

    Je Anfrage Vektor UND Volltext: Die Anfragen stehen in der Sprache der
    Vorlagen („Samstagsfahrten Ausgleich ÖPNV“), und wörtliches Vokabular
    findet die Volltextsuche besser als jede Ähnlichkeit. Gerankt wird nur
    das Neue (höchstens ``NACHSUCHE_NEU_MAX`` Paare) — derselbe
    Cross-Encoder, dieselbe Frage, also mit der ersten Liste vergleichbar.
    Liefert ``[(id, logit)]``, bester zuerst; leer bei jedem Fehler.
    """
    try:
        erlaubt = set(allowed_ids) if allowed_ids is not None else None
        neu: list[int] = []
        snippet: dict[int, str] = {}
        for anfrage in anfragen[:3]:
            kandidaten: list[int] = []
            try:
                kandidaten += [i for i, _ in _search_vec(store, embed([anfrage])[0],
                                                         top_k=12, min_score=0.25)]
            except Exception:  # noqa: BLE001 — ohne Vektoren bleibt der Volltext
                pass
            for i, _s, snip in store.search_decisions_fts(anfrage, limit=12):
                kandidaten.append(i)
                if snip:
                    snippet.setdefault(i, snip)
            for i in kandidaten:
                if i in schon or i in neu or (erlaubt is not None and i not in erlaubt):
                    continue
                neu.append(i)
        neu = neu[:NACHSUCHE_NEU_MAX]
        if not neu:
            return []
        docs = store.get_decisions_by_ids(neu)
        excerpts = _vorlage_excerpts(store, [d.get("template_number") or "" for d in docs])
        return rerank(query, [(d["id"], _pair_text(d, excerpts, {}, snippet)) for d in docs])
    except Exception:  # noqa: BLE001 — die Nachrecherche ist Zusatz, nie Blocker
        return []


#: So viele Beschlüsse mit wortgleichem Titel bleiben vorn im Feld.
SERIE_MAX = int(os.environ.get("COUNCIL_SERIE_MAX", "3"))
_SERIE_ZUSATZ = re.compile(r"\s*[-–]\s*(beschluss|bericht|sachstandsbericht)\s*$", re.IGNORECASE)


def serien_deckel(hits: list[tuple], titel: dict[int, str | None],
                  gremium: dict[int, str | None] | None = None,
                  max_je: int | None = None) -> list[tuple]:
    """Von einer Serie wortgleicher Beschlüsse DESSELBEN Gremiums nur die
    stärksten ``max_je`` vorn.

    **Warum.** „Wie ist der Stand beim Stadionneubau?" (Gold-Fall, 30.09.2026):
    25 monatliche „Sachstandsbericht Stadionplanung" des Finanzausschusses —
    gleicher Titel, Beschlusstext „wird zur Kenntnis genommen", der Inhalt
    steht nur im Protokoll — belegten das Feld. Der Ratsbeschluss zur Vergabe
    vom 01.06.2026 kam auf Rang 41 (Schnitt bei 40), Bürgschaft und
    Bebauungsplan auf 48 und 56. Mit drei je Serie: 18, 24, 30.

    **Je Gremium, nicht über alle.** Die erste Fassung zählte gleiche Titel
    über alle Gremien: „Mobilitätsplan Oldenburg 2030“ heißt im Rat und in
    vier Ausschüssen genau so, und der Deckel schob den Ratsbeschluss vom
    26.06.2023 von Rang 4 aus dem Feld (Gold-Fall, 01.10.2026). Eine Serie ist
    dasselbe Gremium, das denselben Punkt immer wieder aufruft.

    Die übrigen rücken ans Ende, in ihrer Reihenfolge — weg sind sie nicht.
    Die Relevanz entscheidet wie vorher; eine Serie belegt nur nicht mehr das
    ganze Feld."""
    grenze = SERIE_MAX if max_je is None else max_je
    if grenze <= 0:
        return hits
    zaehler: dict[str, int] = {}
    vorn: list[tuple] = []
    hinten: list[tuple] = []
    for h in hits:
        t = _SERIE_ZUSATZ.sub("", " ".join((titel.get(h[0]) or "").lower().split()))
        if t and gremium:
            t = f"{(gremium.get(h[0]) or '').lower()}|{t}"
        zaehler[t] = zaehler.get(t, 0) + 1
        (vorn if not t or zaehler[t] <= grenze else hinten).append(h)
    return vorn + hinten


def recency_boost(hits: list[tuple], dates: dict[int, str],
                  heute=None) -> list[tuple]:
    """Reranker-Logits um einen Frische-Bonus ergänzen und neu sortieren:
    +0,6 bei „gerade beschlossen", exponentiell abklingend (Halbwert ~10
    Monate). Die Skala ist bewusst klein gegen die Logit-Spanne des
    Rerankers (>2 Punkte zwischen relevant und fremd) — Aktualität bricht
    Nähe-Duelle, ersetzt aber keine Relevanz."""
    if not dates:
        return hits
    import math as _math
    from datetime import date as _date

    heute = heute or _date.today()
    out = []
    for did, score in hits:
        bonus = 0.0
        d = dates.get(did)
        if d:
            try:
                monate = max(0, (heute - _date.fromisoformat(str(d)[:10])).days) / 30.4
                bonus = 0.6 * _math.exp(-monate / 15.0)
            except ValueError:
                pass
        out.append((did, score + bonus))
    out.sort(key=lambda x: -x[1])
    return out


_pair_excerpts: dict[str, str] = {}  # template_number → excerpt; Vorlagentexte sind stabil


def _vorlage_excerpts(store, vorlage_nrs: list[str]) -> dict[str, str]:
    """Sachverhalts-Auszüge für die Rerank-Paare, prozessweit gecacht und je
    Suchlauf in EINER Batch-Abfrage nachgeladen (statt ~100 Einzelqueries)."""
    todo = sorted({(n or "").strip() for n in vorlage_nrs
                   if n and str(n).strip() and (n or "").strip() not in _pair_excerpts})
    if todo:
        from council.vorlagen import excerpt  # lazy: kein Modul-Import im Web-Pfad
        try:
            texts = store.vorlage_texts_for(todo)
        except Exception:  # noqa: BLE001
            texts = {}
        if len(_pair_excerpts) > 8192:  # simpler Deckel statt LRU — reicht hier
            _pair_excerpts.clear()
        for nr in todo:
            text = texts.get(nr) or ""
            _pair_excerpts[nr] = excerpt(text, 220) if text else ""
    return _pair_excerpts


def _pair_text(d: dict, excerpts: dict[str, str],
               vor_chunk: dict[int, str], bm_snippet: dict[int, str]) -> str:
    """Text, den der Cross-Encoder je Kandidat sieht: Titel + Summary/Beschluss
    + die aussagekräftigste Textstelle der Vorlage. Priorität: das FTS-Snippet
    (die FUNDSTELLE der Suchbegriffe), dann der semantisch getroffene
    Vorlagen-Chunk, dann der Sachverhalts-Anfang. Die Reihenfolge ist bewusst:
    Ohne Fundstelle verwarf der Reranker Kandidaten, deren Match tief im
    Volltext lag (Pumptrack-Fall der Eval) — und der best-cosine-Chunk ist ihr
    unterlegen, weil er den Suchbegriff hinter seiner 300-Zeichen-Kappung
    verlieren kann und bei Verwaltungs-Boilerplate gern gleichauf rankt
    (Märchen-Straßen-Regress der Eval). Bewusst ~500 Zeichen — mehr Text macht
    das Reranking langsamer, ohne die Relevanzentscheidung zu verbessern."""
    base = f"{d.get('title') or ''}. {(d.get('summary') or d.get('official_text') or '')[:280]}".strip()
    extra = (bm_snippet.get(d["id"], "")[:300]
             or vor_chunk.get(d["id"], "")[:300]
             or excerpts.get((d.get("template_number") or "").strip(), ""))
    return f"{base} — {extra}" if extra else base


def search(store, query: str, top_k: int = 20, min_score: float = 0.0,
           allowed: set[int] | None = None) -> list[tuple]:
    """Semantic search over stored decision vectors → ``[(decision_id, score)]``,
    best first, keeping only scores ≥ ``min_score``; with ``allowed`` only among
    those decisions. Raises ImportError if fastembed is unavailable (caller falls back)."""
    qv = embed([query])[0]  # lazy-imports fastembed
    return _search_vec(store, qv, top_k=top_k, min_score=min_score, allowed=allowed)


def search_best(store, texts: list[str], top_k: int = 20,
                allowed: set[int] | None = None) -> list[tuple]:
    """Like :func:`search`, over several texts at once (question, expansion,
    variants): per decision the better score counts → ``[(decision_id, score)]``."""
    best: dict[int, float] = {}
    texts = list(dict.fromkeys(t for t in texts if (t or "").strip()))
    for qv in (embed(texts) if texts else []):
        for did, s in _search_vec(store, qv, top_k=top_k, allowed=allowed):
            if s > best.get(did, -1.0):
                best[did] = s
    return sorted(best.items(), key=lambda x: -x[1])[:top_k]


def _search_vec(store, qv, top_k: int = 20, min_score: float = 0.0,
                allowed: set[int] | None = None) -> list[tuple]:
    """search() mit bereits berechnetem Query-Vektor — hybrid_search embeddet die
    Anfrage nur einmal und sucht damit in Beschluss- UND Vorlagen-Vektoren.

    ``allowed``: nur unter diesen Beschlüssen suchen (Ortsfilter)."""
    import numpy as np

    ids, mat = _matrix(store)
    if not ids:
        return []
    if allowed is not None:
        idx_in = [n for n, i in enumerate(ids) if i in allowed]
        if not idx_in:
            return []
        teil = mat[idx_in] @ qv
        k = min(top_k, len(idx_in))
        best = np.argsort(-teil)[:k]
        return [(ids[idx_in[j]], float(teil[j])) for j in best if teil[j] >= min_score]
    scores = mat @ qv
    k = min(top_k, len(ids))
    idx = np.argpartition(-scores, k - 1)[:k]
    idx = idx[np.argsort(-scores[idx])]
    return [(ids[i], float(scores[i])) for i in idx if scores[i] >= min_score]


# --- Vorlagen-Chunk-Index (Sachverhalt/Begründung semantisch auffindbar) -----

# Chunk-Geometrie: excerpt() säubert den Text (Rauschzeilen weg, Start beim
# Sachverhalt), davon die ersten ~4 Fenster à ~1100 Zeichen. Das deckt
# Sachverhalt + Begründung ab, ohne den Vektorbestand aufzublähen (Karten- und
# Tabellen-Anhänge am Ende der PDFs tragen ohnehin keine Suchbegriffe).
CHUNK_SIZE = 1100
CHUNK_OVERLAP = 120
MAX_CHUNKS = 4


def vorlage_chunks(raw_text: str) -> list[str]:
    """Embedding-taugliche Textstücke einer Vorlage (siehe Chunk-Geometrie oben)."""
    from council.vorlagen import excerpt  # lazy — Web-Service importiert das nie

    cleaned = excerpt(raw_text, MAX_CHUNKS * CHUNK_SIZE + CHUNK_OVERLAP)
    cleaned = cleaned[:-2].rstrip() if cleaned.endswith(" …") else cleaned
    if not cleaned:
        return []
    out: list[str] = []
    step = CHUNK_SIZE - CHUNK_OVERLAP
    for start in range(0, len(cleaned), step):
        piece = cleaned[start:start + CHUNK_SIZE].strip()
        # Winzige Restfenster (< 200 Zeichen) sind reine Score-Verwässerer —
        # außer die ganze Vorlage ist so kurz.
        if piece and (len(piece) >= 200 or start == 0):
            out.append(piece)
        if len(out) >= MAX_CHUNKS:
            break
    return out


_vorlage_matrix_cache: tuple | None = None  # (version, nrs, texts, mat)


def _vorlage_matrix(store):
    global _vorlage_matrix_cache
    version = store.vorlage_embeddings_version()
    cache = _vorlage_matrix_cache
    if cache is not None and cache[0] == version:
        return cache[1], cache[2], cache[3]
    with _matrix_locks["vorlagen"]:
        cache = _vorlage_matrix_cache
        if cache is not None and cache[0] == version:
            return cache[1], cache[2], cache[3]
        if hasattr(store, "iter_vorlage_embeddings"):
            from council import vector_mmap

            mapped = vector_mmap.load_channel("vorlagen", version, model=MODEL)
            if mapped is not None:
                nrs, chunk_idxs, mat = mapped
            else:
                count, rows_iter = store.iter_vorlage_embeddings()
                nrs, chunk_idxs, mat = _stream_chunk_vectors(count, rows_iter)
            _vorlage_matrix_cache = (version, nrs, chunk_idxs, mat)
            return nrs, chunk_idxs, mat
        import numpy as np

        rows = store.get_vorlage_embeddings()
        nrs = [r["template_number"] for r in rows]
        texts = [r["chunk_text"] for r in rows]
        if rows:
            buf = b"".join(bytes(r["vector"]) for r in rows)
            mat = np.frombuffer(buf, dtype="float32").reshape(len(nrs), -1)
        else:
            mat = np.zeros((0, 0), dtype="float32")
        _vorlage_matrix_cache = (version, nrs, texts, mat)
        return nrs, texts, mat


# --- Pressemitteilungs-Index (eigener Kanal neben den Beschlüssen) -----------

PRESSE_CHUNK_SIZE = 1100
PRESSE_MAX_CHUNKS = 3


def presse_chunks(text: str) -> list[str]:
    """PM-Text in Fenster — PMs sind kurz und sauber, kein excerpt() nötig."""
    text = (text or "").strip()
    if not text:
        return []
    out, step = [], PRESSE_CHUNK_SIZE - CHUNK_OVERLAP
    for start in range(0, len(text), step):
        piece = text[start:start + PRESSE_CHUNK_SIZE].strip()
        if piece and (len(piece) >= 200 or start == 0):
            out.append(piece)
        if len(out) >= PRESSE_MAX_CHUNKS:
            break
    return out


_presse_matrix_cache: tuple | None = None  # (version, ids, texts, mat)


def _presse_matrix(store):
    global _presse_matrix_cache
    version = store.presse_embeddings_version()
    cache = _presse_matrix_cache
    if cache is not None and cache[0] == version:
        return cache[1], cache[2], cache[3]
    with _matrix_locks["presse"]:
        cache = _presse_matrix_cache
        if cache is not None and cache[0] == version:
            return cache[1], cache[2], cache[3]
        if hasattr(store, "iter_presse_embeddings"):
            from council import vector_mmap

            mapped = vector_mmap.load_channel("presse", version, model=MODEL)
            if mapped is not None:
                ids, chunk_idxs, mat = mapped
            else:
                count, rows_iter = store.iter_presse_embeddings()
                ids, chunk_idxs, mat = _stream_chunk_vectors(count, rows_iter)
            _presse_matrix_cache = (version, ids, chunk_idxs, mat)
            return ids, chunk_idxs, mat
        import numpy as np

        rows = store.get_presse_embeddings()
        ids = [r["press_id"] for r in rows]
        texts = [r["chunk_text"] for r in rows]
        if rows:
            buf = b"".join(bytes(r["vector"]) for r in rows)
            mat = np.frombuffer(buf, dtype="float32").reshape(len(ids), -1)
        else:
            mat = np.zeros((0, 0), dtype="float32")
        _presse_matrix_cache = (version, ids, texts, mat)
        return ids, texts, mat


# Cross-Encoder-Cutoff für die Zusatzkanäle (Presse, Wortbeiträge): Bi-Encoder-
# Cosines trennen amtliche Kurztexte NICHT (Stadion-PM 0.466 < Ampelwartung
# 0.471 auf die Stadion-Frage!), der Reranker trennt mit >2 Punkten Abstand
# (gemessen 10.08.: echte Treffer −0.1…−0.5, Fremdthemen ≤ −2.5).
KONTEXT_RERANK_MIN = float(os.environ.get("COUNCIL_KONTEXT_RERANK_MIN", "-1.5"))
# Strengere Schwelle für Pressemitteilungen, die nur ein Titelwort ins Feld
# brachte (search_presse, ``titel_ids``).
TITEL_RERANK_MIN = -1.0
# Kürzerer Zeichen-Deckel NUR für die Zusatzkanal-Paare: 260 → 150 spart ~22 %
# der Kontext-Rerank-Zeit (gemessen 10.08.: 799 → 623 ms) bei unveränderter
# Trennschärfe (echte PM −0.12 vs. Ampelwartung −2.36 — weiter >2 Punkte).
KONTEXT_PAIR_MAX = int(os.environ.get("COUNCIL_KONTEXT_PAIR_MAX", "150"))


def _rerank_kontext(query: str, kandidaten: list[tuple], top_k: int,
                    min_rerank: float | None = None, pair_max: int | None = None) -> list[tuple]:
    """``[(id, text)]``-Kandidaten der Zusatzkanäle per Cross-Encoder bestätigen —
    nur Paare über dem Cutoff überleben. Ohne Reranker (fastembed fehlt) lieber
    leer als Rauschen: die Zusatzblöcke sind optional."""
    try:
        grenze_text = pair_max or KONTEXT_PAIR_MAX
        paare = [(i, (t or "")[:grenze_text]) for i, t in kandidaten]
        # `max_chars` nur, wenn es jemand wirklich setzt: Die Vorgabe der
        # Zusatzkanäle bleibt byte-gleich (und Test-Doubles brauchen es nicht).
        ranked = rerank(query, paare, max_chars=pair_max) if pair_max else rerank(query, paare)
    except Exception:  # noqa: BLE001
        return []
    grenze = KONTEXT_RERANK_MIN if min_rerank is None else min_rerank
    return [(i, s) for i, s in ranked if s >= grenze][:top_k]


def search_presse(store, query: str, expanded: str, top_k: int = 3,
                  min_score: float = 0.45, kandidaten: int | None = None,
                  titel_ids: list[int] | None = None) -> list[tuple]:
    """Beste Pressemitteilungen zur Frage → ``[(press_id, score)]``.
    Vektor-Kanal (bester Chunk je PM) als Kandidaten-Lieferant, Cross-Encoder
    als Torwächter — der Block „Aktuelles von der Stadt" soll nur auftauchen,
    wenn es wirklich Einschlägiges gibt. BM25 nur als Fallback, solange kein
    PM-Index aufgebaut ist (als Auffüller daneben hob er thematisch fremde
    PMs in die UI — Tims Ampel-Wartungs-Befund 10.08.).

    Wie bei den Wortbeiträgen werden Frage UND Begriffe eingebettet, und
    ``kandidaten`` weitet das Feld vor dem Cross-Encoder. Zum Stadion gibt es
    Dutzende Meldungen; mit neun Kandidaten kam „EU und Kommunalaufsicht geben
    endgültig grünes Licht“ (12.08.2026) gar nicht erst in die Prüfung — und
    hätte dort den höchsten Wert aller Meldungen bekommen (Gold-Test
    01.10.2026).

    ``titel_ids`` sind Meldungen, deren Titel die seltenen Wörter der Frage
    trägt (``qa.press_title_ids``). Sie kommen zusätzlich ins Feld — der
    Cross-Encoder entscheidet weiter. Auf „Wie ist der Stand beim
    Stadionneubau?“ lag die EU-Meldung mit den Begriffen der Analyse („Neubau,
    Sportstätte …“) jenseits von Rang 40, im Reranker aber auf Platz 3."""
    best: dict[int, tuple[float, str]] = {}
    vektor_ok = False
    ids: list = []
    texts_legacy: list[str] | None = None
    best_idx: dict[int, tuple[float, int]] = {}
    try:
        ids, second, mat = _presse_matrix(store)
        if ids:
            vektor_ok = True
            texte_q = list(dict.fromkeys(t for t in (expanded, query) if (t or "").strip()))
            if _is_legacy_texts(second):
                texts_legacy = second
                for qv in embed(texte_q):
                    scores = mat @ qv
                    for pid, text, s in zip(ids, second, scores):
                        if s >= min_score and s > best.get(pid, (-1.0, ""))[0]:
                            best[pid] = (float(s), text)
            else:
                import numpy as np

                for qv in embed(texte_q):
                    scores = mat @ qv
                    for row_i in np.flatnonzero(scores >= min_score):
                        idx_i = int(row_i)
                        pid = ids[idx_i]
                        s = float(scores[idx_i])
                        if s > best_idx.get(pid, (-1.0, -1))[0]:
                            best_idx[pid] = (s, int(second[idx_i]))
    except Exception:  # noqa: BLE001 — ohne fastembed bleibt BM25
        pass
    if not vektor_ok:
        fallback: dict[int, float] = {}
        for pid, score, _snip in store.search_presse_fts(f"{query} {expanded}", limit=top_k * 3):
            fallback.setdefault(pid, 0.01 + min(score, 50) / 1000)
        return sorted(fallback.items(), key=lambda x: -x[1])[:top_k]
    pool = kandidaten or max(top_k * 3, 9)
    if texts_legacy is not None:
        feld = sorted(best.items(), key=lambda x: -x[1][0])[:pool]
    else:
        feld_idx = sorted(best_idx.items(), key=lambda x: -x[1][0])[:pool]
        chunk_texts = store.presse_chunk_texts([(pid, cidx) for pid, (_s, cidx) in feld_idx])
        feld = [(pid, (s, chunk_texts.get((pid, cidx), ""))) for pid, (s, cidx) in feld_idx]
    if titel_ids:
        im_feld = {pid for pid, _ in feld}
        if texts_legacy is not None:
            erster_chunk: dict[int, str] = {}
            for pid, text in zip(ids, texts_legacy):
                erster_chunk.setdefault(pid, text)
        else:
            fehlende_titel = [pid for pid in titel_ids if pid not in im_feld]
            erster_chunk = store.presse_first_chunk_texts(fehlende_titel) if fehlende_titel else {}
        nur_titel = {pid for pid in titel_ids if pid not in im_feld and pid in erster_chunk}
        feld += [(pid, (0.0, erster_chunk[pid])) for pid in titel_ids if pid in nur_titel]
        # Was NUR über den Titel kam, muss klarer passen: „Stadion“ steht auch
        # über dem DFB-Pokalspiel im Marschwegstadion (−1,35). Die EU-Meldung
        # zum Neubau lag bei −0,28.
        treffer = _rerank_kontext(query, [(pid, t) for pid, (_s, t) in feld], top_k + len(nur_titel))
        return [(pid, sc) for pid, sc in treffer
                if pid not in nur_titel or sc >= TITEL_RERANK_MIN][:top_k]
    return _rerank_kontext(query, [(pid, t) for pid, (_s, t) in feld], top_k)


def embed_presse_missing(store) -> int:
    """Chunk-Vektoren für neue/geänderte PMs schreiben (hash-idempotent).
    Wird vom täglichen check_presse best-effort gerufen (fastembed nötig) und
    von embed_decisions.py im Wochenlauf als Backstop."""
    todo = store.presse_missing_embeddings()
    n = 0
    for p in todo:
        chunks = presse_chunks(p["text"])
        if not chunks:
            store.replace_presse_embeddings(p["id"], p["text_hash"], [])
            continue
        vecs = embed(chunks)
        store.replace_presse_embeddings(
            p["id"], p["text_hash"],
            [(chunks[i], vecs[i].tobytes()) for i in range(len(chunks))])
        n += len(chunks)
    return n


# ---- Anlagen (Task 33): Gutachten, Konzepte, Stellungnahmen ----------------
# Der schnelle Fragepfad lädt die Matrix nur bei Dokumentenbedarf, die
# gründliche Recherche grundsätzlich. Chunks sind größer gedeckelt als bei
# Vorlagen, weil Gutachten ihre Substanz über viele Seiten tragen.
ANLAGE_CHUNK_SIZE = 1100
ANLAGE_MAX_CHUNKS = 8
ANLAGE_PREFIX_MAX = 320

_anlage_matrix_cache: tuple | None = None  # (version, ids, texts, mat)


def anlage_chunks(raw_text: str, prefix: str = "") -> list[str]:
    """Anlagen-Text → überlappende Chunks mit Dokumentkontext.

    Label und Vorlagentitel stehen vor jedem Chunk. Sonst kann ein späterer
    Gutachtenabschnitt nicht mehr erkennen lassen, zu welchem Baugebiet er
    gehört. ``ANLAGE_CHUNK_SIZE`` deckelt weiterhin den fachlichen Text; der
    kurze Metadaten-Präfix kommt zusätzlich dazu, damit nicht weniger Seiten
    eines Gutachtens indexiert werden als vor v2.
    """
    from council.vorlagen import excerpt  # lazy: kein Modul-Import im Web-Pfad

    cleaned = excerpt(raw_text, ANLAGE_MAX_CHUNKS * ANLAGE_CHUNK_SIZE + CHUNK_OVERLAP)
    if not cleaned:
        return []
    prefix = " ".join((prefix or "").split())[:ANLAGE_PREFIX_MAX]
    out = []
    step = ANLAGE_CHUNK_SIZE - CHUNK_OVERLAP
    for start in range(0, len(cleaned), step):
        piece = cleaned[start:start + ANLAGE_CHUNK_SIZE].strip()
        if len(piece) >= 80:
            out.append(f"{prefix} — {piece}" if prefix else piece)
        if len(out) >= ANLAGE_MAX_CHUNKS:
            break
    return out


def embed_anlagen_missing(store, limit: int | None = None) -> int:
    """Chunk-Vektoren für neue/geänderte Anlagen (hash-idempotent). Gerufen von
    scripts/embed_anlagen.py (Einmal-Batch) und weekly_enrich als Backstop."""
    todo = store.anlagen_missing_embeddings(limit=limit)
    n = 0
    for a in todo:
        prefix = " | ".join(t for t in (
            a.get("label"),
            f"Vorlage {a.get('template_number')}: {a.get('template_title')}"
            if a.get("template_number") or a.get("template_title") else None,
        ) if t)
        chunks = anlage_chunks(a.get("raw_text") or "", prefix=prefix)
        if not chunks:
            store.replace_anlage_embeddings(a["document_id"], a["text_hash"], [])
            continue
        vecs = embed(chunks)
        store.replace_anlage_embeddings(
            a["document_id"], a["text_hash"],
            [(chunks[i], vecs[i].tobytes()) for i in range(len(chunks))])
        n += len(chunks)
    return n


def _anlage_matrix(store):
    global _anlage_matrix_cache
    version = store.anlage_embeddings_version()
    cache = _anlage_matrix_cache
    if cache is not None and cache[0] == version:
        return cache[1], cache[2], cache[3]
    with _matrix_locks["anlagen"]:
        cache = _anlage_matrix_cache
        if cache is not None and cache[0] == version:
            return cache[1], cache[2], cache[3]
        if hasattr(store, "iter_anlage_embeddings"):
            from council import vector_mmap

            mapped = vector_mmap.load_channel("anlagen", version, model=MODEL)
            if mapped is not None:
                ids, chunk_idxs, mat = mapped
            else:
                count, rows_iter = store.iter_anlage_embeddings()
                ids, chunk_idxs, mat = _stream_chunk_vectors(count, rows_iter)
            _anlage_matrix_cache = (version, ids, chunk_idxs, mat)
            return ids, chunk_idxs, mat
        import numpy as np

        rows = store.get_anlage_embeddings()
        ids = [r["document_id"] for r in rows]
        texts = [r["chunk_text"] for r in rows]
        if rows:
            buf = b"".join(bytes(r["vector"]) for r in rows)
            mat = np.frombuffer(buf, dtype="float32").reshape(len(ids), -1)
        else:
            mat = np.zeros((0, 0), dtype="float32")
        _anlage_matrix_cache = (version, ids, texts, mat)
        return ids, texts, mat


_ANLAGE_META_STOPP = {
    "anlage", "anlagen", "dokument", "dokumente", "welche", "welcher", "welchem",
    "steht", "sagt", "nennt", "wurde", "wurden", "fuer", "uber", "ueber",
    "beschluss", "beschlossen", "vorlage", "stadt", "oldenburger", "oldenburg",
}


def _anlage_meta_tokens(text: str) -> set[str]:
    folded = unicodedata.normalize("NFKD", (text or "").lower())
    folded = "".join(c for c in folded if not unicodedata.combining(c)).replace("ß", "ss")
    return {t for t in re.findall(r"[a-z0-9]+", folded)
            if len(t) >= 4 and t not in _ANLAGE_META_STOPP}


def _anlage_lexikalisch(store, query: str, expanded: str, limit: int) -> list[int]:
    """Exakte Dokument-/Ortsnennungen als Union zum Vektor-Vorfilter.

    Ein langer Gutachtentext kann seinen kurzen Titel im gemittelten Vektor
    überstimmen. Dann lag „Bodengutachten Kaiserstraße/Bleicherstraße“ trotz
    wortgleicher Metadaten außerhalb der zwölf semantischen Kandidaten. Dieser
    kleine Pfad rankt nur Metadaten und ersetzt weder Embedding noch Reranker.
    """
    question = f"{query} {expanded}"
    q_tokens = _anlage_meta_tokens(question)
    if not q_tokens:
        return []
    scored: list[tuple[float, int]] = []
    for row in store.anlagen_metadata_rows():
        label_tokens = _anlage_meta_tokens(row.get("label") or "")
        title_tokens = _anlage_meta_tokens(
            f"{row.get('template_number') or ''} {row.get('template_title') or ''}")
        label_hits = q_tokens & label_tokens
        title_hits = q_tokens & title_tokens
        # Ein Dokumenttyp im Label ist besonders aussagekräftig; Titelwörter
        # verankern das konkrete Vorhaben bzw. den Ort.
        score = 3.0 * len(label_hits) + 2.0 * len(title_hits)
        if label_tokens and len(" ".join(label_tokens)) >= 6 and label_tokens <= q_tokens:
            score += 4.0
        if score >= 2.0:
            scored.append((score, row["document_id"]))
    return [did for _score, did in sorted(scored, key=lambda x: (-x[0], -x[1]))[:limit]]


def search_anlagen(store, query: str, expanded: str, top_k: int = 6,
                   min_score: float = 0.45) -> list[tuple]:
    """Beste Anlagen (Gutachten, Konzepte) zur Frage →
    ``[(document_id, score, citation)]``. Vektor liefert Kandidaten (bester
    Chunk je Anlage), der Cross-Encoder bestätigt — kein BM25-Fallback. Der
    Kanal läuft nur, wenn der Rechercheplan Dokumentinhalte verlangt, und darf
    in schneller wie gründlicher Recherche leer sein."""
    try:
        ids, second, mat = _anlage_matrix(store)
    except Exception:  # noqa: BLE001 — ohne fastembed keine Anlagen
        return []
    if not ids:
        return []
    qv = embed([expanded])[0]
    scores = mat @ qv
    if _is_legacy_texts(second):
        best_all: dict[int, tuple[float, str]] = {}
        for did, text, s in zip(ids, second, scores):
            if s > best_all.get(did, (-1.0, ""))[0]:
                best_all[did] = (float(s), text)
        vektor = [(did, hit) for did, hit in best_all.items() if hit[0] >= min_score]
        kandidaten = sorted(vektor, key=lambda x: -x[1][0])[:max(top_k * 3, 12)]
        have = {did for did, _ in kandidaten}
        for did in _anlage_lexikalisch(store, query, expanded, max(top_k * 2, 8)):
            if did not in have and did in best_all:
                kandidaten.append((did, best_all[did]))
                have.add(did)
    else:
        best_all_idx: dict[int, tuple[float, int]] = {}
        for row_i, (did, s) in enumerate(zip(ids, scores)):
            sf = float(s)
            if sf > best_all_idx.get(did, (-1.0, -1))[0]:
                best_all_idx[did] = (sf, int(second[row_i]))
        vektor_idx = [(did, hit) for did, hit in best_all_idx.items() if hit[0] >= min_score]
        kandidaten_idx = sorted(vektor_idx, key=lambda x: -x[1][0])[:max(top_k * 3, 12)]
        have = {did for did, _ in kandidaten_idx}
        for did in _anlage_lexikalisch(store, query, expanded, max(top_k * 2, 8)):
            if did not in have and did in best_all_idx:
                kandidaten_idx.append((did, best_all_idx[did]))
                have.add(did)
        chunk_texts = store.anlage_chunk_texts([(did, cidx) for did, (_s, cidx) in kandidaten_idx])
        kandidaten = [(did, (s, chunk_texts.get((did, cidx), ""))) for did, (s, cidx) in kandidaten_idx]
    fundstellen = {did: t for did, (_s, t) in kandidaten}
    # Rückwärtskompatible Metadaten-Anreicherung: Sie verbessert alte Chunks
    # sofort; nach dem v2-Backfill steht derselbe Kontext bereits im Vektor.
    meta = {a["document_id"]: a for a in store.anlagen_by_ids(
        [did for did, _ in kandidaten])}
    paare = []
    for did, (_s, text) in kandidaten:
        a = meta.get(did, {})
        metadata = " | ".join(t for t in (
            a.get("label"),
            f"Vorlage {a.get('template_number')}: {a.get('template_title')}"
            if a.get("template_number") or a.get("template_title") else None,
        ) if t)
        # v2-Chunks tragen diese Metadaten bereits. Nicht doppeln: Der
        # Zusatzkanal-Reranker deckelt bewusst bei 150 Zeichen, und ein
        # doppelter langer Vorlagentitel würde die eigentliche Fundstelle ganz
        # aus seinem Sichtfenster schieben.
        kontext = text if metadata and text.startswith(metadata) else " | ".join(
            t for t in (metadata, text) if t)
        paare.append((did, kontext))
    bestaetigt = _rerank_kontext(query, paare, top_k)
    return [(did, s, fundstellen.get(did, "")) for did, s in bestaetigt]


_wb_matrix_cache: tuple | None = None  # (version, ids, mat)


def _wb_matrix(store):
    global _wb_matrix_cache
    version = store.wortbeitraege_embeddings_version()
    cache = _wb_matrix_cache
    if cache is not None and cache[0] == version:
        return cache[1], cache[2]
    with _matrix_locks["wb"]:
        cache = _wb_matrix_cache
        if cache is not None and cache[0] == version:
            return cache[1], cache[2]
        if hasattr(store, "iter_wortbeitraege_embeddings"):
            from council import vector_mmap

            mapped = vector_mmap.load_channel("wortbeitraege", version, model=MODEL)
            if mapped is not None:
                ids, mat = mapped
            else:
                count, rows_iter = store.iter_wortbeitraege_embeddings()
                ids, mat = _stream_vectors(count, rows_iter)
        else:
            import numpy as np

            rows = store.wortbeitraege_embedding_rows()
            ids = [r[0] for r in rows]
            if rows:
                buf = b"".join(bytes(r[1]) for r in rows)
                mat = np.frombuffer(buf, dtype="float32").reshape(len(ids), -1)
            else:
                mat = np.zeros((0, 0), dtype="float32")
        _wb_matrix_cache = (version, ids, mat)
        return ids, mat


_wb_daten_cache = None

#: So viel Vektor-Ähnlichkeit verliert eine alte Rede, wenn die Frage nicht
#: zurückblickt (``qa.alte_reden_grenze``). Gute Treffer liegen bei 0,55–0,75,
#: die Schwelle bei 0,45: Eine alte Rede, die klar besser passt, kommt weiter
#: durch, eine gleich gute macht einer neueren Platz. Gemessen auf Prod
#: (05.12.2026, 27 Gold-Fragen plus „jemals“-Frage, je acht Reden): alte Reden
#: unter den gewählten bei 0 → 59 von 220, 0,06 → 35, 0,10 → 19; die
#: Rückblick-Frage blieb bei 8 von 8, beim Bürgerbusch kamen 6 von 8 alte
#: weiter durch — dort ist die Debatte von 2012 die passende.
ALTE_REDEN_ABZUG = 0.10


def _wb_daten(store, ids: list[int]):
    """Sitzungsdatum je Zeile der Wortbeitrags-Matrix als ``YYYYMMDD``-Zahl
    (0 = unbekannt), gleich geordnet wie ``_wb_matrix`` und wie sie gecacht."""
    global _wb_daten_cache
    version = store.wortbeitraege_embeddings_version()
    cache = _wb_daten_cache
    if cache is not None and cache[0] == version:
        return cache[1]
    with _matrix_locks["wb_daten"]:
        cache = _wb_daten_cache
        if cache is not None and cache[0] == version:
            return cache[1]
        import numpy as np

        daten = store.wortbeitraege_sitzungsdaten()
        arr = np.array(
            [int((daten.get(i) or "0").replace("-", "")[:8]) for i in ids], dtype="int32")
        _wb_daten_cache = (version, arr)
        return arr


def search_wortbeitraege(store, query: str, expanded: str, top_k: int = 4,
                         min_score: float = 0.45, kandidaten: int | None = None,
                         pair_max: int | None = None,
                         text_ids: list[int] | None = None,
                         neueste_zuerst: bool = False,
                         alt_vor: str | None = None) -> list[tuple]:
    """Beste Wortbeiträge (Debatten, Anfragen, Einwohnerfragen) zur Frage →
    ``[(contribution_id, score)]``. Wie search_presse: Vektor liefert Kandidaten, der
    Cross-Encoder bestätigt — der Debatten-Block soll nur bei echter
    Einschlägigkeit kommen. BM25 nur als Fallback ohne Index.

    **Beide Texte werden eingebettet, es zählt der bessere Wert.** Die
    Gründliche Recherche reicht als ``expanded`` eine Facetten-Begriffsliste
    (Baufortschritt, Finanzierung, Haushaltsmittel, Vorlage, Beschluss …). Deren
    Vektor liegt nahe an fast allem, was mit Bauen und Geld zu tun hat: Bei „Wie
    ist der Stand beim Spielplatz auf dem Schlossplatz?" lagen 4.345 von 42.680
    Beiträgen über der Schwelle, und die drei Aussagen der Verwaltung, um die
    es ging, auf Rang 130 bis 277 — in den Cross-Encoder kamen nur die ersten 36
    (Gold-Test, 30.09.2026). Mit der Frage selbst lag dieselbe Aussage auf Rang
    7. Der Cross-Encoder war unschuldig: Er stellte sie, einmal im Feld, auf
    Platz 3, 10 und 12.

    ``kandidaten`` weitet das Feld vor dem Cross-Encoder (Vorgabe: dreimal
    ``top_k``, mindestens 12); die Gründliche Recherche liest mehr und darf mehr
    prüfen lassen. ``pair_max`` lässt den Cross-Encoder mehr vom Text lesen als
    die 150 Zeichen der Zusatzkanäle: Pienings Begründung zum Schlossplatz (569
    Zeichen; Planungsrecht, Denkmalschutz, Veranstaltungsflächen, Alternativen
    stehen hinten) bekam gekürzt −2,28, ganz −0,69 — der Cutoff liegt bei −1,5.

    ``alt_vor`` (``YYYY-MM-DD``): Reden aus Sitzungen davor verlieren
    :data:`ALTE_REDEN_ABZUG` an Ähnlichkeit. Seit das Archiv 2006 beginnt,
    konkurrieren 108.000 alte Reden mit; im Gold-Lauf vom 04.12.2026 waren 200
    von 1.243 gelesenen Reden von vor 2018 („Wie ist der Stand beim
    Spielplatz?“ las acht davon), und es fehlten 54 statt 42 Belege."""
    best: dict[int, float] = {}
    vektor_ok = False
    try:
        ids, mat = _wb_matrix(store)
        if ids:
            vektor_ok = True
            alt = None
            if alt_vor:
                daten = _wb_daten(store, ids)
                alt = (daten > 0) & (daten < int(alt_vor.replace("-", "")))
            import numpy as np

            texte_q = list(dict.fromkeys(t for t in (expanded, query) if (t or "").strip()))
            for qv in embed(texte_q):
                scores = mat @ qv
                if alt is not None:
                    scores = scores - ALTE_REDEN_ABZUG * alt
                for row_i in np.flatnonzero(scores >= min_score):
                    idx_i = int(row_i)
                    wid = ids[idx_i]
                    s = float(scores[idx_i])
                    if s > best.get(wid, -1.0):
                        best[wid] = s
    except Exception:  # noqa: BLE001 — ohne fastembed bleibt BM25
        pass
    if not vektor_ok:
        fallback: dict[int, float] = {}
        for wid, score in store.search_wortbeitraege_fts(f"{query} {expanded}", limit=top_k * 3):
            fallback.setdefault(wid, 0.01 + min(score, 50) / 1000)
        return sorted(fallback.items(), key=lambda x: -x[1])[:top_k]
    pool = kandidaten or max(top_k * 3, 12)
    feld = [wid for wid, _ in sorted(best.items(), key=lambda x: -x[1])[:pool]]
    # Beiträge, die die seltenen Wörter der Frage wörtlich nennen
    # (qa.speech_text_ids) — der Cross-Encoder entscheidet auch über sie.
    feld += [wid for wid in (text_ids or []) if wid not in set(feld)]
    rows = store.wortbeitraege_by_ids(feld)
    texte = {r["id"]: " — ".join(t for t in (r.get("top"), r.get("text")) if t)
             for r in rows}
    paare = [(wid, texte[wid]) for wid in feld if wid in texte]
    if not neueste_zuerst:
        return _rerank_kontext(query, paare, top_k, pair_max=pair_max)
    # Stand-Frage: Unter den bestätigten Beiträgen gewinnen die NEUESTEN. Beim
    # Schlossplatz lagen die Dezember-Beiträge im Reranker vor denen vom April
    # und füllten alle acht Plätze — der jüngere Stand fiel heraus.
    bestaetigt = _rerank_kontext(query, paare, len(paare), pair_max=pair_max)
    datum = {r["id"]: r.get("session_date") or "" for r in rows}
    return sorted(bestaetigt, key=lambda x: datum.get(x[0], ""), reverse=True)[:top_k]


#: Zusagen ohne Inhalt: „Ich sichere eine Antwort zu Protokoll zu", „wird
#: mitgenommen". Das ist Verfahren, keine Selbstverpflichtung — als Beleg
#: unter einer Antwort wäre es Füllmaterial. Am Bestand gemessen betrifft das
#: rund ein Viertel der 1.437 Zusagen.
_HOHLE_ZUSAGE = re.compile(
    r"(zu\s+protokoll|schriftlich\w*\s+(beantwortung|antwort)|"
    r"beantwortung\s+(der|dieser)\s+frage|nach(zu)?reichen|nachgereicht|"
    r"mitgenommen|mitnehmen|werde\s+sich\s+informieren|"
    r"sich\s+\w*\s?informieren\s+werde|zur\s+kenntnis\s+geben)", re.IGNORECASE)

#: Strenger als die anderen Zusatzkanäle: Ein Kanal, der NUR Zusagen zeigt,
#: darf keine thematisch schiefen liefern — beim Ärztemangel rutschte sonst
#: eine Kita-Fachkräfte-Zusage durch (gemessen 12.08.).
ZUSAGE_RERANK_MIN = float(os.environ.get("COUNCIL_ZUSAGE_RERANK_MIN", "-0.5"))


def search_zusagen(store, query: str, expanded: str, top_k: int = 2,
                   min_score: float = 0.42) -> list[tuple]:
    """Zusagen der Verwaltung zum Thema → ``[(contribution_id, score)]``.

    Eigener Kanal, weil sie im allgemeinen Debatten-Ranking untergehen: Über
    sechs Testfragen war genau EINER von 19 Belegen eine Zusage — und selbst
    auf „Was hat die Verwaltung zum Stadion zugesagt?" kam keine, obwohl
    einschlägige existieren („Die Stadt leistet einen Eigenkapitalzuschuss in
    Höhe von bis zu 15 Millionen Euro"). Grund: Zusagen sind kurz und nüchtern
    formuliert und verlieren jedes Duell gegen ausführliche Reden.

    Dabei sind sie der besondere Stoff: eine Selbstverpflichtung der
    Verwaltung, nachlesbar mit Datum. 1.437 stecken im Bestand.

    Gleiche Torwächter-Logik wie die anderen Kanäle — lieber leer als Rauschen.
    """
    ids_zusage = set(store.wortbeitrag_ids_nach_art("pledge"))
    if not ids_zusage:
        return []
    best: dict[int, float] = {}
    try:
        ids, mat = _wb_matrix(store)
        if not ids:
            return []
        import numpy as np

        qv = embed([expanded])[0]
        scores = mat @ qv
        for row_i in np.flatnonzero(scores >= min_score):
            idx_i = int(row_i)
            wid = ids[idx_i]
            if wid in ids_zusage:
                best[wid] = float(scores[idx_i])
    except Exception:  # noqa: BLE001 — ohne fastembed kein Zusagen-Kanal
        return []
    kandidaten = sorted(best.items(), key=lambda x: -x[1])[:max(top_k * 6, 16)]
    rows = store.wortbeitraege_by_ids([wid for wid, _ in kandidaten])
    texte = {r["id"]: " — ".join(t for t in (r.get("top"), r.get("text")) if t)
             for r in rows if not _HOHLE_ZUSAGE.search(r.get("text") or "")}
    return _rerank_kontext(query, [(wid, texte[wid]) for wid, _ in kandidaten if wid in texte],
                           top_k, min_rerank=ZUSAGE_RERANK_MIN)


#: Personen-Fragetyp: so viele Beiträge der Person prüft der Cross-Encoder.
#: Er kostet ~32 ms je Paar — das Feld bestimmt die Wartezeit, nicht der
#: Bestand der Person (Vielredner kommen auf ~800 Beiträge).
WB_PERSON_POOL = 120


def _person_pool(store, query: str, speeches: list[dict], n: int) -> list[dict]:
    """Die ``n`` Beiträge einer Person, die der Frage am ähnlichsten sind.

    Bis 11/2026 waren es die ``n`` NEUESTEN: Bei „Was hat Paul Behrens (SPD)
    zum Baumschutz gesagt?“ reichten 120 Beiträge nicht einmal bis 2025
    zurück — die Strategie von 2024 und der Schramperweg von 2023 kamen nie
    vor den Cross-Encoder (Gold Prod 09.11.2026: 12 % Abdeckung, 12 von 15
    Belegen fehlten). Ohne Vektorindex bleibt es bei den neuesten."""
    try:
        import numpy as np

        ids, mat = _wb_matrix(store)
        if not ids:
            return speeches[:n]
        pos = {wid: i for i, wid in enumerate(ids)}
        embedded = [r for r in speeches if r["id"] in pos]
        if not embedded:
            return speeches[:n]
        qv = embed([query])[0]
        scores = mat[np.array([pos[r["id"]] for r in embedded])] @ qv
        ranked = sorted(zip(scores.tolist(), range(len(embedded))), reverse=True)[:n]
        pool = [embedded[i] for _, i in ranked]
        # Beiträge ohne Embedding (frisch extrahiert) hängen hinten an — sie
        # sind die neuesten und fehlen sonst genau bei Stand-Fragen.
        fresh = [r for r in speeches if r["id"] not in pos][:max(0, n - len(pool))]
        return pool + fresh
    except Exception:  # noqa: BLE001 — ohne fastembed die neuesten
        return speeches[:n]


def search_wortbeitraege_von_person(store, query: str, nachname: str,
                                    top_k: int = 10, name: str = "") -> list[dict]:
    """Personen-Fragetyp: die zur Frage passenden Wortbeiträge EINER Person.
    Kandidaten sind alle Beiträge der Person — mit ``name`` über ihre
    Namensformen und ohne Namensvettern (``store.speeches_of_person``),
    sonst per Nachname, mit vollem Namen am Beitrag, wo er feststeht. Davon
    kommen die der Frage ähnlichsten in den Cross-Encoder (``_person_pool``),
    der die einschlägigen wählt. Ist die Frage so allgemein, dass nichts den
    Cutoff schafft („Was sagt X?"), kommen die neuesten Beiträge — die Person
    wurde ausdrücklich gefragt, leer wäre falsch.

    Einwohnerfragen fallen heraus: Eine Ratsperson fragt nicht in der
    Einwohnerfragestunde. Gleichnamige Einwohner tun es — ein „Paul Behrens“
    fragte dort zweimal nach den Sumpfeichen, und die Antwort hätte es dem
    Ratsherrn zugeschrieben (Gold-Fall behrens-baumschutz, Verbot X1)."""
    roh = (store.speeches_of_person(name) if name
           else store.speeches_of_surname(nachname))
    roh = [r for r in roh if r.get("kind") != "citizen_question"
           and "einwohnerfragestunde" not in (r.get("top") or "").lower()]
    if not roh:
        return []
    pool = _person_pool(store, query, roh, WB_PERSON_POOL) if len(roh) > WB_PERSON_POOL else roh
    paare = [(r["id"], " — ".join(t for t in (r.get("top"), r.get("text")) if t))
             for r in pool]
    bestaetigt = _rerank_kontext(query, paare, top_k)
    by_id = {r["id"]: r for r in roh}
    rows = [by_id[i] for i, _ in bestaetigt if i in by_id]
    if not rows:
        rows = roh[:min(6, top_k)]  # neueste zuerst (Store sortiert absteigend)
    return rows


#: Kandidatenfeld des Fraktions-Kanals — und der Grund, warum es groß sein muss:
#: Der frühere Deckel von 120 war ein GLOBALES Top-N, geschnitten VOR der
#: Fraktions-Auswahl. Genau dort verlieren die Beiträge zur Sache gegen das
#: bloße Wortfeld. Auf „Was ist die Baumschutzsatzung und wie kam es zu ihr?"
#: lagen 638 Beiträge über der Schwelle; die Reden aus den entscheidenden
#: Sitzungen (Behrens/SPD 0.507, Woltmann/CDU 0.505, Adler/BSW 0.504) standen
#: unter dem Schnitt, während Baum-Beiträge zu ganz anderen Tagesordnungspunkten
#: darüber lagen. Der Baustein zeigte danach je Fraktion EINEN Beitrag von
#: 2019/2021, CDU/BSW/FDP galten als „keine passenden Wortbeiträge" — obwohl
#: alle drei in der Satzungs-Debatte geredet hatten (Tims Befund 21.08.2026).
#: Deshalb: großes Feld, Auswahl je Fraktion, Torwächter entscheidet über die
#: Einschlägigkeit. Der Cross-Encoder kann das auch — er bewertete dieselben
#: 2025er-Reden mit −0.11 bis +0.35, deutlich über dem Cutoff.
WB_FRAKTION_POOL = int(os.environ.get("COUNCIL_WB_FRAKTION_POOL", "600"))
#: Deckel auf die Zahl der Fraktions-Töpfe (nach bestem Vektor-Score). Bremse
#: gegen die Rerank-Kosten: gemessen ~32 ms je Paar, also ~3 s bei 20 Töpfen ×
#: 5 Beiträgen. Wer hier hochgeht, bezahlt es in Latenz des Bausteins.
WB_FRAKTION_LABELS = int(os.environ.get("COUNCIL_WB_FRAKTION_LABELS", "20"))
#: With a time window: up to this many speeches per party, as long as all
#: parties together stay within the pairs of the selection without one.
WB_FRAKTION_SINCE = 10
WB_FRAKTION_PAIRS = 80


def search_wortbeitraege_je_fraktion(store, query: str, expanded: str,
                                     je_partei: int = 5, min_score: float = 0.45,
                                     since: str | None = None) -> list[tuple]:
    """Kandidaten für den Parteien-Baustein: FRAKTIONS-BEWUSST gesammelt.
    Das globale Top-24 der normalen Suche bestand zur Hälfte aus Beiträgen
    ohne Fraktion (Verwaltungsantworten, Referenten) — übrig blieben 1–3
    Beiträge je Partei, die „Parteimeinung" war real eine Einzel-Paraphrase
    (Tims Befund 10.08.). Hier: Vektor-Scan → Beiträge ohne Fraktion raus →
    je Fraktion die besten ``je_partei`` → EIN Torwächter-Rerank über alle.

    Die Auswahl je Fraktion läuft über das GANZE Kandidatenfeld (siehe
    ``WB_FRAKTION_POOL``) — ein globaler Vorschnitt hätte die Beiträge zur
    Sache gegen das Wortfeld verloren.

    ``since`` (ISO date, ``qa.debate_since``) keeps to the debate the cited
    decisions belong to. The pots then follow the PARTY, not the spelling in the
    minutes, and hold more speeches: with the old councils gone there are fewer
    of them, so the cross-encoder reads no more pairs than before. Without
    ``since`` the selection stays as it was — the answer itself calls it that way
    and was measured that way."""
    from council.qa import _fraktions_label, ratspartei_label

    ids, mat = _wb_matrix(store)
    if not ids:
        return []
    qv = embed([expanded])[0]
    scores = mat @ qv
    erlaubt = store.speech_ids_since(since) if since else None
    kandidaten = sorted(
        ((wid, float(s)) for wid, s in zip(ids, scores)
         if s >= min_score and (erlaubt is None or wid in erlaubt)),
        key=lambda x: -x[1])[:WB_FRAKTION_POOL]
    rows = store.wortbeitraege_by_ids([wid for wid, _ in kandidaten])
    text_von = {r["id"]: " — ".join(t for t in (r.get("top"), r.get("text")) if t) for r in rows}
    partei_von = {r["id"]: (ratspartei_label(r.get("party")) if since else None)
                  or _fraktions_label(r.get("party")) for r in rows}
    # Welche Fraktionen überhaupt antreten: die mit dem besten Einzeltreffer.
    bester: dict[str, float] = {}
    for wid, s in kandidaten:
        label = partei_von.get(wid)
        if label and s > bester.get(label, -1.0):
            bester[label] = s
    zugelassen = {label for label, _ in
                  sorted(bester.items(), key=lambda kv: -kv[1])[:WB_FRAKTION_LABELS]}
    if since and zugelassen:
        je_partei = max(je_partei, min(WB_FRAKTION_SINCE, WB_FRAKTION_PAIRS // len(zugelassen)))
    je_gruppe: dict[str, int] = {}
    auswahl: list[tuple] = []
    for wid, s in kandidaten:
        label = partei_von.get(wid)
        if not label or label not in zugelassen:
            continue  # Verwaltung/Einwohner verstopfen keine Fraktions-Slots
        if je_gruppe.get(label, 0) >= je_partei:
            continue
        je_gruppe[label] = je_gruppe.get(label, 0) + 1
        auswahl.append((wid, s))
    # Meinungs-Framing für den Torwächter: Auf eine Sachstands-Frage („Wie ist
    # der Stand …?") bewertet der Cross-Encoder Meinungs-Reden als wenig
    # relevant und ließ kaum Fraktions-Beiträge durch (Tims Befund 10.08.) —
    # der Baustein fragt aber genau nach den Positionen.
    return _rerank_kontext(f"Positionen und Meinungen der Fraktionen zu: {query}",
                           [(wid, text_von[wid]) for wid, _ in auswahl],
                           top_k=len(auswahl))


def embed_wortbeitraege_missing(store) -> int:
    """Ein Vektor je neuem Wortbeitrag (Texte sind auf 2000 Zeichen gekappt,
    Chunking unnötig). Gerufen vom Extraktions-Skript und als Backstop von
    embed_decisions.py."""
    import hashlib

    todo = store.wortbeitraege_missing_embeddings()
    n = 0
    for batch_start in range(0, len(todo), 64):
        batch = todo[batch_start:batch_start + 64]
        texts = [" — ".join(t for t in (w["top"], w["text"]) if t)[:2000] for w in batch]
        vecs = embed(texts)
        for w, text, vec in zip(batch, texts, vecs):
            # Fingerabdruck des Textes, um unveränderte Beiträge zu
            # überspringen — keine Sicherheitsfunktion.
            h = hashlib.sha1(text.encode("utf-8"),
                             usedforsecurity=False).hexdigest()[:16]
            store.replace_wortbeitrag_embedding(w["id"], h, vec.tobytes())
            n += 1
    return n


def embed_vorlagen_missing(store, batch: int = 256, *, progress: bool = False) -> int:
    """Chunk-Vektoren für alle noch nicht (oder mit altem Text) eingebetteten
    Vorlagen berechnen — einschließlich aktueller Vorlagen ohne Beschluss.
    Hash-idempotent; gerufen täglich von check_protocols.py (best-effort) und
    als Wochen-Backstop von embed_decisions.py."""
    todo = store.vorlagen_missing_embeddings()
    if not todo:
        return 0
    if progress:
        print(f"Embedding Vorlagen-Chunks für {len(todo)} Vorlagen…", flush=True)
    n_chunks = 0
    for start in range(0, len(todo), batch):
        block = todo[start:start + batch]
        chunk_lists = [vorlage_chunks(v["raw_text"]) for v in block]
        flat = [c for chunks in chunk_lists for c in chunks]
        if not flat:
            continue
        cvecs = embed(flat)
        pos = 0
        for v, chunks in zip(block, chunk_lists):
            if not chunks:
                continue
            rows_v = [(chunks[j], cvecs[pos + j].tobytes()) for j in range(len(chunks))]
            pos += len(chunks)
            store.replace_vorlage_embeddings(v["template_number"], v["text_hash"], rows_v)
            n_chunks += len(chunks)
        if progress:
            print(f"  {min(start + batch, len(todo))}/{len(todo)}", flush=True)
    return n_chunks


def search_vorlagen(store, qv, top_k: int = 12, min_score: float = 0.35) -> list[tuple]:
    """Beste Vorlagen zu einem Query-Vektor → ``[(template_number, score, chunk_text)]``,
    je Vorlage zählt ihr bester Chunk (dessen Text wandert in das Rerank-Paar).
    Leer, solange der Chunk-Index nicht gebaut ist (embed_decisions.py)."""
    nrs, second, mat = _vorlage_matrix(store)
    if not nrs:
        return []
    scores = mat @ qv
    if _is_legacy_texts(second):
        best: dict[str, tuple[float, str]] = {}
        for nr, text, s in zip(nrs, second, scores):
            if s >= min_score and s > best.get(nr, (-1.0, ""))[0]:
                best[nr] = (float(s), text)
        ranked = sorted(best.items(), key=lambda x: -x[1][0])[:top_k]
        return [(nr, s, text) for nr, (s, text) in ranked]
    import numpy as np

    best_idx: dict[str, tuple[float, int]] = {}
    for row_i in np.flatnonzero(scores >= min_score):
        idx_i = int(row_i)
        nr = nrs[idx_i]
        s = float(scores[idx_i])
        if s > best_idx.get(nr, (-1.0, -1))[0]:
            best_idx[nr] = (s, int(second[idx_i]))
    ranked_idx = sorted(best_idx.items(), key=lambda x: -x[1][0])[:top_k]
    if not ranked_idx:
        return []
    texts_map = store.vorlage_chunk_texts([(nr, cidx) for nr, (_s, cidx) in ranked_idx])
    return [(nr, s, texts_map.get((nr, cidx), "")) for nr, (s, cidx) in ranked_idx]
