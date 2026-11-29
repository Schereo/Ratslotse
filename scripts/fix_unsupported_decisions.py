#!/usr/bin/env python3
"""Beschlüsse entfernen, die in ihrem Protokoll nicht vorkommen.

Anlass (29.11.2026): An der Sitzung des Kulturausschusses vom 18.11.2025
(ksinr 4397) hingen 25 Beschlüsse, die das Extraktionsmodell erfunden hat —
ein ganzer „Schulausschuss" samt abgelehnter Fraktionsanträge. Im Protokoll
steht nichts davon. Seit demselben Tag hält ``council/protocols.py::
split_unsupported`` solche Blöcke beim Einlesen draußen; dieses Skript räumt
den Bestand mit **derselben Regel** auf.

Was es tut
----------
1. Je Protokoll mit Text: die Beschlüsse der Sitzung gegen den Protokolltext
   halten. Erst ein BLOCK (``protocols.UNSUPPORTED_BLOCK``) unbelegter
   Beschlüsse zählt — ein einzelner unbelegter Titel ist eine Umformulierung
   und bleibt stehen.
2. Die betroffenen Beschlüsse samt ihrer Teilabstimmungen nennen.
3. Nur mit ``--ausfuehren``: sie löschen — und alles, was an ihrer id hängt
   (Ähnlichkeiten, Orts- und Themenzuordnungen, Embeddings, Akte, Merkliste
   und Themen-Treffer in der Konten-Datenbank). Die Tabellen werden an ihrer
   Spalte ``decision_id`` erkannt, nicht aus einer Liste: Eine neue Tabelle
   mit dieser Spalte ist damit von selbst dabei.

Die echten Beschlüsse derselben Sitzung behalten ihre ids. Deshalb wird nicht
das ganze Protokoll neu ausgelesen (das vergäbe alle ids neu, und gemerkte
Beschlüsse und geteilte Links zeigten ins Leere).

Ohne ``--ausfuehren`` ist es ein Bericht. Ein zweiter Lauf findet nichts mehr.

Aufruf::

    .venv/bin/python scripts/fix_unsupported_decisions.py
    .venv/bin/python scripts/fix_unsupported_decisions.py --ausfuehren
"""
from __future__ import annotations

import argparse
import os
import sys
from pathlib import Path

from dotenv import load_dotenv

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))
load_dotenv(ROOT / ".env")

from council import protocols  # noqa: E402
from council.store import CouncilStore  # noqa: E402

COUNCIL_DB = ROOT / "data" / "council.sqlite"

#: Abgeleitete Texte, in denen ein erfundener Beschluss Spuren hinterlassen
#: haben kann (Rückblicke, Zusammenfassungen, Fundstücke). Sie werden nur
#: DURCHSUCHT und gemeldet, nie gelöscht — was dort steht, hat ein Modell aus
#: vielen Beschlüssen zusammengeschrieben, und ob der Satz zu streichen ist,
#: entscheidet ein Mensch.
SPUREN_TABELLEN = ("recap", "summar", "finds", "sentence", "week_numbers")


def konten_db() -> Path:
    return Path(os.environ.get("RATSLOTSE_DB") or ROOT / "data" / "ratslotse.sqlite")


def find_unsupported(conn, ksinrs: list[int] | None = None) -> list[dict]:
    """Je Sitzung die Beschlüsse eines unbelegten Blocks — samt Teilabstimmungen.

    Rückgabe: ``[{"ksinr", "committee", "session_date", "rows": [Zeile, …]}]``;
    jede Zeile trägt ``id``, ``item_number``, ``title``, ``kind``."""
    wo = ""
    args: list = []
    if ksinrs:
        wo = f" AND ksinr IN ({','.join('?' * len(ksinrs))})"
        args = list(ksinrs)
    befund: list[dict] = []
    protokolle = conn.execute(
        "SELECT ksinr, raw_text FROM council_protocols "
        f"WHERE raw_text IS NOT NULL AND length(raw_text) > 500{wo} ORDER BY ksinr",
        args).fetchall()
    for p in protokolle:
        zeilen = [dict(r) for r in conn.execute(
            "SELECT id, position, kind, item_number, title, official_text "
            "FROM council_decisions WHERE ksinr = ? ORDER BY position", (p["ksinr"],))]
        beschluesse = [z for z in zeilen if z["kind"] == "decision"]
        _behalten, lose = protocols.split_unsupported(beschluesse, p["raw_text"])
        if not lose:
            continue
        lose_ids = {z["id"] for z in lose}
        # Teilabstimmungen stehen direkt hinter ihrem Beschluss (position) —
        # nicht über `parent_item` suchen: Ein erfundener Block zählt seine
        # Punkte oft neu durch, und „5" gibt es dann zweimal in der Sitzung.
        weg: list[dict] = []
        haengt_an_losem = False
        for z in zeilen:
            if z["kind"] == "decision":
                haengt_an_losem = z["id"] in lose_ids
            if haengt_an_losem:
                weg.append(z)
        sitzung = conn.execute(
            "SELECT committee, session_date FROM council_sessions WHERE ksinr = ?",
            (p["ksinr"],)).fetchone()
        befund.append({
            "ksinr": p["ksinr"],
            "committee": sitzung["committee"] if sitzung else None,
            "session_date": sitzung["session_date"] if sitzung else None,
            "total": len(beschluesse), "rows": weg})
    return befund


def _tabellen(conn) -> list[tuple[str, list[str]]]:
    aus = []
    for (name,) in conn.execute(
            "SELECT name FROM sqlite_master WHERE type = 'table' ORDER BY name"):
        if "_fts" in name or name.startswith("sqlite_"):
            continue
        spalten = [r[1] for r in conn.execute(f"PRAGMA table_info('{name}')")]
        aus.append((name, spalten))
    return aus


def delete_references(conn, ids: list[int], ohne: tuple[str, ...] = ()) -> dict[str, int]:
    """Alles löschen, was an diesen Beschluss-ids hängt. ``{tabelle: zeilen}``.

    Erkannt an der Spalte: ``decision_id`` (überall), ``neighbor_id`` (die
    Gegenrichtung der Ähnlichkeiten) und ``item_type``/``item_id`` (Akte und
    Erwähnungen führen Beschlüsse als ``item_type = 'decision'``)."""
    if not ids:
        return {}
    marken = ",".join("?" * len(ids))
    texte = [str(i) for i in ids]
    gezaehlt: dict[str, int] = {}
    for name, spalten in _tabellen(conn):
        if name in ohne:
            continue
        n = 0
        if "decision_id" in spalten:
            n += conn.execute(
                f"DELETE FROM '{name}' WHERE decision_id IN ({marken})", ids).rowcount
        if "neighbor_id" in spalten:
            n += conn.execute(
                f"DELETE FROM '{name}' WHERE neighbor_id IN ({marken})", ids).rowcount
        if "item_type" in spalten and "item_id" in spalten:
            n += conn.execute(
                f"DELETE FROM '{name}' WHERE item_type = 'decision' "
                f"AND CAST(item_id AS TEXT) IN ({marken})", texte).rowcount
        if n:
            gezaehlt[name] = n
    return gezaehlt


def find_traces(conn, titel: list[str]) -> dict[str, int]:
    """In wie vielen Zeilen abgeleiteter Texte steht einer der Titel noch?"""
    stuecke = sorted({t.strip()[:40] for t in titel if t and len(t.strip()) >= 25})
    if not stuecke:
        return {}
    spuren: dict[str, int] = {}
    for name, spalten in _tabellen(conn):
        if not any(m in name for m in SPUREN_TABELLEN):
            continue
        textspalten = [r[1] for r in conn.execute(f"PRAGMA table_info('{name}')")
                       if (r[2] or "").upper() in ("TEXT", "")]
        for spalte in textspalten:
            bedingung = " OR ".join(f"instr({spalte}, ?) > 0" for _ in stuecke)
            n = conn.execute(
                f"SELECT COUNT(*) FROM '{name}' WHERE {bedingung}", stuecke).fetchone()[0]
            if n:
                spuren[f"{name}.{spalte}"] = n
    return spuren


def main() -> int:
    ap = argparse.ArgumentParser(
        description="Beschlüsse entfernen, die in ihrem Protokoll nicht vorkommen")
    ap.add_argument("--db", type=Path, default=COUNCIL_DB)
    ap.add_argument("--konten-db", type=Path, default=None,
                    help="Vorgabe: RATSLOTSE_DB bzw. data/ratslotse.sqlite")
    ap.add_argument("--ksinr", type=int, action="append",
                    help="nur diese Sitzung(en) prüfen (mehrfach möglich)")
    ap.add_argument("--ausfuehren", action="store_true",
                    help="wirklich löschen (ohne: nur berichten)")
    args = ap.parse_args()

    if not args.db.exists():
        print(f"{args.db} gibt es nicht — nichts zu tun.")
        return 1
    store = CouncilStore(args.db)
    try:
        befund = find_unsupported(store._conn, args.ksinr)  # noqa: SLF001
        if not befund:
            print("Kein Block unbelegter Beschlüsse gefunden.")
            return 0
        ids: list[int] = []
        titel: list[str] = []
        for b in befund:
            n = sum(1 for z in b["rows"] if z["kind"] == "decision")
            print(f"\nSitzung {b['ksinr']} · {b['session_date']} · {b['committee']}: "
                  f"{n} von {b['total']} Beschlüssen ohne Beleg im Protokolltext")
            for z in b["rows"]:
                art = "" if z["kind"] == "decision" else "  (Teilabstimmung)"
                print(f"  {z['id']:>6}  TOP {z['item_number'] or '?':<5} "
                      f"{(z['title'] or '')[:88]}{art}")
                ids.append(z["id"])
                titel.append(z["title"] or "")

        spuren = find_traces(store._conn, titel)  # noqa: SLF001
        if spuren:
            print("\nSpuren in abgeleiteten Texten (werden NICHT gelöscht — ansehen):")
            for stelle, n in sorted(spuren.items()):
                print(f"  {stelle}: {n} Zeile(n)")

        if not args.ausfuehren:
            print(f"\n— Nur Bericht. {len(ids)} Zeile(n) würden gelöscht; "
                  "mit --ausfuehren wirklich löschen.")
            return 0

        marken = ",".join("?" * len(ids))
        with store.transaktion():
            gezaehlt = delete_references(store._conn, ids,  # noqa: SLF001
                                         ohne=("council_decisions",))
            weg = store._conn.execute(  # noqa: SLF001
                f"DELETE FROM council_decisions WHERE id IN ({marken})", ids).rowcount
        store.rebuild_fts()
        print(f"\n{weg} Beschluss-Zeile(n) gelöscht. Dazu:")
        for name, n in sorted(gezaehlt.items()):
            print(f"  {name}: {n}")
    finally:
        store.close()

    konten = args.konten_db or konten_db()
    if konten.exists():
        from kern.store import Store

        ks = Store(konten)
        try:
            with ks._conn:  # noqa: SLF001
                gezaehlt = delete_references(ks._conn, ids)  # noqa: SLF001
        finally:
            ks.close()
        if gezaehlt:
            print("In der Konten-Datenbank:")
            for name, n in sorted(gezaehlt.items()):
                print(f"  {name}: {n}")
        else:
            print("In der Konten-Datenbank hing nichts an diesen Beschlüssen.")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
