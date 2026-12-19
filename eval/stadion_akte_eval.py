#!/usr/bin/env python3
"""Reproduzierbare lokale Evaluation der Stadionakte Maastrichter Straße.

Misst deterministisch, streng read-only (``mode=ro`` + ``PRAGMA query_only=ON``)
und ohne kostenpflichtige API-Läufe:

1. **Referenz-Seeds** (``19127``, ``20885``, ``20947``): Grundakten, vererbte
   Entitäten, Verweiskanten (``council_matter_edges``) und Kontamination.
2. **Verlustkette bis Lottis Kontext** über die 20 realistischen Fälle aus
   ``eval/cases_stadion_akte.json`` (Positivfälle, Grenzfall Altlasten,
   Negativfälle LzO / Straßenumbenennung / Marschwegstadion / Sportgelände /
   Sporthalle):
   - ``grundakte`` (Phase 1, ``council_matter_items``)
   - ``akte_ist`` (Phase 2, ``council.matters.akte_von``)
   - ``auswahl_ist`` (Phase 3, ``council.akte_suche.material``)
   - ``kontext_ist`` (Phase 4, lokaler Nachbau von Lottis Prompt-Kontext inkl.
     Textkürzungen: 400 Z. Presse in Zeitleiste, 2.200 Z. aktuelle Vorlagen,
     350 Z. Vorlagenauszug, 1-Zeilen-``ANGEKÜNDIGT``)
   - ``kern_ist`` (Nach-Antwort-Schicht ``akte_suche.kern`` / ``letzte_station``)
   - ``fts_einstieg`` (Diagnose: lokaler FTS-Einstieg ohne Embeddings/Reranker)
3. **Lokale Ablationen & In-Memory-Prototyp** (ohne Code- oder DB-Änderung):
   - ``ablation_ohne_strasse`` (Verlust ohne ``maastrichter-strasse``-Brücke)
   - ``ablation_ohne_stadion_1wort`` (Effekt ohne ``stadion``-1-Wort-Streuung)
   - ``prototyp_akte`` / ``prototyp_auswahl`` / ``prototyp_kontext`` (vereinter
     Stadion-Maastrichter-Themenverbund + 1-Hop-Kanten + saubere Presse +
     Routine-Depriorisierung + ``qa.fundstelle`` auf aktuelle Vorlagen).

Methodengrenze: In ``data/council.sqlite`` sind alle Embedding-Tabellen leer
(0 Zeilen), und es laufen keine LLM-Aufrufe. Vektor-/Cross-Encoder-Ranking,
LLM-Query-Expansion und generative Antwortqualität sind lokal nicht belegbar.

    .venv/bin/python eval/stadion_akte_eval.py
    .venv/bin/python eval/stadion_akte_eval.py --zeigen
    .venv/bin/python eval/stadion_akte_eval.py --mit-kuratiert --zeigen
    .venv/bin/python eval/stadion_akte_eval.py --json /tmp/stadion_eval.json
"""
from __future__ import annotations

import argparse
import inspect
import json
import re
import sqlite3
import sys
from pathlib import Path
from typing import Any

WURZEL = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(WURZEL))

from council import akte_suche, matters, qa, vorlagen as vorlagen_mod  # noqa: E402
from council.store import CouncilStore  # noqa: E402

DEFAULT_DB = WURZEL / "data" / "council.sqlite"
DEFAULT_CASES = WURZEL / "eval" / "cases_stadion_akte.json"
KERN_SEEDS = (19127, 20885, 20947)

#: Fragmentierte Entitäten des Vorgangs „Stadionneubau Maastrichter Straße“.
STADION_VERBUND_SLUGS = frozenset({
    "stadion",
    "stadionneubau",
    "stadionneubau-maastrichter-strasse",
    "stadion-maastrichter-strasse",
    "stadionplanungsgesellschaft",
    "stadionplanung",
    "fussballstadion",
    "bebauungsplan-831",
})

#: Straßen-Entitäten, die als Ort nicht mehrere unabhängige Vorgänge verkleben sollten.
STRASSEN_KLEBER_SLUGS = frozenset({"maastrichter-strasse"})

#: Muster für reine Fremd-Erwähnungen auf der 1-Wort-Variante „Stadion“.
_STADIONSINGEN_RE = re.compile(r"stadionsingen|weihnachtsgefühle|advent.*stadion|advent denken", re.I)
_MARSCHWEG_RE = re.compile(r"marschweg", re.I)
_NEUBAU_BEZUG_RE = re.compile(
    r"maastrichter|stadionneubau|stadion-neubau|stadion oldenburg|hellmich|"
    r"bebauungsplan\s*831|b-plan\s*831|neues?\s+(?:fußball)?stadion|neue\s+arena",
    re.I,
)
_ROUTINE_RE = re.compile(r"(?:jahresabschluss|wirtschaftsplan|entlastung)", re.I)


# --------------------------------------------------------------------------- #
# Read-only Store
# --------------------------------------------------------------------------- #

def open_ro_store(db_path: Path) -> CouncilStore:
    """Öffnet ``CouncilStore`` garantiert read-only (URI ``mode=ro`` + ``query_only``)."""
    resolved = db_path.resolve()
    if not resolved.is_file():
        raise FileNotFoundError(f"Datenbank nicht gefunden: {resolved}")
    store = CouncilStore.__new__(CouncilStore)
    store._path = resolved
    store._ratslotse_db_path = None
    conn = sqlite3.connect(f"file:{resolved}?mode=ro", uri=True, check_same_thread=False)
    conn.row_factory = sqlite3.Row
    conn.execute("PRAGMA query_only = ON")
    store._conn = conn
    store._sammelt = False
    store._kanon = None
    store._varianten_cache = None
    store._runtime_places_cache = None
    store._place_aliases_cache = None
    return store


def embedding_status(conn: sqlite3.Connection) -> dict[str, int]:
    """Prüft lokal vorhandene Embedding-Zeilen (Transparenz über Messgrenze)."""
    tabellen = (
        "council_embeddings",
        "council_speeches_embeddings",
        "council_press_embeddings",
        "council_template_embeddings",
        "council_anlage_embeddings",
    )
    out: dict[str, int] = {}
    for tbl in tabellen:
        row = conn.execute(f"SELECT count(*) FROM {tbl}").fetchone()
        out[tbl] = int(row[0]) if row else 0
    return out


# --------------------------------------------------------------------------- #
# Referenz-Prüfung (keine Geister-IDs)
# --------------------------------------------------------------------------- #

_REF_SQL: dict[str, str] = {
    "beschluss": "SELECT id FROM council_decisions WHERE id = ?",
    "presse": "SELECT id FROM council_press WHERE id = ?",
    "debatte": "SELECT id FROM council_speeches WHERE id = ?",
    "vorlage": "SELECT kvonr FROM council_templates WHERE kvonr = ?",
    "station": "SELECT id FROM council_deliberations WHERE id = ?",
    "beratung": "SELECT id FROM council_agenda_items WHERE id = ?",
}


def validate_cases(conn: sqlite3.Connection, cases: list[dict[str, Any]]) -> list[str]:
    """Prüft, ob jede genannte ID tatsächlich in der DB existiert."""
    fehler: list[str] = []
    for case in cases:
        cid = case["id"]
        for did in case.get("einstieg", []):
            if not conn.execute(_REF_SQL["beschluss"], (did,)).fetchone():
                fehler.append(f"{cid}: Einstieg beschluss={did} fehlt in DB")
        for b in case.get("belege", []):
            sql = _REF_SQL.get(b["art"])
            if not sql:
                fehler.append(f"{cid}/{b['id']}: unbekannte Art {b['art']!r}")
            elif not conn.execute(sql, (b["item_id"],)).fetchone():
                fehler.append(f"{cid}/{b['id']}: {b['art']}={b['item_id']} fehlt in DB")
        for v in case.get("verbotene_quellen", []):
            sql = _REF_SQL.get(v["art"])
            if not sql:
                fehler.append(f"{cid}: verbotene Art {v['art']!r} unbekannt")
            elif not conn.execute(sql, (v["item_id"],)).fetchone():
                fehler.append(f"{cid}: verbotene Quelle {v['art']}={v['item_id']} fehlt in DB")
    return fehler


# --------------------------------------------------------------------------- #
# Akten-Strategien (IST + lokale Ablationen + In-Memory-Prototyp)
# --------------------------------------------------------------------------- #

def _grundakte_items(store: CouncilStore, seeds: list[int]) -> set[tuple[str, int]]:
    mids = store.matters_of_decisions(seeds)
    if not mids:
        return set()
    return {(matters.ART[t], i) for t, i in store.items_of_matters(sorted(mids)) if t in matters.ART}


def _edges_1hop(conn: sqlite3.Connection, matter_ids: set[int]) -> set[int]:
    if not matter_ids:
        return set()
    ph = ",".join("?" * len(matter_ids))
    ids = sorted(matter_ids)
    out = set(matter_ids)
    for r in conn.execute(
        f"SELECT matter_a, matter_b FROM council_matter_edges "
        f"WHERE matter_a IN ({ph}) OR matter_b IN ({ph})",
        ids + ids,
    ):
        out.add(int(r[0]))
        out.add(int(r[1]))
    return out


def _ist_saubere_stadion_pm(row: sqlite3.Row) -> bool:
    """Filtert offensichtliche Fremd-PMs (Stadionsingen, reines Marschwegstadion)."""
    titel = str(row["title"] or "")
    anfang = str(row["lead"] or "")
    text = f"{titel} {anfang}"
    if _STADIONSINGEN_RE.search(text):
        return False
    if _MARSCHWEG_RE.search(text) and not _NEUBAU_BEZUG_RE.search(text):
        return False
    return True


def _ist_sauberer_stadion_beitrag(text: str) -> bool:
    if _STADIONSINGEN_RE.search(text):
        return False
    if _MARSCHWEG_RE.search(text) and not _NEUBAU_BEZUG_RE.search(text):
        return False
    return True


def _custom_akte(
    store: CouncilStore,
    seeds: list[int],
    *,
    drop_strassen: bool = False,
    filter_stadion_1wort: bool = False,
    merge_stadion_verbund: bool = False,
    follow_edges: bool = False,
) -> dict[str, Any]:
    """Rein lesender In-Memory-Nachbau von ``matters.akte_von`` für Ablationen & Prototyp."""
    conn = store._conn
    start_matters = store.matters_of_decisions(seeds)
    viertel = matters._stadtteile()
    raw_entities = [
        e for e in store.entities_of_matters(sorted(start_matters))
        if not (
            e["kind"] == "place"
            and ((e["n"] or 0) > matters.ORT_KLEBT_BIS or str(e.get("name") or "").lower() in viertel)
        )
    ]
    if drop_strassen:
        raw_entities = [e for e in raw_entities if e["slug"] not in STRASSEN_KLEBER_SLUGS]
    slugs = {e["slug"] for e in raw_entities}
    if merge_stadion_verbund and (slugs & STADION_VERBUND_SLUGS):
        slugs |= set(STADION_VERBUND_SLUGS)
    slug_list = sorted(slugs)
    all_matters = set(start_matters) | store.matters_of_entities(slug_list)
    if follow_edges:
        all_matters = _edges_1hop(conn, all_matters)
    items: set[tuple[str, int]] = {
        (matters.ART[t], i) for t, i in store.items_of_matters(sorted(all_matters)) if t in matters.ART
    }
    mentions = store.mentions_of_entities(slug_list)
    if not filter_stadion_1wort:
        items |= {(matters.ART[t], i) for t, i in mentions if t in matters.ART}
    else:
        press_ids = sorted({i for t, i in mentions if t == "press"})
        speech_ids = sorted({i for t, i in mentions if t == "speech"})
        if press_ids:
            ph = ",".join("?" * len(press_ids))
            for r in conn.execute(
                f"SELECT id, title, substr(coalesce(text,''), 1, 600) AS lead "
                f"FROM council_press WHERE id IN ({ph})",
                press_ids,
            ):
                if _ist_saubere_stadion_pm(r):
                    items.add(("presse", int(r["id"])))
        if speech_ids:
            # Batchweise lesen für saubere SQLite-Parameterzahl
            for k in range(0, len(speech_ids), 500):
                chunk = speech_ids[k : k + 500]
                ph = ",".join("?" * len(chunk))
                for r in conn.execute(
                    f"SELECT id, coalesce(text,'') || ' ' || coalesce(answer,'') AS txt "
                    f"FROM council_speeches WHERE id IN ({ph})",
                    chunk,
                ):
                    if _ist_sauberer_stadion_beitrag(str(r["txt"] or "")):
                        items.add(("debatte", int(r["id"])))
        for t, i in mentions:
            if t not in ("press", "speech") and t in matters.ART:
                items.add((matters.ART[t], i))
    return {"matters": all_matters, "slugs": slug_list, "items": items}


def _auswahl_aus_akte(
    store: CouncilStore,
    frage: str,
    seeds: list[int],
    akte_items: set[tuple[str, int]],
    *,
    dedup_je_akte: bool = False,
    routine_hinten: bool = False,
    filter_presse_titel: bool = False,
) -> dict[str, Any]:
    """Bildet ``akte_suche.material`` nach — optional mit Prototyp-Verbesserungen."""
    conn = store._conn
    ids: dict[str, list[int]] = {}
    for art, iid in akte_items:
        ids.setdefault(art, []).append(iid)

    haupt_ids = sorted(store.hauptbeschluesse(sorted(ids.get("beschluss", []))))
    decisions = store.get_decisions_by_ids(haupt_ids)
    decisions.sort(key=lambda d: (str(d.get("session_date") or ""), d["id"]), reverse=True)

    if dedup_je_akte and decisions:
        # Pro Grundakte den maßgeblichen Beschluss zuerst (Rat vor Vorberatung, neuestes Datum)
        ph = ",".join("?" * len(decisions))
        d_to_m = {
            int(r[0]): int(r[1])
            for r in conn.execute(
                f"SELECT item_id, matter_id FROM council_matter_items "
                f"WHERE item_type = 'decision' AND item_id IN ({ph})",
                [d["id"] for d in decisions],
            )
        }
        primary: list[dict[str, Any]] = []
        secondary: list[dict[str, Any]] = []
        gesehen: set[int] = set()
        # Sortierung: Rat vor Ausschuss innerhalb derselben Grundakte
        ranked = sorted(
            decisions,
            key=lambda d: (
                str(d.get("session_date") or ""),
                1 if (d.get("committee") or "").strip().lower() == "rat" else 0,
                d["id"],
            ),
            reverse=True,
        )
        for d in ranked:
            mid = d_to_m.get(d["id"])
            if mid is not None and mid not in gesehen:
                gesehen.add(mid)
                primary.append(d)
            else:
                secondary.append(d)
        decisions = primary + secondary

    if routine_hinten and not _ROUTINE_RE.search(frage):
        decisions = sorted(
            decisions,
            key=lambda d: (1 if _ROUTINE_RE.search(str(d.get("title") or "")) else 0),
        )

    # Seed-Beschlüsse stehen im Kontext (wie candidates[:QA_ANSWER_N] + akte[:BESCHLUESSE])
    seed_set = set(seeds)
    extra_decs = [d for d in decisions if d["id"] not in seed_set][: akte_suche.BESCHLUESSE]
    seed_decs = store.get_decisions_by_ids(sorted(seed_set))
    sel_decisions = seed_decs + extra_decs

    beitraege = store.wortbeitraege_by_ids(sorted(ids.get("debatte", [])))
    beitraege.sort(key=lambda w: (str(w.get("session_date") or ""), w["id"]), reverse=True)
    gewaehlt = akte_suche._naechste(store, frage, beitraege)
    juengste = sorted(
        {str(w.get("session_date") or "") for w in beitraege if akte_suche._ist_verwaltung(w)},
        reverse=True,
    )[:2]
    verwaltung = [
        w for w in beitraege
        if akte_suche._ist_verwaltung(w) and str(w.get("session_date") or "") in juengste
    ][: akte_suche.VERWALTUNG]
    schon_w = {w["id"] for w in gewaehlt}
    sel_speeches = gewaehlt + [w for w in verwaltung if w["id"] not in schon_w]

    presse = store.presse_by_ids(sorted(ids.get("presse", [])))
    presse.sort(key=lambda p: str(p.get("date") or ""), reverse=True)
    titel_ids = qa.press_title_ids(store, frage)
    titel_p = store.presse_by_ids(titel_ids)
    if filter_presse_titel:
        # Verhindert, dass press_title_ids bei „Stadion“ Stadionsingen/Marschweg einschleppt
        ph_t = ",".join("?" * len(titel_p))
        ok_ids: set[int] = set()
        if titel_p:
            for r in conn.execute(
                f"SELECT id, title, substr(coalesce(text,''), 1, 600) AS lead "
                f"FROM council_press WHERE id IN ({ph_t})",
                [p["id"] for p in titel_p],
            ):
                if _ist_saubere_stadion_pm(r):
                    ok_ids.add(int(r["id"]))
        titel_p = [p for p in titel_p if p["id"] in ok_ids]
    titel_p.sort(key=lambda p: str(p.get("date") or ""), reverse=True)
    schon_p = {p["id"] for p in presse[: akte_suche.PRESSE]}
    sel_press = (
        presse[: akte_suche.PRESSE]
        + [p for p in titel_p if p["id"] not in schon_p][: akte_suche.PRESSE_TITEL]
    )[: akte_suche.PRESSE + akte_suche.PRESSE_TITEL]

    neuester = max((str(d.get("session_date") or "")[:10] for d in decisions), default="")
    stationen = [
        st for st in store.deliberations_by_ids(sorted(ids.get("station", [])))
        if str(st.get("date") or "")[:10] > neuester
    ]
    stationen.sort(key=lambda st: str(st.get("date") or ""))
    sel_announced = stationen[: akte_suche.ANGEKUENDIGT]

    return {
        "decisions": sel_decisions,
        "speeches": sel_speeches,
        "press": sel_press,
        "announced": sel_announced,
        "items": (
            {("beschluss", d["id"]) for d in sel_decisions}
            | {("debatte", w["id"]) for w in sel_speeches}
            | {("presse", p["id"]) for p in sel_press}
            | {("station", st["id"]) for st in sel_announced}
        ),
    }


def _baue_lotti_kontext(
    store: CouncilStore,
    frage: str,
    auswahl: dict[str, Any],
    *,
    presse_zeichen: int = 400,
    aktuelle_fundstelle: bool = False,
    offene_vorlagen_aus_akte: bool = False,
    akte_items: set[tuple[str, int]] | None = None,
) -> dict[str, Any]:
    """Baut den deterministischen Prompt-Kontext für Lotti (Frag den Rat) nach.

    Enthält exakt die Kürzungen aus ``web/backend/app/routers/council.py`` und
    ``council/akte_suche.py``:
    - Beschlüsse mit ``subvotes_of`` + 350 Zeichen ``vorlage_excerpt``
    - Wortbeiträge 600 + 400 Zeichen
    - Presse ``presse_zeichen`` (IST: 400 Zeichen in ``akte_suche.zeitleiste``)
    - Angekündigte Stationen als 1-Zeilen-Titel
    - ``qa.finde_aktuelle_vorlagen`` (IST: 2.200 Zeichen vom Anfang)
    """
    conn = store._conn
    decs = [dict(d) for d in auswahl["decisions"]]
    teile = store.subvotes_of(decs)
    for d in decs:
        if teile.get(d["id"]):
            d["subvotes"] = teile[d["id"]]
    texts = store.vorlage_texts_for([d.get("template_number") or "" for d in decs])
    for d in decs:
        nr = (d.get("template_number") or "").strip()
        if nr and texts.get(nr):
            d["vorlage_excerpt"] = vorlagen_mod.excerpt(texts[nr], 350)

    if presse_zeichen == 400:
        zl = akte_suche.zeitleiste(decs, auswahl["speeches"], auswahl["press"], auswahl["announced"])
    else:
        # Prototyp: 600 Zeichen PM-Auszug statt 400 in der Zeitleiste
        zl = akte_suche.zeitleiste(decs, auswahl["speeches"], [], auswahl["announced"])
        pm_lines = [
            f"- {akte_suche._datum(pm.get('date'))} · Pressemitteilung der Stadt: "
            f"{pm.get('title') or ''} — {(pm.get('auszug') or '').strip()[:presse_zeichen]}"
            for pm in sorted(auswahl["press"], key=lambda p: str(p.get("date") or ""))
        ]
        if pm_lines:
            zl = zl + "\n" + "\n".join(pm_lines) + "\n"

    # Aktuelle Vorlagen (Zwischenzone ohne Protokoll)
    aktuelle = qa.finde_aktuelle_vorlagen(store, frage, frage)
    extra_vorlagen_kvonrs: set[int] = set()
    extra_station_ids: set[int] = set()
    aktuelle_nrs = {str(v.get("template_number") or "") for v in aktuelle if v.get("template_number")}

    if offene_vorlagen_aus_akte and akte_items:
        # Auch unprotokollierte Vorlagen aus der Akte (z.B. 26/0944, 26/0360) als Auszug
        offene_kv = sorted({i for a, i in akte_items if a == "vorlage"})
        if offene_kv:
            ph = ",".join("?" * len(offene_kv))
            for r in conn.execute(
                f"SELECT kvonr, template_number, title, raw_text FROM council_templates "
                f"WHERE kvonr IN ({ph}) AND NOT EXISTS ("
                f"  SELECT 1 FROM council_decisions d WHERE d.template_number = council_templates.template_number"
                f")",
                offene_kv,
            ):
                nr = str(r["template_number"] or "")
                if nr and nr not in aktuelle_nrs:
                    aktuelle.append({
                        "kvonr": int(r["kvonr"]),
                        "template_number": nr,
                        "title": r["title"],
                        "session_date": "",
                        "committee": "",
                        "excerpt": vorlagen_mod.excerpt(r["raw_text"] or "", 2200),
                        "_raw_text": r["raw_text"] or "",
                    })
                    aktuelle_nrs.add(nr)

    if aktuelle_fundstelle and aktuelle:
        # Prototyp: neben dem Anfang auch die fragerelevanten Sätze (qa.fundstelle)
        for v in aktuelle:
            nr = str(v.get("template_number") or "")
            raw = v.get("_raw_text")
            if not raw and nr:
                row = conn.execute(
                    "SELECT raw_text FROM council_templates WHERE template_number = ? LIMIT 1",
                    (nr,),
                ).fetchone()
                raw = str(row["raw_text"] or "") if row else ""
            if raw:
                sauber = vorlagen_mod.excerpt(raw, None)
                stelle = qa.fundstelle(sauber, frage, frage, breite=1400, saetze=6)
                if stelle and stelle not in (v.get("excerpt") or ""):
                    v["excerpt"] = (v.get("excerpt") or "") + "\n[Fundstelle] " + stelle

    for v in aktuelle:
        if v.get("kvonr"):
            extra_vorlagen_kvonrs.add(int(v["kvonr"]))
        elif v.get("template_number"):
            row = conn.execute(
                "SELECT kvonr FROM council_templates WHERE template_number = ? LIMIT 1",
                (v["template_number"],),
            ).fetchone()
            if row:
                extra_vorlagen_kvonrs.add(int(row[0]))

    # Vorlagen, die über Beschlüsse (vorlage_excerpt) oder aktuelle_vorlagen im Prompt landen
    for d in decs:
        if d.get("kvonr") and d.get("vorlage_excerpt"):
            extra_vorlagen_kvonrs.add(int(d["kvonr"]))

    if extra_vorlagen_kvonrs:
        ph = ",".join("?" * len(extra_vorlagen_kvonrs))
        for r in conn.execute(
            f"SELECT id FROM council_deliberations WHERE kvonr IN ({ph})",
            sorted(extra_vorlagen_kvonrs),
        ):
            extra_station_ids.add(int(r[0]))

    akt_block = qa.aktuelle_vorlagen_block(aktuelle) if aktuelle else ""
    prompt_text = zl + "\n" + akt_block
    items = (
        set(auswahl["items"])
        | {("vorlage", kv) for kv in extra_vorlagen_kvonrs}
        | {("station", sid) for sid in extra_station_ids}
    )
    return {
        "prompt_text": prompt_text,
        "chars": len(prompt_text),
        "items": items,
        "aktuelle_vorlagen": [v.get("template_number") for v in aktuelle],
    }


# --------------------------------------------------------------------------- #
# Bewertung je Fall
# --------------------------------------------------------------------------- #

def _score_items(case: dict[str, Any], items: set[tuple[str, int]]) -> dict[str, Any]:
    belege = case.get("belege", [])
    pflicht = [b for b in belege if b.get("pflicht", True)]
    hit_all = [b["id"] for b in belege if (b["art"], b["item_id"]) in items]
    miss_all = [b["id"] for b in belege if (b["art"], b["item_id"]) not in items]
    hit_p = [b["id"] for b in pflicht if (b["art"], b["item_id"]) in items]
    leaks = [
        f"{v['art']}:{v['item_id']}"
        for v in case.get("verbotene_quellen", [])
        if (v["art"], v["item_id"]) in items
    ]
    return {
        "belege_ok": len(hit_all),
        "belege_n": len(belege),
        "pflicht_ok": len(hit_p),
        "pflicht_n": len(pflicht),
        "fehlt": miss_all,
        "leaks": leaks,
        "leak_n": len(leaks),
    }


def _score_signals(case: dict[str, Any], prompt_text: str) -> dict[str, Any]:
    sigs = case.get("kontext_signale", [])
    ok = [s["id"] for s in sigs if re.search(s["muster"], prompt_text, re.I)]
    miss = [s["id"] for s in sigs if s["id"] not in ok]
    return {"signale_ok": len(ok), "signale_n": len(sigs), "signale_fehlt": miss}


# --------------------------------------------------------------------------- #
# Kern-Audit für die drei Referenz-Seeds (19127, 20885, 20947)
# --------------------------------------------------------------------------- #

def audit_kern_seeds(store: CouncilStore) -> dict[str, Any]:
    """Empirischer Steckbrief der Grundakten und Themenakten zu 19127, 20885, 20947."""
    conn = store._conn
    out: dict[str, Any] = {"seeds": {}, "union": {}}
    seed_sets = [(str(s), [s]) for s in KERN_SEEDS] + [("union", list(KERN_SEEDS))]
    for label, sids in seed_sets:
        a = matters.akte_von(store, sids)
        decs = sorted(store.hauptbeschluesse([i for art, i in a["items"] if art == "beschluss"]))
        pr_ids = sorted(i for art, i in a["items"] if art == "presse")
        sp_ids = sorted(i for art, i in a["items"] if art == "debatte")
        st_ids = sorted(i for art, i in a["items"] if art == "station")
        m_ids = sorted(a["matters"])

        # Verbotene Schlüssel-Fremdquellen in dieser Akte zählen
        probe_leaks = {
            "lzo_07_0095": ("beschluss", 33552) in a["items"],
            "strassenumbenennung_08_0223": ("beschluss", 32789) in a["items"],
            "sportgelaende_2025": ("beschluss", 19693) in a["items"],
            "dreifeldhalle_2022": ("beschluss", 17328) in a["items"],
            "bbs3_m736a": ("beschluss", 27140) in a["items"],
            "stadionsingen_2026_11_30": ("presse", 3638) in a["items"],
            "marschweg_dfb_pokal": ("presse", 3453) in a["items"],
            "strassensperrung_maastrichter": ("presse", 154) in a["items"],
        }
        probe_hits = {
            "grundsatz_24_0158": ("beschluss", 19127) in a["items"],
            "eu_gutachten_24_0511": ("beschluss", 19207) in a["items"],
            "prae_notifizierung_25_0625": ("beschluss", 19903) in a["items"],
            "bplan_831_26_0172": ("beschluss", 20885) in a["items"],
            "vergabe_26_0396": ("beschluss", 20947) in a["items"],
            "buergschaft_26_0374": ("beschluss", 20949) in a["items"],
            "grundstuecke_26_0398": ("beschluss", 20950) in a["items"],
            "vfb_mietgarantie_26_0360": ("vorlage", 29811) in a["items"],
            "eu_pm_2026_08_12": ("presse", 3112) in a["items"],
            "spatenstich_pm_2026_10_02": ("presse", 3358) in a["items"],
            "bericht_26_0944_dez": ("station", 40263) in a["items"],
            "wirtschaftsplan_26_0901_dez": ("station", 40233) in a["items"],
        }
        entry: dict[str, Any] = {
            "entities": [e["slug"] for e in a["entities"]],
            "matters": len(m_ids),
            "hauptbeschluesse": len(decs),
            "presse": len(pr_ids),
            "debatten": len(sp_ids),
            "stationen": len(st_ids),
            "hits": probe_hits,
            "leaks": probe_leaks,
        }
        if len(sids) == 1:
            m_info = store.matter_of("decision", sids[0])
            entry["grundakte"] = m_info
            if m_info:
                edges = conn.execute(
                    "SELECT e.source, ma.key, mb.key FROM council_matter_edges e "
                    "JOIN council_matters ma ON ma.id=e.matter_a "
                    "JOIN council_matters mb ON mb.id=e.matter_b "
                    "WHERE e.matter_a=? OR e.matter_b=?",
                    (m_info["id"], m_info["id"]),
                ).fetchall()
                entry["kanten"] = sorted({f"{r[1]}->{r[2]} ({r[0]})" for r in edges})
            out["seeds"][label] = entry
        else:
            out["union"] = entry
    return out


# --------------------------------------------------------------------------- #
# Gesamtlauf über alle 20 Fälle
# --------------------------------------------------------------------------- #

STUFEN_BASIS = (
    "grundakte",
    "akte_ist",
    "auswahl_ist",
    "kontext_ist",
    "kern_ist",
    "fts_einstieg",
    "ablation_ohne_strasse",
    "ablation_ohne_stadion_1wort",
    "prototyp_akte",
    "prototyp_auswahl",
    "prototyp_kontext",
)
STUFEN_KURATIERT = (
    "kuratiert_auswahl",
    "kuratiert_kontext",
    "kuratiert_kern",
)


def _hat_use_curated() -> bool:
    return "use_curated" in inspect.signature(akte_suche.material).parameters


def _call_material(
    store: CouncilStore, frage: str, seeds: list[int], *, use_curated: bool | None = None
) -> dict[str, Any]:
    cands = [{"id": i} for i in seeds]
    if _hat_use_curated() and use_curated is not None:
        return akte_suche.material(store, frage, cands, use_curated=use_curated)
    return akte_suche.material(store, frage, cands)


def _call_kern(
    store: CouncilStore, seeds: list[int], frage: str, *, use_curated: bool | None = None
) -> dict[str, Any]:
    if _hat_use_curated() and use_curated is not None:
        return akte_suche.kern(store, seeds, frage, use_curated=use_curated)
    return akte_suche.kern(store, seeds, frage)


def run_eval(
    db_path: Path, cases_path: Path, *, zeigen: bool = False, mit_kuratiert: bool = False
) -> dict[str, Any]:
    store = open_ro_store(db_path)
    try:
        conn = store._conn
        raw = json.loads(cases_path.read_text(encoding="utf-8"))
        cases: list[dict[str, Any]] = raw["faelle"]

        fehler = validate_cases(conn, cases)
        if fehler:
            raise RuntimeError("Ungültige Referenzen in Falldatei:\n  " + "\n  ".join(fehler))

        emb = embedding_status(conn)
        kern_audit = audit_kern_seeds(store)

        kuratiert_aktiv = mit_kuratiert and _hat_use_curated()
        stufen = STUFEN_BASIS + (STUFEN_KURATIERT if kuratiert_aktiv else ())
        per_stage: dict[str, list[dict[str, Any]]] = {s: [] for s in stufen}

        for case in cases:
            cid = case["id"]
            kat = case["kategorie"]
            frage = case["frage"]
            seeds: list[int] = list(case["einstieg"])

            # 1. Grundakte
            ga_items = _grundakte_items(store, seeds)
            per_stage["grundakte"].append({"id": cid, "kategorie": kat, **_score_items(case, ga_items)})

            # 2. Akte IST
            ak_ist = matters.akte_von(store, seeds)
            per_stage["akte_ist"].append({
                "id": cid, "kategorie": kat,
                "matters": len(ak_ist["matters"]),
                **_score_items(case, ak_ist["items"]),
            })

            # 3. Auswahl IST (Standard-Pfad use_curated=False + Seed-Beschlüsse im Kontext)
            m_ist = _call_material(store, frage, seeds, use_curated=False)
            seed_set = set(seeds)
            extra_d = [d for d in m_ist["decisions"] if d["id"] not in seed_set][: akte_suche.BESCHLUESSE]
            aus_decs = store.get_decisions_by_ids(sorted(seed_set)) + extra_d
            aus_ist_obj = {
                "decisions": aus_decs,
                "speeches": m_ist["speeches"],
                "press": m_ist["press"],
                "announced": m_ist["announced"],
                "items": (
                    {("beschluss", d["id"]) for d in aus_decs}
                    | {("debatte", w["id"]) for w in m_ist["speeches"]}
                    | {("presse", p["id"]) for p in m_ist["press"]}
                    | {("station", st["id"]) for st in m_ist["announced"]}
                ),
            }
            per_stage["auswahl_ist"].append({"id": cid, "kategorie": kat, **_score_items(case, aus_ist_obj["items"])})

            # 4. Kontext IST (Lottis Prompt-Kontext mit realen Kürzungen)
            ctx_ist = _baue_lotti_kontext(store, frage, aus_ist_obj, presse_zeichen=400)
            per_stage["kontext_ist"].append({
                "id": cid, "kategorie": kat,
                "chars": ctx_ist["chars"],
                **_score_items(case, ctx_ist["items"]),
                **_score_signals(case, ctx_ist["prompt_text"]),
            })

            # 5. Kern IST (akte_suche.kern für Zuletzt: + UI-Zeitleiste, Standard-Pfad)
            k_ist = _call_kern(store, seeds, frage, use_curated=False)
            k_items = (
                {("beschluss", d["id"]) for d in k_ist["decisions"]}
                | {("presse", p["id"]) for p in k_ist["press"]}
                | {("station", st["id"]) for st in k_ist["announced"]}
            )
            st_last = akte_suche.letzte_station(k_ist["decisions"], k_ist["press"], k_ist["announced"])
            per_stage["kern_ist"].append({
                "id": cid, "kategorie": kat,
                "letzte_station": (
                    f"{st_last['art']}:{st_last['datum'][:10]}:{(st_last['c'].get('title') or '')[:45]}"
                    if st_last else None
                ),
                **_score_items(case, k_items),
            })

            # 6. Lokaler FTS-Einstieg (Diagnose ohne Vektoren/Reranker)
            fts_hits = store.search_decisions_fts(frage, limit=akte_suche.EINSTIEG)
            fts_seeds = [int(i) for i, _, _ in fts_hits]
            if fts_seeds:
                m_fts = _call_material(store, frage, fts_seeds, use_curated=False)
                fts_set = set(fts_seeds)
                fts_decs = store.get_decisions_by_ids(sorted(fts_set)) + [
                    d for d in m_fts["decisions"] if d["id"] not in fts_set
                ][: akte_suche.BESCHLUESSE]
                fts_items = (
                    {("beschluss", d["id"]) for d in fts_decs}
                    | {("debatte", w["id"]) for w in m_fts["speeches"]}
                    | {("presse", p["id"]) for p in m_fts["press"]}
                    | {("station", st["id"]) for st in m_fts["announced"]}
                )
            else:
                fts_items = set()
            per_stage["fts_einstieg"].append({
                "id": cid, "kategorie": kat,
                "fts_seeds": fts_seeds,
                **_score_items(case, fts_items),
            })

            # 7. Ablation: ohne maastrichter-strasse
            ab_str = _custom_akte(store, seeds, drop_strassen=True)
            per_stage["ablation_ohne_strasse"].append({
                "id": cid, "kategorie": kat, "matters": len(ab_str["matters"]),
                **_score_items(case, ab_str["items"]),
            })

            # 8. Ablation: ohne stadion-1-Wort-Streuung
            ab_1w = _custom_akte(store, seeds, filter_stadion_1wort=True)
            per_stage["ablation_ohne_stadion_1wort"].append({
                "id": cid, "kategorie": kat, "matters": len(ab_1w["matters"]),
                **_score_items(case, ab_1w["items"]),
            })

            # 9–11. Lokaler Prototyp: Themenverbund + 1-Hop-Kanten + saubere Presse + Auswahl + Kontext
            p_akte = _custom_akte(
                store, seeds,
                drop_strassen=True,
                filter_stadion_1wort=True,
                merge_stadion_verbund=True,
                follow_edges=True,
            )
            per_stage["prototyp_akte"].append({
                "id": cid, "kategorie": kat, "matters": len(p_akte["matters"]),
                **_score_items(case, p_akte["items"]),
            })
            p_aus = _auswahl_aus_akte(
                store, frage, seeds, p_akte["items"],
                dedup_je_akte=True, routine_hinten=True, filter_presse_titel=True,
            )
            per_stage["prototyp_auswahl"].append({
                "id": cid, "kategorie": kat, **_score_items(case, p_aus["items"]),
            })
            p_ctx = _baue_lotti_kontext(
                store, frage, p_aus,
                presse_zeichen=600,
                aktuelle_fundstelle=True,
                offene_vorlagen_aus_akte=True,
                akte_items=p_akte["items"],
            )
            per_stage["prototyp_kontext"].append({
                "id": cid, "kategorie": kat,
                "chars": p_ctx["chars"],
                **_score_items(case, p_ctx["items"]),
                **_score_signals(case, p_ctx["prompt_text"]),
            })

            # 12–14. Optional: echte kuratierte Themenakte (use_curated=True)
            if kuratiert_aktiv:
                m_cur = _call_material(store, frage, seeds, use_curated=True)
                cur_decs = store.get_decisions_by_ids(sorted(seed_set)) + [
                    d for d in m_cur["decisions"] if d["id"] not in seed_set
                ][: akte_suche.BESCHLUESSE]
                aus_cur_obj = {
                    "decisions": cur_decs,
                    "speeches": m_cur["speeches"],
                    "press": m_cur["press"],
                    "announced": m_cur["announced"],
                    "items": (
                        {("beschluss", d["id"]) for d in cur_decs}
                        | {("debatte", w["id"]) for w in m_cur["speeches"]}
                        | {("presse", p["id"]) for p in m_cur["press"]}
                        | {("station", st["id"]) for st in m_cur["announced"]}
                    ),
                }
                per_stage["kuratiert_auswahl"].append({
                    "id": cid, "kategorie": kat, **_score_items(case, aus_cur_obj["items"]),
                })
                ctx_cur = _baue_lotti_kontext(store, frage, aus_cur_obj, presse_zeichen=400)
                per_stage["kuratiert_kontext"].append({
                    "id": cid, "kategorie": kat,
                    "chars": ctx_cur["chars"],
                    **_score_items(case, ctx_cur["items"]),
                    **_score_signals(case, ctx_cur["prompt_text"]),
                })
                k_cur = _call_kern(store, seeds, frage, use_curated=True)
                k_cur_items = (
                    {("beschluss", d["id"]) for d in k_cur["decisions"]}
                    | {("presse", p["id"]) for p in k_cur["press"]}
                    | {("station", st["id"]) for st in k_cur["announced"]}
                )
                per_stage["kuratiert_kern"].append({
                    "id": cid, "kategorie": kat, **_score_items(case, k_cur_items),
                })

        # Aggregation je Stufe
        summary: dict[str, Any] = {}
        for stufe in stufen:
            rows = per_stage[stufe]
            pos = [r for r in rows if r["kategorie"] in ("positiv", "grenzfall")]
            neg = [r for r in rows if r["kategorie"] == "negativ"]
            pos_ok = sum(r["belege_ok"] for r in pos)
            pos_n = sum(r["belege_n"] for r in pos)
            pos_p_ok = sum(r["pflicht_ok"] for r in pos)
            pos_p_n = sum(r["pflicht_n"] for r in pos)
            pos_leaks = sum(r["leak_n"] for r in pos)
            pos_leak_cases = sum(1 for r in pos if r["leak_n"] > 0)
            neg_ok = sum(r["belege_ok"] for r in neg)
            neg_n = sum(r["belege_n"] for r in neg)
            neg_leaks = sum(r["leak_n"] for r in neg)
            neg_clean = sum(1 for r in neg if r["leak_n"] == 0)
            rec: dict[str, Any] = {
                "positiv_belege": f"{pos_ok}/{pos_n}",
                "positiv_recall": round(pos_ok / pos_n, 3) if pos_n else 0.0,
                "positiv_pflicht": f"{pos_p_ok}/{pos_p_n}",
                "positiv_pflicht_recall": round(pos_p_ok / pos_p_n, 3) if pos_p_n else 0.0,
                "positiv_leaks": pos_leaks,
                "positiv_faelle_mit_leak": f"{pos_leak_cases}/{len(pos)}",
                "negativ_belege": f"{neg_ok}/{neg_n}",
                "negativ_leaks": neg_leaks,
                "negativ_sauber": f"{neg_clean}/{len(neg)}",
            }
            if "signale_ok" in rows[0]:
                s_ok = sum(r["signale_ok"] for r in pos)
                s_n = sum(r["signale_n"] for r in pos)
                rec["positiv_signale"] = f"{s_ok}/{s_n}"
                rec["positiv_signale_quote"] = round(s_ok / s_n, 3) if s_n else 0.0
            summary[stufe] = rec

        bericht = {
            "db": str(db_path),
            "cases": str(cases_path),
            "faelle_gesamt": len(cases),
            "embeddings": emb,
            "kern_seeds": kern_audit,
            "zusammenfassung": summary,
            "details": per_stage,
        }
        _print_report(bericht, zeigen=zeigen)
        return bericht
    finally:
        store._conn.close()


def _print_report(bericht: dict[str, Any], *, zeigen: bool) -> None:
    emb = bericht["embeddings"]
    emb_sum = sum(emb.values())
    print("=== STADIONAKTE MAASTRICHTER STRASSE — LOKALE EVALUATION (READ-ONLY, 0 API-KOSTEN) ===")
    print(f"DB: {bericht['db']} | Fälle: {bericht['faelle_gesamt']} | Embeddings lokal: {emb_sum} Zeilen {emb}")
    print("\n--- 1. Referenz-Seeds (19127, 20885, 20947) in akte_von ---")
    for label, d in list(bericht["kern_seeds"]["seeds"].items()) + [("union", bericht["kern_seeds"]["union"])]:
        hits = sum(d["hits"].values())
        leaks = sum(d["leaks"].values())
        print(
            f"  Seed {label:6} | Akten={d['matters']:2} Haupt={d['hauptbeschluesse']:3} "
            f"PM={d['presse']:2} Deb={d['debatten']:4} | Pflicht-Sonden={hits}/{len(d['hits'])} "
            f"| Fremd-Leaks={leaks}/{len(d['leaks'])} | Ents={d['entities']}"
        )

    print("\n--- 2. Verlustkette & Vergleich über alle 20 Fälle (15 Positiv/Grenzfall, 5 Negativ) ---")
    header = (
        f"{'Stufe':28} | {'Pos Belege':11} | {'Pflicht':11} | {'Signale':10} | "
        f"{'Pos Leaks':11} | {'Neg Sauber':10} | {'Neg Leaks':9}"
    )
    print(header)
    print("-" * len(header))
    stufen = list(bericht["zusammenfassung"].keys())
    for stufe in stufen:
        s = bericht["zusammenfassung"][stufe]
        sig = s.get("positiv_signale", "—")
        if sig != "—":
            sig = f"{sig} ({s['positiv_signale_quote']:.0%})"
        print(
            f"{stufe:28} | {s['positiv_belege']:6} {s['positiv_recall']:4.0%} | "
            f"{s['positiv_pflicht']:6} {s['positiv_pflicht_recall']:4.0%} | "
            f"{sig:10} | {s['positiv_leaks']:2} ({s['positiv_faelle_mit_leak']:5}) | "
            f"{s['negativ_sauber']:10} | {s['negativ_leaks']:9}"
        )

    if zeigen:
        print("\n--- 3. Detail je Fall (akte_ist -> auswahl_ist -> kontext_ist vs. prototyp_kontext) ---")
        idx = {st: {r["id"]: r for r in bericht["details"][st]} for st in stufen}
        for r0 in bericht["details"]["akte_ist"]:
            cid = r0["id"]
            a_i = idx["akte_ist"][cid]
            s_i = idx["auswahl_ist"][cid]
            k_i = idx["kontext_ist"][cid]
            p_k = idx["prototyp_kontext"][cid]
            kn = idx["kern_ist"][cid]
            print(
                f"  [{r0['kategorie']:9}] {cid:38} "
                f"akte={a_i['belege_ok']}/{a_i['belege_n']}(L{a_i['leak_n']}) "
                f"ausw={s_i['belege_ok']}/{s_i['belege_n']}(L{s_i['leak_n']}) "
                f"ctx={k_i['belege_ok']}/{k_i['belege_n']} sig={k_i['signale_ok']}/{k_i['signale_n']}(L{k_i['leak_n']}) "
                f"→ proto={p_k['belege_ok']}/{p_k['belege_n']} sig={p_k['signale_ok']}/{p_k['signale_n']}(L{p_k['leak_n']})"
            )
            if k_i["fehlt"] or k_i["signale_fehlt"] or k_i["leaks"]:
                print(
                    f"      IST-Lücken: fehlt={k_i['fehlt']} sig_fehlt={k_i['signale_fehlt']} "
                    f"leaks={k_i['leaks']} | kern_last={kn['letzte_station']}"
                )


def main() -> int:
    ap = argparse.ArgumentParser(description="Lokale Evaluation der Stadionakte Maastrichter Straße.")
    ap.add_argument("--db", type=Path, default=DEFAULT_DB, help="SQLite-Pfad (wird read-only geöffnet)")
    ap.add_argument("--cases", type=Path, default=DEFAULT_CASES, help="Pfad zur Falldatei")
    ap.add_argument("--zeigen", action="store_true", help="Einzelzeile je Fall ausgeben")
    ap.add_argument(
        "--mit-kuratiert",
        action="store_true",
        help="Zusätzlich den kuratierten Pfad (use_curated=True) gegen den Standard-Pfad messen",
    )
    ap.add_argument("--json", type=Path, metavar="PFAD", help="Optionaler JSON-Export außerhalb eval/results/")
    args = ap.parse_args()
    bericht = run_eval(args.db, args.cases, zeigen=args.zeigen, mit_kuratiert=args.mit_kuratiert)
    if args.json:
        args.json.parent.mkdir(parents=True, exist_ok=True)
        args.json.write_text(json.dumps(bericht, ensure_ascii=False, indent=2), encoding="utf-8")
        print(f"\n→ JSON geschrieben: {args.json}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
