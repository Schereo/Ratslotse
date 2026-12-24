#!/usr/bin/env python3
"""Führt doppelte Themen zusammen (``council_entity_aliases``).

Die Entitäten-Extraktion benennt dieselbe Sache je Batch unterschiedlich, sodass
ein Gegenstand über mehrere Themen-Seiten verstreut liegt — der Bäderbetrieb unter
vier Namen, die Gebäudewirtschaft unter drei plus Abkürzung::

    python scripts/merge_entity_aliases.py --report   # Kandidaten ansehen, ohne LLM
    python scripts/merge_entity_aliases.py --dry-run  # Vorschläge des LLM, nichts speichern
    python scripts/merge_entity_aliases.py            # die geprüften Paare speichern

The model only proposes. What is saved are the checked pairs ``CURATED`` and
``APART`` in ``council/aliases.py``: read the decisions behind a proposal, enter it
there, deploy, then run without a flag (or wait for the weekly entity step).

Reversibel: Geschrieben wird nur die Alias-Tabelle, die Roh-Beobachtungen bleiben
unangetastet. Von Hand gesetzte Zuordnungen überschreibt der Lauf nie.
"""
from __future__ import annotations

import argparse
import sys
from pathlib import Path

from dotenv import load_dotenv

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))
load_dotenv(ROOT / ".env")

from council import aliases, matters  # noqa: E402
from council.store import CouncilStore  # noqa: E402

COUNCIL_DB = ROOT / "data" / "council.sqlite"


def _centroids(store: CouncilStore, ent_decs: dict) -> dict:
    """Semantischer Schwerpunkt je Entität — nur zum Vorfiltern der Teilstring-Paare.
    Fehlt numpy oder fehlen Embeddings, läuft der Rest ohne diesen Filter weiter."""
    try:
        import numpy as np
    except ImportError:
        print("! numpy fehlt — Teilstring-Kandidaten werden übersprungen.", file=sys.stderr)
        return {}
    vectors = {r[0]: np.frombuffer(r[1], dtype="float32") for r in store.get_embeddings()}
    if not vectors:
        print("! Keine Embeddings — Teilstring-Kandidaten werden übersprungen.", file=sys.stderr)
        return {}
    out = {}
    for eid, decs in ent_decs.items():
        vs = [vectors[d] for d in decs if d in vectors]
        if not vs:
            continue
        v = np.mean(vs, axis=0)
        norm = float(np.linalg.norm(v))
        if norm > 0:
            out[eid] = v / norm
    return out


def main() -> int:
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("--db", type=Path, default=COUNCIL_DB)
    ap.add_argument("--report", action="store_true",
                    help="nur die Kandidaten zeigen, kein LLM, nichts speichern")
    ap.add_argument("--dry-run", action="store_true",
                    help="mit LLM-Prüfung, aber ohne zu speichern")
    ap.add_argument("--limit", type=int, default=0, help="höchstens N Paare prüfen")
    ap.add_argument("--min-emb", type=float, default=aliases.MIN_EMB)
    args = ap.parse_args()

    store = CouncilStore(args.db)
    try:
        entities = store.entity_rows()
        by_id = {e["id"]: e for e in entities}
        ent_decs: dict[int, set] = {}
        for eid, did in store.entity_link_rows():
            ent_decs.setdefault(eid, set()).add(did)

        add, undo = store.checked_alias_changes()
        print(f"Themen gesamt: {len(entities)}")
        print(f"Geprüfte Zusammenführungen, die noch fehlen: {len(add)}, zu trennen: {len(undo)}")
        for alias, topic in add:
            print(f"  + {alias} → {topic}")
        for alias, topic in undo:
            print(f"  - {alias} | {topic}")

        if not (args.report or args.dry_run):
            store.apply_checked_aliases()
            n_ents, n_links = store.rebuild_entities_from_obs()
            print(f"\n=== {len(add)} Zusammenführungen gespeichert, {len(undo)} getrennt; "
                  f"Themen neu abgeleitet: {n_ents} ({n_links} Verknüpfungen) ===", flush=True)
            # The matters hang on the topic's slug: without this a merged page misses
            # those of the other names until the next daily run.
            print(f"Grundakten neu zugeordnet: {matters.build(store)}")
            return 0

        found = aliases.candidates(entities, ent_decs, _centroids(store, ent_decs), args.min_emb)
        cands = aliases.undecided(found, by_id, store.entity_aliases())
        if args.limit:
            cands = cands[:args.limit]

        by_art: dict[str, int] = {}
        for c in cands:
            by_art[c["art"]] = by_art.get(c["art"], 0) + 1
        print(f"\nOffene Kandidatenpaare: {len(cands)} von {len(found)}  " +
              " · ".join(f"{k} {v}" for k, v in sorted(by_art.items())))

        if args.report:
            print("\n--- Kandidaten (ungeprüft) ---")
            for c in cands:
                a, b = by_id[c["a"]], by_id[c["b"]]
                emb = f"{c['emb']:.2f}" if c["emb"] is not None else "  — "
                print(f"  [{c['art']:<14}] emb={emb} ov={c['overlap']:.2f}  "
                      f"{a['name'][:34]:<34} ({a['n']:>3}) | {b['name'][:34]} ({b['n']})")
            print("\n(--report: kein LLM aufgerufen, nichts gespeichert)")
            return 0

        print(f"\nLLM-Prüfung von {len(cands)} Paaren…", flush=True)
        confirmed = aliases.decide(cands, entities, store.entity_titles())
        print(f"Vorschläge: {len(confirmed)} von {len(cands)}\n")
        for c in confirmed:
            alias_e, canon_e = by_id[c["alias"]], by_id[c["canonical"]]
            print(f'  "{alias_e["slug"]}": "{canon_e["slug"]}",  # {c["reason"][:80]}')
        print("\n(--dry-run: nichts gespeichert — geprüfte Paare in council/aliases.py eintragen)")
    finally:
        store.close()
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
