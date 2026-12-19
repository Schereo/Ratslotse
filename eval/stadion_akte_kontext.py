#!/usr/bin/env python3
"""Separate reproduzierbare Gegenprobe für den finalen Prompt & Fehlaktivierungen.

Ergänzt die unveränderten 20 Grundfälle aus ``eval/cases_stadion_akte.json``
(``eval/stadion_akte_eval.py``) um gezielte, rein lokale Prüfungen der Befunde
K1, H1–H6 und 26/0944 aus dem Backend-Review — jeweils im direkten Vergleich
**Flag AUS (``themenakten=False``)** gegen **Flag AN (``themenakten=True``)**.

Arbeitsweise (streng read-only, keine Produktänderungen, 0 API-Kosten):

- Öffnet ``data/council.sqlite`` mit ``mode=ro`` und ``PRAGMA query_only=ON``.
  Optional (``--materialisiert``) materialisiert ``themenakten.build(store)``
  die Tabellen ``council_curated_dossier_*`` ausschließlich in RAM-only
  ``TEMP``-Tabellen (``PRAGMA temp_store=MEMORY``), anschließend wird erneut
  ``PRAGMA query_only=ON`` gesetzt — die Datei auf Platte bleibt garantiert
  unverändert.
- **Direkt geprüfte reale Pipeline-Funktionen (``council/``):**
  ``themenakten.match_dossier``, ``themenakten.load_dossier``,
  ``themenakten.filter_foreign_context``, ``themenakten.build`` (bei
  ``--materialisiert``), ``akte_suche.sammlungsfrage``,
  ``akte_suche.material``, ``akte_suche.kern``, ``akte_suche.letzte_station``,
  ``qa.press_title_ids``, ``qa.seltene_vorlagen_fuer``,
  ``qa.alte_reden_grenze``, ``qa.alte_reden_hinten``, ``qa.latest_intent``,
  ``qa.latest_topic_context``, ``qa.finde_aktuelle_vorlagen``,
  ``qa.aktuelle_vorlagen_block``, ``qa.debatten_diaet``, ``vorlagen.excerpt``,
  ``store.subvotes_of`` und der reale finale Prompt-Builder
  ``qa._answer_messages``.
- **Nachgebildete Router-Schritte:** Bildet die Aufrufreihenfolge aus
  ``web/backend/app/routers/council.py`` nach (``eval/`` darf laut
  ``tests/test_schichten.py`` kein ``app`` importieren). Mit
  ``--router-stand vor-fix`` lässt sich zum Differenzvergleich zusätzlich der
  frühere Stand vor den Router-Fixes nachstellen; mit ``--router-flag-pfad``
  wird wie im echten Router ``use_curated=None`` über ``FEATURE_FLAGS``
  aufgerufen (prüft den realen ``allow_compute=False``-Rückfall auf
  unmaterialisierten Snapshots).

Simulationsgrenzen (werden bei jedem Lauf mit ausgegeben):

1. Kein Live-LLM (keine ``qa.analyse_query``-Expansion, kein LLM-Reranking,
   keine ``nachrecherche_anfragen``, keine generative Antwortqualität).
2. Alle 5 Embedding-Tabellen in ``data/council.sqlite`` sind lokal leer
   (0 Zeilen): Einstieg über lokalen FTS (``search_decisions_fts``) bzw.
   feste verifizierte Beschluss-IDs; ``_naechste`` / ``_select_speeches_budgeted``
   laufen im Ohne-Vektor-Fallback; Vorab-Presse nutzt den realen Titelkanal
   ``qa.press_title_ids``.
3. Router-Klebecode aus ``web/backend/app/routers/council.py`` wird wegen der
   Schichtengrenze (``eval`` ↛ ``app``) nachvollzogen; künftige Fixes direkt in
   ``council.py`` sowie Router-Nebeneffekte (z. B. ``qa.seltene_vorlagen_fuer``
   oder ``qa.sort_verlauf``) müssen beim Nachtest zusätzlich direkt gegen
   ``app.routers.council.ask`` gegengeprüft werden (Repro-Befehl in
   ``docs/stadion-audit.md``).
4. Ohne ``--materialisiert`` enthält die lokale Read-only-DB keine
   ``council_curated_dossier_*``-Tabellen. Mit ``use_curated=True`` rechnet
   ``themenakten`` on-the-fly; im echten Router (``use_curated=None`` →
   ``allow_compute=False``, reproduzierbar über ``--router-flag-pfad``) fällt
   eine unmaterialisierte DB lautlos auf die Standard-Akte zurück.

    .venv/bin/python eval/stadion_akte_kontext.py
    .venv/bin/python eval/stadion_akte_kontext.py --zeigen
    .venv/bin/python eval/stadion_akte_kontext.py --materialisiert --router-flag-pfad --zeigen
    .venv/bin/python eval/stadion_akte_kontext.py --router-stand vor-fix
    .venv/bin/python eval/stadion_akte_kontext.py --json /tmp/stadion_kontext.json
"""
from __future__ import annotations

import argparse
import inspect
import json
import os
import re
import sqlite3
import sys
import time
from collections.abc import Iterator
from contextlib import contextmanager
from datetime import UTC, datetime
from pathlib import Path
from typing import Any

WURZEL = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(WURZEL))

from council import akte_suche, qa, themenakten, vorlagen as vorlagen_mod  # noqa: E402
from council.store import CouncilStore  # noqa: E402

DEFAULT_DB = WURZEL / "data" / "council.sqlite"
QA_ANSWER_N = 20

#: Die 7 belegten Protokoll-/Einwohnerfrage-Beiträge nach Juni 2026 (H3).
H3_SPEECH_IDS: tuple[int, ...] = (130197, 130440, 130442, 130444, 130445, 130449, 46281)

#: Fremd-PMs, die qa.press_title_ids bei „Stadion“-Fragen vorab lädt (H1).
H1_FREMD_PM_IDS: tuple[int, ...] = (3638, 3613, 791, 3453, 3162)

#: Kernbeschlüsse des Stadionneubaus Maastrichter Straße (Leck-Indikatoren bei K1/H6).
STADION_KERN_DECS: tuple[int, ...] = (20947, 20949, 20950, 20885, 19127)

#: Fakten-Sonden im 5-seitigen Bericht 26/0944 (AFB 02.12.2026).
P26_0944_SIGNALE: tuple[tuple[str, str], ...] = (
    ("festpreis_57_3", r"57\.339|57,3"),
    ("beihilfe_75", r"75\.488|75\s*Mio"),
    ("betrieb_2039", r"3\.525|3,53|2039"),
    ("fehlbetrag_2027", r"991\.500"),
    ("abgerufen_2_7", r"2\.704\.870"),
    ("zahlungsplan_5_48", r"5\.483\.000"),
    ("vfb_miete_3_5", r"3,5\s*Prozent|Stadionmiete"),
    ("altlast_8_7", r"8,7\s*Millionen"),
    ("ovg_normenkontroll", r"Normenkontroll"),
    ("ovg_gericht", r"Oberverwaltungsgericht"),
    ("aufschiebende_wirkung", r"aufschiebende\s+Wirkung"),
)


# --------------------------------------------------------------------------- #
# Read-only Store & DB-Metadaten
# --------------------------------------------------------------------------- #

def open_ro_store(db_path: Path, *, materialize_ram: bool = False) -> tuple[CouncilStore, dict[str, Any]]:
    """Öffnet ``CouncilStore`` garantiert read-only (URI ``mode=ro`` + ``query_only``).

    Bei ``materialize_ram=True`` werden ``council_curated_dossier_matters`` und
    ``council_curated_dossier_items`` ausschließlich als ``TEMP``-Tabellen im
    Arbeitsspeicher (``PRAGMA temp_store=MEMORY``) über ``themenakten.build``
    befüllt und danach per ``PRAGMA query_only=ON`` eingefroren. Die
    SQLite-Datei auf Platte bleibt jederzeit read-only geöffnet.
    """
    resolved = db_path.resolve()
    if not resolved.is_file():
        raise FileNotFoundError(f"Datenbank nicht gefunden: {resolved}")
    store = CouncilStore.__new__(CouncilStore)
    store._path = resolved
    store._ratslotse_db_path = None
    conn = sqlite3.connect(f"file:{resolved}?mode=ro", uri=True, check_same_thread=False)
    conn.row_factory = sqlite3.Row
    store._conn = conn
    store._sammelt = False
    store._kanon = None
    store._varianten_cache = None
    store._runtime_places_cache = None
    store._place_aliases_cache = None
    ram_stats: dict[str, Any] = {}
    if materialize_ram:
        conn.execute("PRAGMA temp_store = MEMORY")
        conn.execute(
            "CREATE TEMP TABLE council_curated_dossier_matters ("
            "dossier_key TEXT NOT NULL, matter_id INTEGER NOT NULL, "
            "subtopic TEXT NOT NULL, source TEXT NOT NULL, "
            "reason TEXT NOT NULL DEFAULT '', PRIMARY KEY (dossier_key, matter_id))"
        )
        conn.execute(
            "CREATE TEMP TABLE council_curated_dossier_items ("
            "dossier_key TEXT NOT NULL, item_type TEXT NOT NULL, item_id INTEGER NOT NULL, "
            "subtopic TEXT NOT NULL, source TEXT NOT NULL, "
            "reason TEXT NOT NULL DEFAULT '', PRIMARY KEY (dossier_key, item_type, item_id))"
        )
        ram_stats = themenakten.build(store)
    conn.execute("PRAGMA query_only = ON")
    return store, ram_stats


def db_snapshot_info(conn: sqlite3.Connection) -> dict[str, Any]:
    """Liest Embedding-Zahlen und Materialisierungsstand read-only aus."""
    emb_tables = (
        "council_embeddings",
        "council_speeches_embeddings",
        "council_press_embeddings",
        "council_template_embeddings",
        "council_anlage_embeddings",
    )
    emb = {t: int(conn.execute(f"SELECT count(*) FROM {t}").fetchone()[0]) for t in emb_tables}
    cur_tbls = {
        r[0] for r in conn.execute(
            "SELECT name FROM sqlite_master WHERE type='table' AND name LIKE 'council_curated_dossier_%'"
        )
    }
    cur_counts = {
        t: int(conn.execute(f"SELECT count(*) FROM {t}").fetchone()[0])
        for t in sorted(cur_tbls)
    }
    built_at = conn.execute("SELECT max(built_at) FROM council_matters").fetchone()[0]
    return {
        "matters_built_at": built_at,
        "embeddings": emb,
        "curated_tables_in_db": cur_counts,
    }


# --------------------------------------------------------------------------- #
# Realer Prompt-Pipeline-Nachbau über council.* (Flag AUS vs. Flag AN)
# --------------------------------------------------------------------------- #

def _hat_use_curated() -> bool:
    return "use_curated" in inspect.signature(akte_suche.material).parameters


@contextmanager
def _feature_flags_env(themenakten_an: bool) -> Iterator[None]:
    """Setzt ``FEATURE_FLAGS`` temporär für den echten Router-Flag-Pfad (``use_curated=None``)."""
    vorher = os.environ.get("FEATURE_FLAGS")
    os.environ["FEATURE_FLAGS"] = (
        "akten-suche,akten-zeitleiste,themenakten" if themenakten_an else "akten-suche,akten-zeitleiste"
    )
    try:
        yield
    finally:
        if vorher is None:
            os.environ.pop("FEATURE_FLAGS", None)
        else:
            os.environ["FEATURE_FLAGS"] = vorher


def _material(
    store: CouncilStore,
    frage: str,
    candidates: list[dict[str, Any]],
    *,
    use_curated: bool,
    router_flag_pfad: bool = False,
) -> dict[str, Any]:
    if not _hat_use_curated():
        return akte_suche.material(store, frage, candidates)
    if router_flag_pfad:
        with _feature_flags_env(use_curated):
            return akte_suche.material(store, frage, candidates)
    return akte_suche.material(store, frage, candidates, use_curated=use_curated)


def _kern(
    store: CouncilStore,
    zitiert: list[int],
    frage: str,
    *,
    use_curated: bool,
    router_flag_pfad: bool = False,
) -> dict[str, Any]:
    if not _hat_use_curated():
        return akte_suche.kern(store, zitiert, frage)
    if router_flag_pfad:
        with _feature_flags_env(use_curated):
            return akte_suche.kern(store, zitiert, frage)
    return akte_suche.kern(store, zitiert, frage, use_curated=use_curated)


def _fts_candidates(store: CouncilStore, frage: str, limit: int = 40) -> list[dict[str, Any]]:
    hits = store.search_decisions_fts(frage, limit=limit)
    ids = [int(i) for i, _, _ in hits]
    by_id = {d["id"]: d for d in store.get_decisions_by_ids(ids)}
    return [by_id[i] for i in ids if i in by_id]


def baue_finalen_prompt(
    store: CouncilStore,
    frage: str,
    initial_candidates: list[dict[str, Any]],
    *,
    use_curated: bool,
    typ: str = "topic",
    mit_vorab_presse: bool = True,
    mit_vorab_debatten: bool = True,
    router_stand: str = "aktuell",
    router_flag_pfad: bool = False,
) -> dict[str, Any]:
    """Führt die reale ``council.*``-Pipeline bis ``qa._answer_messages`` aus.

    Bildet die Reihenfolge aus ``web/backend/app/routers/council.py`` nach:

    - ``router_stand="aktuell"`` (Standard): spiegelt die aktuellen
      Router-Schritte wider — inkl. ``themenakten.filter_foreign_context``
      (``council.py:7120``), ``auszug_kuratiert`` (``7151``), Skip von
      ``qa.alte_reden_hinten`` bei Subtopic ``vorgeschichte`` (``7209``),
      Übernahme von ``announced[*]["excerpt"]`` in ``aktuelle_vorlagen``
      (``7269``) sowie kuratierte Promotion + Bereinigung von
      ``all_decision_ids`` in ``ctx`` VOR ``qa.latest_topic_context``
      (``7537``).
    - ``router_stand="vor-fix"``: alter Router-Stand vor diesen Fixes (für
      reproduzierbare Vorher/Nachher-Differenz).
    """
    candidates = [dict(c) for c in initial_candidates]
    aktuell = router_stand == "aktuell"

    # 1. Vorab-Presse (ohne Embeddings: der reale Titelkanal aus council.py:6918)
    presse_rows: list[dict[str, Any]] = []
    vorab_presse_ids: list[int] = []
    if mit_vorab_presse:
        top_p = qa.ASK_PRESSE_TOP_STAND if qa.stand_or_recency(frage) else qa.ASK_PRESSE_TOP
        vorab_presse_ids = qa.press_title_ids(store, frage)[:top_p]
        presse_rows = store.presse_by_ids(vorab_presse_ids)

    # 2. Vorab-Debatten (Aussprache zu den ersten DEBATTE_ANKER_KOPF Beschlüssen)
    debatten_rows: list[dict[str, Any]] = []
    if mit_vorab_debatten and candidates:
        debatten_rows = list(
            store.wortbeitraege_zu_beschluessen(
                candidates[: qa.DEBATTE_ANKER_KOPF], max_gesamt=qa.ANKER_AUSSPRACHE_MAX
            )
        )

    # 3. Akte über akte_suche.material (reale Funktion)
    sammlung = akte_suche.sammlungsfrage(frage)
    akte: dict[str, Any] | None = None
    akte_beschluesse: list[dict[str, Any]] = []
    t0 = time.perf_counter()
    if not sammlung and candidates:
        akte = _material(
            store, frage, candidates, use_curated=use_curated, router_flag_pfad=router_flag_pfad
        )
        if aktuell and akte.get("curated") and hasattr(themenakten, "filter_foreign_context"):
            d_key = str((akte.get("akte") or {}).get("curated_dossier") or "")
            presse_rows, candidates, debatten_rows = themenakten.filter_foreign_context(
                d_key,
                frage,
                press=presse_rows,
                decisions=candidates,
                speeches=debatten_rows,
                keep_decision_ids=set(akte.get("all_decision_ids") or ()),
                keep_press_ids={int(p["id"]) for p in akte["press"]},
                keep_speech_ids={int(w["id"]) for w in akte["speeches"]},
            )
        have_d = {c["id"] for c in candidates}
        akte_beschluesse = [
            d for d in akte["decisions"] if d["id"] not in have_d
        ][: akte_suche.BESCHLUESSE]
        candidates += akte_beschluesse
        have_w = {w["id"] for w in debatten_rows}
        debatten_rows += [w for w in akte["speeches"] if w["id"] not in have_w]
        if aktuell:
            kurat_auszug = {
                p["id"]: p["auszug_kuratiert"]
                for p in akte["press"] if p.get("auszug_kuratiert")
            }
            if kurat_auszug:
                for p in presse_rows:
                    if p["id"] in kurat_auszug:
                        p["auszug_kuratiert"] = kurat_auszug[p["id"]]
        have_p = {p["id"] for p in presse_rows}
        presse_rows += [p for p in akte["press"] if p["id"] not in have_p]
    material_ms = round((time.perf_counter() - t0) * 1000, 1)

    # 4. Alte Reden nach hinten / deckeln (council.py:7209)
    debatten_vor_alte = len(debatten_rows)
    alte_grenze = qa.alte_reden_grenze(frage)
    skip_alte = bool(
        aktuell
        and akte
        and akte.get("curated")
        and "vorgeschichte" in ((akte.get("akte") or {}).get("subtopics") or ())
    )
    if not skip_alte:
        debatten_rows = qa.alte_reden_hinten(debatten_rows, alte_grenze)
    debatten_nach_alte = len(debatten_rows)

    # 5. Aktuelle Vorlagen (Zwischenzone ohne Protokoll, council.py:7266-7297)
    aktuelle_vorlagen = qa.finde_aktuelle_vorlagen(store, frage, frage)
    if aktuell and akte and akte.get("curated"):
        by_nr = {
            str(v.get("template_number") or "").strip(): v
            for v in aktuelle_vorlagen if v.get("template_number")
        }
        for st in akte.get("announced") or []:
            nr = str(st.get("template_number") or "").strip()
            auszug = st.get("excerpt") or ""
            if not nr or not auszug:
                continue
            if nr in by_nr:
                by_nr[nr]["excerpt"] = auszug
            else:
                eintrag = {
                    "kvonr": st.get("kvonr"),
                    "template_number": nr,
                    "title": st.get("title") or "",
                    "session_date": st.get("date") or "",
                    "committee": st.get("committee") or "",
                    "item_number": None,
                    "excerpt": auszug,
                    "anchored": False,
                    "kuerzel": "",
                }
                aktuelle_vorlagen.append(eintrag)
                by_nr[nr] = eintrag
    extra_block = qa.aktuelle_vorlagen_block(aktuelle_vorlagen) if aktuelle_vorlagen else ""

    # 6. ctx + Promotion + latest_topic_context (council.py:7536-7572)
    ctx = candidates[:QA_ANSWER_N]
    latest_topic = typ in ("topic", "history") and qa.latest_intent(frage)
    latest_before_promo: int | None = None
    if latest_topic:
        _, lr_raw = qa.latest_topic_context(list(ctx), frage, frage)
        latest_before_promo = int(lr_raw["id"]) if lr_raw else None

    if aktuell and akte and akte.get("curated"):
        curated_sel_ids = {d["id"] for d in akte["decisions"][: akte_suche.BESCHLUESSE]}
        all_dos_ids = set(akte.get("all_decision_ids") or ())
        drop_ids = all_dos_ids - curated_sel_ids
        if drop_ids:
            ctx = [c for c in ctx if c["id"] not in drop_ids]
        im_ctx = {c["id"] for c in ctx}
        cand_by_id = {c["id"]: c for c in candidates}
        for d in akte["decisions"][: akte_suche.BESCHLUESSE]:
            if d["id"] not in im_ctx:
                ctx.append(cand_by_id.get(d["id"]) or d)
                im_ctx.add(d["id"])

    latest_topic_override: Any = qa._LATEST_AUTO
    latest_actual: int | None = None
    latest_actual_outcome: str | None = None
    if latest_topic:
        ctx, latest_real = qa.latest_topic_context(ctx, frage, frage)
        latest_topic_override = latest_real
        if latest_real:
            latest_actual = int(latest_real["id"])
            latest_actual_outcome = str(latest_real.get("outcome") or "")

    # 7. Nicht-kuratierte Akten-Beschlüsse (und bei vor-fix: späte kuratierte Promotion)
    if akte_beschluesse:
        im_ctx = {c["id"] for c in ctx}
        ctx = ctx + [d for d in akte_beschluesse if d["id"] not in im_ctx]
    if not aktuell and akte and akte.get("curated"):
        im_ctx = {c["id"] for c in ctx}
        cand_by_id = {c["id"]: c for c in candidates}
        for d in akte["decisions"][: akte_suche.BESCHLUESSE]:
            if d["id"] not in im_ctx:
                ctx.append(cand_by_id.get(d["id"]) or d)
                im_ctx.add(d["id"])

    # Vergleichswert: was latest_topic_context NACH kompletter Promotion gewählt hätte
    latest_after_promo: int | None = None
    if latest_topic:
        _, lr_after = qa.latest_topic_context(list(ctx), frage, frage)
        latest_after_promo = int(lr_after["id"]) if lr_after else None

    # Subvotes + Vorlagenauszug (350 Zeichen, wie council.py:7660)
    teile = store.subvotes_of(ctx)
    for c in ctx:
        if teile.get(c["id"]):
            c["subvotes"] = teile[c["id"]]
    vtexts = store.vorlage_texts_for([c.get("template_number") or "" for c in ctx])
    for c in ctx:
        nr = (c.get("template_number") or "").strip()
        if nr and vtexts.get(nr):
            c["vorlage_excerpt"] = vorlagen_mod.excerpt(vtexts[nr], 350)

    # 8. akte_prompt + debatten_diaet + REALES qa._answer_messages
    akte_prompt: dict[str, Any] | None = None
    if akte and not sammlung:
        prompt_announced = list(akte.get("announced") or [])
        if aktuell:
            vorlagen_mit_auszug = {
                str(v.get("template_number") or "").strip()
                for v in aktuelle_vorlagen
                if v.get("template_number") and (v.get("excerpt") or v.get("raw_text"))
            }
            prompt_announced = [
                (
                    {k: v for k, v in st.items() if k != "excerpt"}
                    if str(st.get("template_number") or "").strip() in vorlagen_mit_auszug
                    else st
                )
                for st in prompt_announced
            ]
        akte_prompt = {
            "decision_ids": {d["id"] for d in akte["decisions"]},
            "speech_ids": {w["id"] for w in akte["speeches"]},
            "press_ids": {p["id"] for p in akte["press"]},
            "announced": prompt_announced,
        }
    keep = set(akte_prompt["speech_ids"]) if akte_prompt else set()
    debatten_prompt = qa.debatten_diaet(debatten_rows, ctx, keep)

    msgs, _extra = qa._answer_messages(
        frage,
        ctx,
        typ=typ,
        presse=presse_rows,
        debatten=debatten_prompt,
        akte=akte_prompt,
        extra_block=extra_block,
        latest_override=latest_topic_override,
    )
    prompt_text = str(msgs[0]["content"])

    # Abschnitte im finalen Prompt zerlegen (für präzise Leck-Diagnose)
    pos_akte = prompt_text.find("AKTE DES VORGANGS")
    pos_aktuelles = prompt_text.find("AKTUELLES VON DER STADT")
    aktuelles_block = ""
    if pos_aktuelles != -1:
        ende = prompt_text.find("\n\n", pos_aktuelles)
        aktuelles_block = prompt_text[pos_aktuelles : (ende if ende != -1 else len(prompt_text))]

    return {
        "prompt": prompt_text,
        "prompt_chars": len(prompt_text),
        "sammlungsfrage": sammlung,
        "material_ms": material_ms,
        "curated": bool(akte and akte.get("curated")),
        "akte_meta": (akte or {}).get("akte") or {},
        "vorab_presse_ids": vorab_presse_ids,
        "akte_presse_ids": [p["id"] for p in (akte or {}).get("press") or []],
        "prompt_presse_ids_gesamt": [p["id"] for p in presse_rows],
        "aktuelles_block": aktuelles_block,
        "pos_akte": pos_akte,
        "ctx_ids": [c["id"] for c in ctx],
        "akte_decision_ids": [d["id"] for d in (akte or {}).get("decisions") or []],
        "akte_speech_ids": [w["id"] for w in (akte or {}).get("speeches") or []],
        "prompt_speech_ids": [w["id"] for w in debatten_prompt],
        "announced": [
            {
                "id": st["id"],
                "date": str(st.get("date") or "")[:10],
                "template_number": st.get("template_number"),
                "title": st.get("title"),
            }
            for st in (akte or {}).get("announced") or []
        ],
        "aktuelle_vorlagen": [v.get("template_number") for v in aktuelle_vorlagen],
        "debatten_vor_alte": debatten_vor_alte,
        "debatten_nach_alte": debatten_nach_alte,
        "alte_grenze": alte_grenze,
        "skip_alte_reden": skip_alte,
        "latest_before_promo": latest_before_promo,
        "latest_actual": latest_actual,
        "latest_actual_outcome": latest_actual_outcome,
        "latest_after_promo": latest_after_promo,
    }


# --------------------------------------------------------------------------- #
# Einzel-Gegenproben (K1, H1–H6, 26/0944) — jeweils Flag AUS vs. Flag AN
# --------------------------------------------------------------------------- #

def _load_dossier_opts(store: CouncilStore, key: str, *, allow_compute: bool) -> Any:
    if "allow_compute" in inspect.signature(themenakten.load_dossier).parameters:
        return themenakten.load_dossier(store, key, allow_compute=allow_compute)
    return themenakten.load_dossier(store, key)


def pruefe_k1(
    store: CouncilStore, *, router_stand: str = "aktuell", router_flag_pfad: bool = False
) -> list[dict[str, Any]]:
    """K1: Themen-Hijacking bei vier Nicht-Stadion-Fragen (FTS-Einstieg)."""
    fragen = [
        ("K1a", "Was wurde beim Bürgerbegehren zur Baumschutzsatzung beschlossen?", [21871, 21118]),
        ("K1b", "Welche Bürgerbegehren gab es in Oldenburg?", None),
        ("K1c", "Was hat der Rat zum EU-Beihilferecht beschlossen?", None),
        ("K1d", "Was wurde zu den Parkplatzeinnahmen der Weser-Ems-Halle beschlossen?", None),
    ]
    out: list[dict[str, Any]] = []
    for pid, frage, kern_zitate in fragen:
        cands = _fts_candidates(store, frage, limit=40)
        einstieg = [c["id"] for c in cands[: akte_suche.EINSTIEG]]
        treffer = themenakten.match_dossier(store, frage, einstieg)
        arme: dict[str, Any] = {}
        for key, flag in (("flag_aus", False), ("flag_an", True)):
            res = baue_finalen_prompt(
                store,
                frage,
                cands,
                use_curated=flag,
                router_stand=router_stand,
                router_flag_pfad=router_flag_pfad,
            )
            p = res["prompt"]
            stadion_im_prompt = sorted(i for i in STADION_KERN_DECS if f"[{i}]" in p)
            stadion_vorlagen = [nr for nr in ("26/0944", "26/0901", "26/0396", "26/0374") if nr in p]
            entry: dict[str, Any] = {
                "curated": res["curated"],
                "sammlungsfrage": res["sammlungsfrage"],
                "stadion_kern_im_prompt": stadion_im_prompt,
                "stadion_vorlagen_im_prompt": stadion_vorlagen,
                "announced_nrs": [a["template_number"] for a in res["announced"]],
                "material_ms": res["material_ms"],
            }
            if kern_zitate:
                k = _kern(store, kern_zitate, frage, use_curated=flag, router_flag_pfad=router_flag_pfad)
                st = akte_suche.letzte_station(k["decisions"], k["press"], k["announced"])
                entry["kern_letzte_station"] = (
                    f"{st['art']}:{str(st['datum'])[:10]}:{(st['c'].get('title') or '')[:55]}"
                    if st else None
                )
            arme[key] = entry
        hijack = bool(arme["flag_an"]["curated"])
        out.append({
            "id": pid,
            "gruppe": "K1",
            "frage": frage,
            "fts_top5": einstieg,
            "match_dossier": treffer[0].dossier.key if treffer else None,
            "status_flag_an": "OFFEN (Hijack)" if hijack else "OK",
            **arme,
        })
    return out


def pruefe_h1(
    store: CouncilStore, *, router_stand: str = "aktuell", router_flag_pfad: bool = False
) -> list[dict[str, Any]]:
    """H1: Vorab geladene Fremd-Presse (Stadionsingen, Marschweg) im finalen Prompt."""
    fragen = [
        ("H1a", "Wie ist der aktuelle Stand beim Stadion?", [20947]),
        ("H1b", "Was kostet das neue Stadion?", [20947]),
    ]
    out: list[dict[str, Any]] = []
    for pid, frage, seeds in fragen:
        cands = store.get_decisions_by_ids(seeds)
        arme: dict[str, Any] = {}
        for key, flag in (("flag_aus", False), ("flag_an", True)):
            res = baue_finalen_prompt(
                store,
                frage,
                cands,
                use_curated=flag,
                router_stand=router_stand,
                router_flag_pfad=router_flag_pfad,
            )
            fremd_vorab = [i for i in res["vorab_presse_ids"] if i in H1_FREMD_PM_IDS]
            fremd_akte = [i for i in res["akte_presse_ids"] if i in H1_FREMD_PM_IDS]
            akt_blk = res["aktuelles_block"]
            stadionsingen_im_prompt = bool(re.search(r"Stadionsingen", res["prompt"], re.I))
            marschweg_pm_im_prompt = bool(re.search(r"DFB-Pokal.*Marschwegstadion", res["prompt"], re.I))
            arme[key] = {
                "curated": res["curated"],
                "fremd_pm_vorab": fremd_vorab,
                "fremd_pm_in_akte": fremd_akte,
                "prompt_presse_ids": res["prompt_presse_ids_gesamt"],
                "stadionsingen_im_prompt": stadionsingen_im_prompt,
                "marschweg_pm_im_prompt": marschweg_pm_im_prompt,
                "in_aktuelles_block": bool(
                    re.search(r"Stadionsingen|Marschwegstadion", akt_blk, re.I)
                ),
            }
        leck = arme["flag_an"]["stadionsingen_im_prompt"] or arme["flag_an"]["marschweg_pm_im_prompt"]
        out.append({
            "id": pid,
            "gruppe": "H1",
            "frage": frage,
            "status_flag_an": "OFFEN (Fremd-PM im Prompt)" if leck else "OK",
            **arme,
        })
    return out


def pruefe_h2(
    store: CouncilStore, *, router_stand: str = "aktuell", router_flag_pfad: bool = False
) -> list[dict[str, Any]]:
    """H2: Kernquelle v:25/0648 (1,9 Mio. € Altlasten-/Klärschlammsanierung, d=20532)."""
    frage = "Wer bezahlt die Altlasten- und Klärschlammsanierung auf dem Stadiongrundstück?"
    cands = store.get_decisions_by_ids([20947])
    scope = _load_dossier_opts(store, "stadion-maastrichter-strasse", allow_compute=not router_flag_pfad)
    in_scope = bool(scope and any(m.get("key") == "v:25/0648" for m in scope.matters.values()))
    p250_in_scope = bool(scope and ("press", 250) in scope.extra_items)
    arme: dict[str, Any] = {}
    for key, flag in (("flag_aus", False), ("flag_an", True)):
        res = baue_finalen_prompt(
            store,
            frage,
            cands,
            use_curated=flag,
            router_stand=router_stand,
            router_flag_pfad=router_flag_pfad,
        )
        p = res["prompt"]
        arme[key] = {
            "curated": res["curated"],
            "d20532_in_ctx": 20532 in res["ctx_ids"],
            "v25_0648_im_prompt": "25/0648" in p or "[20532]" in p,
            "betrag_1_9_im_prompt": bool(re.search(r"1,9\s*Millionen", p, re.I)),
            "pm250_im_prompt": "Klärschlammbecken" in p,
        }
    ok = in_scope and arme["flag_an"]["v25_0648_im_prompt"]
    return [{
        "id": "H2a",
        "gruppe": "H2",
        "frage": frage,
        "v25_0648_in_scope": in_scope,
        "pm250_in_scope": p250_in_scope,
        "status_flag_an": "OK" if ok else "OFFEN (v:25/0648 fehlt)",
        **arme,
    }]


def pruefe_h3(
    store: CouncilStore, *, router_stand: str = "aktuell", router_flag_pfad: bool = False
) -> list[dict[str, Any]]:
    """H3: Alle 7 Einwohnerfragen/Beiträge nach Juni 2026 (inkl. OVG w=130442)."""
    scope = _load_dossier_opts(store, "stadion-maastrichter-strasse", allow_compute=not router_flag_pfad)
    in_scope = [i for i in H3_SPEECH_IDS if scope and ("speech", i) in scope.extra_items]
    fragen = [
        ("H3a", "Welche Einwohnerfragen gab es nach Juni 2026 zum Stadionneubau?", [20947]),
        ("H3b", "Wie ist der aktuelle Stand beim Stadionneubau?", [20947]),
    ]
    out: list[dict[str, Any]] = []
    for pid, frage, seeds in fragen:
        cands = store.get_decisions_by_ids(seeds)
        arme: dict[str, Any] = {}
        for key, flag in (("flag_aus", False), ("flag_an", True)):
            res = baue_finalen_prompt(
                store,
                frage,
                cands,
                use_curated=flag,
                router_stand=router_stand,
                router_flag_pfad=router_flag_pfad,
            )
            in_akte = [i for i in H3_SPEECH_IDS if i in res["akte_speech_ids"]]
            in_prompt = [i for i in H3_SPEECH_IDS if i in res["prompt_speech_ids"]]
            p = res["prompt"]
            arme[key] = {
                "curated": res["curated"],
                "h3_in_akte_speeches": f"{len(in_akte)}/{len(H3_SPEECH_IDS)}",
                "h3_in_prompt_speeches": f"{len(in_prompt)}/{len(H3_SPEECH_IDS)}",
                "h3_ids_im_prompt": in_prompt,
                "normenkontroll_im_prompt": bool(re.search(r"Normenkontroll", p, re.I)),
                "freese_im_prompt": "Freese" in p,
                "bruemann_im_prompt": "Brümann" in p,
            }
        n_aus = len(arme["flag_aus"]["h3_ids_im_prompt"])
        n_an = len(arme["flag_an"]["h3_ids_im_prompt"])
        if n_an == 0:
            status = "OFFEN (0/7 im Prompt)"
        elif n_an < n_aus:
            status = f"REGRESSION ({n_aus} -> {n_an})"
        elif not arme["flag_an"]["curated"]:
            status = f"OFFEN (Fallback, {n_an}/7)"
        else:
            status = "OK"
        out.append({
            "id": pid,
            "gruppe": "H3",
            "frage": frage,
            "h3_in_scope": f"{len(in_scope)}/{len(H3_SPEECH_IDS)}",
            "status_flag_an": status,
            **arme,
        })
    return out


def pruefe_h4(
    store: CouncilStore, *, router_stand: str = "aktuell", router_flag_pfad: bool = False
) -> list[dict[str, Any]]:
    """H4: qa.alte_reden_hinten schneidet gezielte Vorgeschichte-Reden wieder weg."""
    frage = "Was war die Vorgeschichte zum Stadionneubau mit Machbarkeitsstudie?"
    cands = store.get_decisions_by_ids([19127])
    conn = store._conn
    # Direkt geprüfter Router-Vorschritt: qa.seltene_vorlagen_fuer (council.py:6799)
    seltene_vorlagen = [
        {
            "template_number": v.get("template_number"),
            "decision_ids": v.get("decision_ids") or [],
            "title": (v.get("title") or "")[:65],
        }
        for v in qa.seltene_vorlagen_fuer(store, frage)
    ]
    arme: dict[str, Any] = {}
    for key, flag in (("flag_aus", False), ("flag_an", True)):
        res = baue_finalen_prompt(
            store,
            frage,
            cands,
            use_curated=flag,
            typ="history",
            router_stand=router_stand,
            router_flag_pfad=router_flag_pfad,
        )
        sp_ids = res["prompt_speech_ids"]
        vor_2019 = 0
        if sp_ids:
            ph = ",".join("?" * len(sp_ids))
            vor_2019 = int(
                conn.execute(
                    f"SELECT count(*) FROM council_speeches w "
                    f"JOIN council_sessions s ON s.ksinr = w.ksinr "
                    f"WHERE w.id IN ({ph}) AND substr(s.session_date,1,4) <= '2018'",
                    sp_ids,
                ).fetchone()[0]
            )
        arme[key] = {
            "curated": res["curated"],
            "subtopics": res["akte_meta"].get("subtopics"),
            "alte_grenze": res["alte_grenze"],
            "skip_alte_reden": res["skip_alte_reden"],
            "debatten_vor_alte_hinten": res["debatten_vor_alte"],
            "debatten_nach_alte_hinten": res["debatten_nach_alte"],
            "geschnitten": res["debatten_vor_alte"] - res["debatten_nach_alte"],
            "reden_bis_2018_im_prompt": vor_2019,
        }
    abgeschnitten = arme["flag_an"]["geschnitten"] > 0 and arme["flag_an"]["alte_grenze"] is not None
    fallback_leer = not arme["flag_an"]["curated"] and arme["flag_an"]["reden_bis_2018_im_prompt"] == 0
    if abgeschnitten:
        status = f"OFFEN (-{arme['flag_an']['geschnitten']} Reden)"
    elif fallback_leer:
        status = "OFFEN (Fallback, 0 Reden <=2018)"
    else:
        status = "OK"
    return [{
        "id": "H4a",
        "gruppe": "H4",
        "frage": frage,
        "seltene_vorlagen_router_hinweis": seltene_vorlagen,
        "status_flag_an": status,
        **arme,
    }]


def pruefe_h5(
    store: CouncilStore, *, router_stand: str = "aktuell", router_flag_pfad: bool = False
) -> list[dict[str, Any]]:
    """H5: latest_topic_context vor Promotion + CHRONOLOGIE-Widerspruch zu AKTE."""
    frage = "Was hat der Rat zuletzt zum Stadionneubau beschlossen?"
    fts_cands = _fts_candidates(store, frage, limit=40)
    # Szenario H5a: 2026-Beschlüsse hinter Platz QA_ANSWER_N (20), wie wenn
    # ältere Stadion-Treffer im Ranking vorn liegen und die kuratierte Promotion
    # 20947/20987 erst in Schritt 6/7 nachzieht.
    juengste_2026 = [c for c in fts_cands if str(c.get("session_date") or "") >= "2026-06-01"]
    aeltere = [c for c in fts_cands if str(c.get("session_date") or "") < "2026-06-01"]
    if len(aeltere) < QA_ANSWER_N:
        # Mit weiteren realen Stadion-Beschlüssen vor Juni 2026 auffüllen
        mehr = [
            d for d in store.get_decisions_by_ids(
                [19127, 19207, 19120, 17951, 20733, 20885, 20884, 20677, 20676, 20824,
                 19981, 20257, 20256, 16988, 16990, 19309, 19582, 18719, 18793, 19903]
            )
            if d["id"] not in {c["id"] for c in aeltere}
        ]
        aeltere = (aeltere + mehr)[:QA_ANSWER_N]
    spaet_pool = aeltere[:QA_ANSWER_N] + (juengste_2026 or store.get_decisions_by_ids([20947]))
    seed_cands = store.get_decisions_by_ids([20947])
    out: list[dict[str, Any]] = []
    for pid, label, cands in (
        ("H5a", "20947 hinter Rang 20 (Promotion-Reihenfolge)", spaet_pool),
        ("H5b", "Direkt-Seed [20947] (CHRONOLOGIE vs. AKTE)", seed_cands),
    ):
        arme: dict[str, Any] = {}
        for key, flag in (("flag_aus", False), ("flag_an", True)):
            res = baue_finalen_prompt(
                store,
                frage,
                cands,
                use_curated=flag,
                typ="topic",
                router_stand=router_stand,
                router_flag_pfad=router_flag_pfad,
            )
            p = res["prompt"]
            m_chr = re.search(r"Der ERSTE Kontext-Eintrag \[(\d+)\]", p)
            chr_id = int(m_chr.group(1)) if m_chr else None
            # Prüft echte Beschlusszeile `[id] ...` im oberen context-Block
            # (nicht die bloße Erwähnung in der CHRONOLOGIE-Prompt-Regel!).
            pos_akte = res["pos_akte"]
            vor_akte = p[:pos_akte] if pos_akte != -1 else p
            in_context_zeile = (
                bool(re.search(rf"(?m)^\[{chr_id}\]\s", vor_akte)) if chr_id is not None else False
            )
            arme[key] = {
                "curated": res["curated"],
                "latest_vor_promotion": res["latest_before_promo"],
                "latest_effektiv": res["latest_actual"],
                "latest_effektiv_outcome": res["latest_actual_outcome"],
                "latest_nach_promotion": res["latest_after_promo"],
                "d20947_in_ctx": 20947 in res["ctx_ids"],
                "chronologie_anker_id": chr_id,
                "anker_als_zeile_in_context_oben": in_context_zeile,
                "alle_beschluesse_in_akte_hinweis": "(alle passenden Beschlüsse stehen in der AKTE unten)" in p,
            }
        an = arme["flag_an"]
        promo_bug = an["latest_effektiv"] != an["latest_nach_promotion"]
        chr_bug = an["chronologie_anker_id"] is not None and not an["anker_als_zeile_in_context_oben"]
        teile_err = []
        if promo_bug:
            teile_err.append(f"effektiv={an['latest_effektiv']}!=nach_promo={an['latest_nach_promotion']}")
        if chr_bug:
            teile_err.append("CHRONOLOGIE-Widerspruch")
        out.append({
            "id": pid,
            "gruppe": "H5",
            "frage": f"{frage} [{label}]",
            "status_flag_an": f"OFFEN ({', '.join(teile_err)})" if teile_err else "OK",
            **arme,
        })
    return out


def pruefe_h6(
    store: CouncilStore, *, router_stand: str = "aktuell", router_flag_pfad: bool = False
) -> list[dict[str, Any]]:
    """H6: Bidirektionaler Rückfall bei Maastrichter-Straße-Nachbarvorhaben."""
    faelle = [
        ("H6a", "Was hat der Rat zum Neubau der LzO an der Maastrichter Straße beschlossen?", [33552]),
        ("H6b", "Wurde die Maastrichter Straße einmal umbenannt?", [32789]),
        ("H6c", "Was hat der Rat zur Beleuchtung des Sportgeländes an der Maastrichter Straße beschlossen?", [19693]),
    ]
    out: list[dict[str, Any]] = []
    for pid, frage, seeds in faelle:
        cands = store.get_decisions_by_ids(seeds)
        treffer = themenakten.match_dossier(store, frage, seeds)
        arme: dict[str, Any] = {}
        for key, flag in (("flag_aus", False), ("flag_an", True)):
            res = baue_finalen_prompt(
                store,
                frage,
                cands,
                use_curated=flag,
                router_stand=router_stand,
                router_flag_pfad=router_flag_pfad,
            )
            p = res["prompt"]
            kern_leaks = [i for i in STADION_KERN_DECS if f"[{i}]" in p]
            ctx_rows = store.get_decisions_by_ids(res["ctx_ids"])
            stadion_in_ctx = sum(
                1 for d in ctx_rows
                if re.search(r"stadion|bebauungsplan 831|flächennutzungsplan.*82", str(d.get("title") or ""), re.I)
            )
            k = _kern(store, seeds, frage, use_curated=flag, router_flag_pfad=router_flag_pfad)
            st = akte_suche.letzte_station(k["decisions"], k["press"], k["announced"])
            arme[key] = {
                "curated": res["curated"],
                "stadion_kern_im_prompt": kern_leaks,
                "stadion_beschluesse_in_ctx": f"{stadion_in_ctx}/{len(ctx_rows)}",
                "kern_letzte_station": (
                    f"{st['art']}:{str(st['datum'])[:10]}:{(st['c'].get('title') or '')[:55]}"
                    if st else None
                ),
            }
        leck = bool(arme["flag_an"]["stadion_kern_im_prompt"])
        out.append({
            "id": pid,
            "gruppe": "H6",
            "frage": frage,
            "match_dossier": treffer[0].dossier.key if treffer else None,
            "status_flag_an": f"OFFEN ({len(arme['flag_an']['stadion_kern_im_prompt'])} Kern-Leaks)" if leck else "OK",
            **arme,
        })
    return out


def pruefe_26_0944(
    store: CouncilStore, *, router_stand: str = "aktuell", router_flag_pfad: bool = False
) -> list[dict[str, Any]]:
    """26/0944 & M1/M3: Dezember-Bericht im finalen Prompt (Flag AUS vs. Flag AN)."""
    faelle = [
        ("26_0944_a", "Wie hoch sind die Gesamtkosten, die EU-Beihilfe und die Bürgschaft für den Stadionneubau?", [20947]),
        ("26_0944_b", "Gibt es ein Normenkontrollverfahren gegen den Bebauungsplan 831?", [20885]),
        ("26_0944_c", "Wie ist der aktuelle Stand beim Stadionneubau?", [20947]),
    ]
    out: list[dict[str, Any]] = []
    for pid, frage, seeds in faelle:
        cands = store.get_decisions_by_ids(seeds)
        arme: dict[str, Any] = {}
        for key, flag in (("flag_aus", False), ("flag_an", True)):
            res = baue_finalen_prompt(
                store,
                frage,
                cands,
                use_curated=flag,
                router_stand=router_stand,
                router_flag_pfad=router_flag_pfad,
            )
            p = res["prompt"]
            hits = [name for name, pat in P26_0944_SIGNALE if re.search(pat, p, re.I)]
            miss = [name for name, _ in P26_0944_SIGNALE if name not in hits]
            ann_nrs = [a["template_number"] for a in res["announced"]]
            k = _kern(store, seeds, frage, use_curated=flag, router_flag_pfad=router_flag_pfad)
            st = akte_suche.letzte_station(k["decisions"], k["press"], k["announced"])
            arme[key] = {
                "curated": res["curated"],
                "in_announced": "26/0944" in ann_nrs,
                "in_aktuelle_vorlagen": "26/0944" in res["aktuelle_vorlagen"],
                "signale_ok": f"{len(hits)}/{len(P26_0944_SIGNALE)}",
                "signale_fehlt": miss,
                "kern_letzte_station": (
                    f"{st['art']}:{str(st['datum'])[:10]}:{st['c'].get('template_number') or ''}:{(st['c'].get('title') or '')[:42]}"
                    if st else None
                ),
            }
        an = arme["flag_an"]
        ovg_fehlt = pid == "26_0944_b" and "ovg_normenkontroll" in an["signale_fehlt"]
        vorlage_fehlt = not an["in_aktuelle_vorlagen"]
        if ovg_fehlt or vorlage_fehlt:
            status = f"OFFEN (akt_vorl={an['in_aktuelle_vorlagen']}, sig={an['signale_ok']})"
        elif len(an["signale_fehlt"]) > 0:
            status = f"TEILWEISE (Kürzung, sig={an['signale_ok']})"
        else:
            status = "OK"
        out.append({
            "id": pid,
            "gruppe": "26/0944",
            "frage": frage,
            "status_flag_an": status,
            **arme,
        })
    return out


# --------------------------------------------------------------------------- #
# Gesamtlauf & Ausgabe
# --------------------------------------------------------------------------- #

def run_gegenprobe(
    db_path: Path,
    *,
    zeigen: bool = False,
    materialize_ram: bool = False,
    router_stand: str = "aktuell",
    router_flag_pfad: bool = False,
) -> dict[str, Any]:
    store, ram_stats = open_ro_store(db_path, materialize_ram=materialize_ram)
    try:
        meta = db_snapshot_info(store._conn)
        probes: list[dict[str, Any]] = []
        kw = {"router_stand": router_stand, "router_flag_pfad": router_flag_pfad}
        probes.extend(pruefe_k1(store, **kw))
        probes.extend(pruefe_h1(store, **kw))
        probes.extend(pruefe_h2(store, **kw))
        probes.extend(pruefe_h3(store, **kw))
        probes.extend(pruefe_h4(store, **kw))
        probes.extend(pruefe_h5(store, **kw))
        probes.extend(pruefe_h6(store, **kw))
        probes.extend(pruefe_26_0944(store, **kw))

        # Kompakte Gruppen-Zusammenfassung
        gruppen: dict[str, dict[str, int]] = {}
        for p in probes:
            g = p["gruppe"]
            gruppen.setdefault(g, {"gesamt": 0, "ok": 0, "offen": 0})
            gruppen[g]["gesamt"] += 1
            if str(p["status_flag_an"]).startswith("OK"):
                gruppen[g]["ok"] += 1
            else:
                gruppen[g]["offen"] += 1

        bericht = {
            "zeitpunkt_utc": datetime.now(UTC).isoformat(timespec="seconds"),
            "db": str(db_path),
            "router_stand": router_stand,
            "router_flag_pfad": router_flag_pfad,
            "ram_materialisiert": ram_stats,
            "use_curated_verfuegbar": _hat_use_curated(),
            "snapshot": meta,
            "direkt_gepruefte_schritte": [
                "council.themenakten: match_dossier, load_dossier, filter_foreign_context"
                + (", build (RAM-only TEMP TABLE)" if materialize_ram else ""),
                "council.akte_suche: sammlungsfrage, material, kern, letzte_station",
                "council.qa: press_title_ids, seltene_vorlagen_fuer (Hinweis in H4a), alte_reden_grenze, alte_reden_hinten, latest_intent, latest_topic_context, finde_aktuelle_vorlagen, aktuelle_vorlagen_block, debatten_diaet, _answer_messages",
                "council.store / vorlagen: search_decisions_fts, subvotes_of, vorlage_texts_for, vorlagen.excerpt",
            ],
            "nachgebildete_oder_simulierte_schritte": [
                "Aufrufreihenfolge & Klebecode aus web/backend/app/routers/council.py (Schichtengrenze eval !-> app in tests/test_schichten.py).",
                "Einstiegskandidaten über FTS bzw. feste Seeds statt _qa_retrieve + LLM-Query-Analyse (qa.analyse_query).",
                "Vorab-Presse über realen Titelkanal qa.press_title_ids statt Vektor-Suche (alle 5 Embedding-Tabellen lokal 0 Zeilen).",
                "Kein Live-LLM, kein SSE-End-to-End-Streaming, keine Nachrecherche, keine Antwortbewertung.",
            ],
            "simulationsgrenzen": [
                "Kein Live-LLM: keine qa.analyse_query-Expansion, kein LLM-Reranking, keine nachrecherche_anfragen, keine Antwortbewertung.",
                "Alle 5 Embedding-Tabellen in data/council.sqlite sind lokal leer (0 Zeilen): lokaler FTS-Einstieg bzw. feste Seeds; Reden-Ranking im Ohne-Vektor-Fallback; Vorab-Presse über qa.press_title_ids.",
                "Router-Klebecode aus web/backend/app/routers/council.py wird wegen Schichtengrenze (eval !-> app) nachvollzogen; Router-Nebeneffekte (z. B. seltene_vorlagen_fuer, sort_verlauf, SSE **Zuletzt:**) zusätzlich direkt gegen app.routers.council.ask prüfen (Repro in docs/stadion-audit.md).",
                "Auf unmaterialisierten DB-Snapshots (council_curated_dossier_* fehlen) fällt use_curated=None (echter Router, --router-flag-pfad) wegen allow_compute=False auf die Standard-Akte zurück; --materialisiert prüft den materialisierten Betriebsfall rein im RAM.",
            ],
            "gruppen": gruppen,
            "proben": probes,
        }
        _print_report(bericht, zeigen=zeigen)
        return bericht
    finally:
        store._conn.close()


def _print_report(bericht: dict[str, Any], *, zeigen: bool) -> None:
    snap = bericht["snapshot"]
    emb_sum = sum(snap["embeddings"].values())
    print("=== STADIONAKTE — GEGENPROBE FINALER PROMPT & FEHLAKTIVIERUNGEN (READ-ONLY) ===")
    print(
        f"Zeit: {bericht['zeitpunkt_utc']} | DB-Stand matters: {snap['matters_built_at']} | "
        f"Embeddings lokal: {emb_sum} | Materialisiert in DB: {snap['curated_tables_in_db']}"
    )
    print(
        f"Modus: router_stand={bericht['router_stand']} | "
        f"router_flag_pfad={bericht['router_flag_pfad']} | "
        f"ram_materialisiert={bool(bericht['ram_materialisiert'])}"
    )
    print("\n--- Zusammenfassung nach Befund-Gruppe (Flag AN = themenakten=True) ---")
    for g, c in bericht["gruppen"].items():
        print(f"  {g:8} | OK: {c['ok']}/{c['gesamt']} | Offen/Teilweise: {c['offen']}/{c['gesamt']}")

    print("\n--- Einzelnachweise (Flag AUS vs. Flag AN über reales qa._answer_messages) ---")
    for p in bericht["proben"]:
        print(f"  [{p['id']:9}] {p['status_flag_an']:38} | {p['frage']}")
        if zeigen:
            if p.get("seltene_vorlagen_router_hinweis"):
                print(
                    f"      ROUTER-HINWEIS (seltene_vorlagen_fuer): "
                    f"{json.dumps(p['seltene_vorlagen_router_hinweis'], ensure_ascii=False)}"
                )
            print(f"      FLAG AUS: {json.dumps(p['flag_aus'], ensure_ascii=False)}")
            print(f"      FLAG AN : {json.dumps(p['flag_an'], ensure_ascii=False)}")

    print("\n--- Direkt geprüft vs. nachgebildet/simuliert ---")
    for item in bericht["direkt_gepruefte_schritte"]:
        print(f"  [DIREKT]     {item}")
    for item in bericht["nachgebildete_oder_simulierte_schritte"]:
        print(f"  [SIMULIERT]  {item}")

    print("\n--- Simulationsgrenzen ---")
    for g in bericht["simulationsgrenzen"]:
        print(f"  - {g}")


def main() -> int:
    ap = argparse.ArgumentParser(
        description="Reproduzierbare lokale Gegenprobe für finalen Prompt & Fehlaktivierungen (K1, H1–H6, 26/0944)."
    )
    ap.add_argument("--db", type=Path, default=DEFAULT_DB, help="SQLite-Pfad (wird read-only geöffnet)")
    ap.add_argument("--zeigen", action="store_true", help="Flag-AUS- und Flag-AN-Details je Probe drucken")
    ap.add_argument(
        "--materialisiert",
        action="store_true",
        help="council_curated_dossier_* ausschließlich in RAM-TEMP-Tabellen materialisieren (DB bleibt mode=ro)",
    )
    ap.add_argument(
        "--router-flag-pfad",
        action="store_true",
        help="Wie im echten Router use_curated=None über FEATURE_FLAGS aufrufen (testet allow_compute=False)",
    )
    ap.add_argument(
        "--router-stand",
        choices=("aktuell", "vor-fix"),
        default="aktuell",
        help="Nachgebildete Router-Reihenfolge: aktueller Stand (Standard) oder Stand vor den Router-Fixes",
    )
    ap.add_argument("--json", type=Path, metavar="PFAD", help="Optionaler JSON-Export außerhalb eval/results/")
    args = ap.parse_args()
    bericht = run_gegenprobe(
        args.db,
        zeigen=args.zeigen,
        materialize_ram=args.materialisiert,
        router_stand=args.router_stand,
        router_flag_pfad=args.router_flag_pfad,
    )
    if args.json:
        args.json.parent.mkdir(parents=True, exist_ok=True)
        args.json.write_text(json.dumps(bericht, ensure_ascii=False, indent=2), encoding="utf-8")
        print(f"\n→ JSON geschrieben: {args.json}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
