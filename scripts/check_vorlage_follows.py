#!/usr/bin/env python3
"""Verfolgte Vorgänge: neue Beratungsstationen melden (Design 28a/W1).

Themen und Ausschuss-Abos sind breite Netze. Wer EINE Vorlage durch die
Gremien begleiten will — die Schule im eigenen Viertel, das Stadion —, klickt
auf der Beschluss-Seite „Diesen Vorgang verfolgen". Dieser Lauf holt für jeden
verfolgten Vorgang die offizielle Beratungsfolge und meldet, was seit der
letzten Meldung dazugekommen ist: eine neue Station, ein nachgetragenes
Ergebnis.

Bewusst kein LLM und kein Zusatz-Scraping über das Nötige hinaus: Geholt wird
nur, was Menschen tatsächlich verfolgen — eine kleine, von Nutzer*innen selbst
bestimmte Menge.

Täglich per Cron, nach check_protocols.
"""
from __future__ import annotations

import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))

from dotenv import load_dotenv
load_dotenv(ROOT / ".env")

from council import stammdaten, vorgang_mail
from council.scraper import CouncilScraper
from council.store import CouncilStore
from kern import notify
from kern.store import Store

RATSLOTSE_DB = ROOT / "data" / "ratslotse.sqlite"
COUNCIL_DB = ROOT / "data" / "council.sqlite"


def signature(rows: list[dict]) -> list[str]:
    """Fingerabdruck je Station — muss zum Backend passen (routers/council.py,
    _stations_signature). Datum, Gremium, Ergebnis: Eine Station gilt auch dann
    als neu, wenn nur das Ergebnis nachgetragen wurde — genau darauf wartet man."""
    return [vorgang_mail.kennung(r) for r in rows]


def main() -> dict:
    ratslotse = Store(RATSLOTSE_DB)
    follows = ratslotse.get_vorlage_follow_targets()
    if not follows:
        ratslotse.close()
        print("Keine verfolgten Vorgänge.")
        return {"Verfolgte Vorgänge": 0, "Benachrichtigungen": 0}

    council = CouncilStore(COUNCIL_DB)
    scraper = CouncilScraper()

    # Je kvonr EINMAL holen, auch wenn ihm mehrere Konten folgen.
    kvonrs = sorted({f["kvonr"] for f in follows})
    print(f"{len(follows)} Follow(s) auf {len(kvonrs)} Vorgang/Vorgänge.")
    aktuell: dict[int, list[str]] = {}
    stationen: dict[int, list[dict]] = {}
    fehler = 0
    for kvonr in kvonrs:
        try:
            rows = stammdaten.fetch_beratungsfolge(scraper, kvonr)
            council.save_beratungen(kvonr, rows)
            stationen[kvonr] = rows
            aktuell[kvonr] = signature(rows)
        except Exception as exc:  # noqa: BLE001 — ein kaputter Vorgang stoppt den Lauf nicht
            fehler += 1
            print(f"  kvonr={kvonr} FEHLER: {exc!r}")
            # Nothing is reported and no state is kept. The stored stations may
            # hold one the weekly run found; reporting it here would name no
            # station, and the next run with fresh data does it properly.

    gemeldet = 0
    for f in follows:
        jetzt = aktuell.get(f["kvonr"], [])
        try:
            vorher = set(json.loads(f.get("stations") or "[]"))
        except (ValueError, TypeError):
            vorher = set()
        neu = [s for s in jetzt if s not in vorher]
        if not neu:
            continue
        try:
            # Design 30a (N4): einreihen statt senden — sonst gälten weder
            # Nachtruhe noch Tagesgrenze, und der Schalter „Verfolgte Vorgänge"
            # in „Mein Konto" hätte keine Wirkung.
            title, body = vorgang_mail.vorgang(f, neu, stationen.get(f["kvonr"], []), council)
            if not notify.einreihen(ratslotse, f["owner_id"], notify.N4_VORGANG, title, body, "/topics"):
                # Anlass abgeschaltet — Stand trotzdem fortschreiben, sonst
                # käme beim Einschalten die ganze Historie auf einmal.
                ratslotse.mark_vorlage_follow_notified(f["id"], json.dumps(jetzt, ensure_ascii=False))
                continue
            gemeldet += 1
            print(f"  owner {f['owner_id']} ← kvonr={f['kvonr']}: {len(neu)} neue Station(en)")
        except Exception:  # noqa: BLE001 — Zustellfehler darf den Stand nicht einfrieren
            print(f"  owner {f['owner_id']}: Zustellung fehlgeschlagen")
            continue
        ratslotse.mark_vorlage_follow_notified(f["id"], json.dumps(jetzt, ensure_ascii=False))

    council.close()
    zugestellt = notify.zustellen(ratslotse)
    ratslotse.close()
    print(f"Fertig — {gemeldet} eingereiht, {zugestellt} zugestellt.")
    return {
        "Verfolgte Vorgänge": len(kvonrs),
        "Follows": len(follows),
        "Benachrichtigungen": gemeldet,
        "Abruf-Fehler": fehler,
    }


if __name__ == "__main__":
    from kern.alerts import run_guarded
    run_guarded("check_vorlage_follows", main)
