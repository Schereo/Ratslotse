#!/usr/bin/env python3
"""Grundakten und kuratierte Themenakten von Hand neu aufbauen (docs/plan-akte.md).

Im Betrieb baut ``check_protocols.py`` sie jede Nacht neu. Auf dev laufen
keine Crons — dort und nach einem Abzug (``scripts/lokale_daten.py setz``)
entstehen sie nur über dieses Skript. Ohne LLM.

Mit ``--nur-themenakten`` werden ausschließlich die kuratierten Themenakten
(``council_curated_dossier_matters`` und ``council_curated_dossier_items``)
aus dem bestehenden ``council_matters``-Bestand neu berechnet (~2–3 s) oder bei
leerer Basis bzw. Fehler beide gemeinsam invalidiert. Das nutzt
``scripts/blaugruen.py neustart`` auf dev direkt nach dem nächtlichen Spiegel.

    python scripts/build_matters.py
    python scripts/build_matters.py --nur-themenakten
    python scripts/build_matters.py --db /pfad/zur/council.sqlite
"""
from __future__ import annotations

import argparse
import contextlib
import fcntl
import json
import os
import sqlite3
import sys
import time
from collections.abc import Iterator
from pathlib import Path
from typing import Any

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))

from council import matters, themenakten  # noqa: E402
from council.store import CouncilStore  # noqa: E402

#: Standard-Wartezeit auf die Prozess-Sperre (verhindert Überschneidungen
#: zwischen ``deploy-dev.yml`` und ``blaugruen.py neustart``).
LOCK_TIMEOUT_S = 60.0


@contextlib.contextmanager
def _build_lock(db_path: Path, timeout_s: float = LOCK_TIMEOUT_S) -> Iterator[None]:
    """Exklusive Datei-Sperre je Datenbank gegen gleichzeitige Aufbauten."""
    db_path.parent.mkdir(parents=True, exist_ok=True)
    lock_path = db_path.parent / f".{db_path.name}.build_matters.lock"
    deadline = time.monotonic() + max(0.0, timeout_s)
    fh = lock_path.open("a+", encoding="utf-8")
    acquired = False
    try:
        while True:
            try:
                fcntl.flock(fh.fileno(), fcntl.LOCK_EX | fcntl.LOCK_NB)
                acquired = True
                break
            except BlockingIOError:
                if time.monotonic() >= deadline:
                    raise TimeoutError(
                        f"Sperre {lock_path} nach {timeout_s:.1f} s weiter belegt"
                    ) from None
                time.sleep(0.2)
        yield
    finally:
        if acquired:
            fcntl.flock(fh.fileno(), fcntl.LOCK_UN)
        fh.close()


def _wal_checkpoint_passive(store: CouncilStore) -> None:
    try:
        store._conn.execute("PRAGMA wal_checkpoint(PASSIVE)")
    except sqlite3.Error:
        pass


def build_curated_only(db_path: Path) -> tuple[int, dict[str, Any]]:
    """Nur die kuratierten Themenakten atomar aus ``council_matters`` aufbauen.

    Bei leerer ``council_matters``-Tabelle oder Fehler werden **beide**
    kuratierten Tabellen atomar geleert, damit nach einem Spiegel niemals
    veraltete ``item_id``-Zeilen aus einer anderen Umgebung überleben.
    """
    if not db_path.is_file() or db_path.stat().st_size == 0:
        return 1, {"error": f"Datenbank fehlt oder ist leer: {db_path}"}
    store = CouncilStore(db_path)
    try:
        if not store.matters_built_at():
            store.replace_curated_dossiers([], [])
            _wal_checkpoint_passive(store)
            return 0, {"invalidated": True, "reason": "council_matters leer"}
        try:
            stats = themenakten.build(store)
        except Exception as exc:  # noqa: BLE001 — abgeleitete Tabellen sauber leeren
            try:
                store.replace_curated_dossiers([], [])
            except Exception:  # noqa: BLE001 — Originalfehler nicht überdecken
                pass
            _wal_checkpoint_passive(store)
            return 1, {"invalidated": True, "error": str(exc)}
        _wal_checkpoint_passive(store)
        return 0, stats
    finally:
        store.close()


def main(argv: list[str] | None = None) -> int:
    default_db = Path(os.environ.get("COUNCIL_DB") or ROOT / "data" / "council.sqlite")
    ap = argparse.ArgumentParser(description="Grundakten und Themenakten neu aufbauen")
    ap.add_argument("--db", type=Path, default=default_db)
    ap.add_argument(
        "--nur-themenakten",
        action="store_true",
        help="Nur die kuratierten Themenakten aus bestehenden Grundakten neu bauen (~2-3 s)",
    )
    ap.add_argument(
        "--lock-timeout",
        type=float,
        default=LOCK_TIMEOUT_S,
        help="Maximale Wartezeit in Sekunden auf die Datei-Sperre",
    )
    args = ap.parse_args(argv)
    if args.nur_themenakten and (not args.db.is_file() or args.db.stat().st_size == 0):
        print(f"FEHLER: Datenbank fehlt oder ist leer: {args.db}", file=sys.stderr)
        return 1
    try:
        with _build_lock(args.db, args.lock_timeout):
            if args.nur_themenakten:
                rc, ergebnis = build_curated_only(args.db)
                ziel = sys.stdout if rc == 0 else sys.stderr
                print(json.dumps(ergebnis, ensure_ascii=False), file=ziel)
                return rc
            store = CouncilStore(args.db)
            try:
                print(json.dumps(matters.build(store), ensure_ascii=False))
                _wal_checkpoint_passive(store)
            finally:
                store.close()
    except TimeoutError as exc:
        print(f"FEHLER: {exc}", file=sys.stderr)
        return 1
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
