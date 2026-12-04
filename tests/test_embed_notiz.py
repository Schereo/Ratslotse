"""Wächter: Die gemeinsamen Notizen der App sind aus dem JETZIGEN Web-Code gebaut.

Die App zeigt gemeinsame Notizen mit dem Code des Webs (Tims Entscheidung
04.12.2026): `web/frontend/embed/notiz/build.mjs` bündelt `shared-note.tsx`,
`lib/shared-note-*.ts`, TipTap und Yjs in EINE Seite,
`ios/Resources/shared-note.html`, die eingecheckt ist — Xcode und die
iOS-CI bauen ohne npm.

Genau darin liegt die Falle: Wer `shared-note.tsx` oder die Krypto ändert und
das Bündel nicht neu baut, liefert die App mit dem alten Stand aus. Ein
abweichendes Schlüssel- oder Nachrichtenformat zwischen Web und App fiele erst
auf, wenn zwei Leute an derselben Notiz nichts mehr voneinander sehen. Der
Test rechnet deshalb nach, was in `bundle.lock.json` steht: jede eigene
Quelldatei, jede Version eines gebündelten Pakets und die Seite selbst.
"""
from __future__ import annotations

import hashlib
import json
from pathlib import Path

WURZEL = Path(__file__).resolve().parents[1]
FRONTEND = WURZEL / "web" / "frontend"
LOCK = FRONTEND / "embed" / "notiz" / "bundle.lock.json"
BEFEHL = "cd web/frontend && npm run embed:notiz"


def _lock() -> dict:
    assert LOCK.exists(), f"{LOCK.relative_to(WURZEL)} fehlt — {BEFEHL}"
    return json.loads(LOCK.read_text())


def _sha(pfad: Path) -> str:
    return hashlib.sha256(pfad.read_bytes()).hexdigest()


def test_die_seite_ist_die_gebaute():
    """Eine von Hand geänderte Seite wäre eine dritte Fassung neben Web und Bündel."""
    lock = _lock()
    seite = WURZEL / lock["output"]
    assert seite.exists(), f"{lock['output']} fehlt — {BEFEHL}"
    assert _sha(seite) == lock["output_sha256"], (
        f"{lock['output']} passt nicht zu bundle.lock.json — von Hand geändert? {BEFEHL}")


def test_jede_quelle_ist_unveraendert():
    lock = _lock()
    assert len(lock["inputs"]) >= 20, "zu wenige Quellen im Lock — Bündel umgebaut?"
    geaendert = sorted(p for p, h in lock["inputs"].items()
                       if not (WURZEL / p).exists() or _sha(WURZEL / p) != h)
    assert not geaendert, (
        "Seit dem letzten Bau der App-Notizen geändert:\n  " + "\n  ".join(geaendert)
        + f"\n\nNeu bauen und Seite samt Lock mitcommitten: {BEFEHL}")


def test_jedes_gebuendelte_paket_hat_seine_version():
    """Ein Update von Yjs oder TipTap verlangt einen neuen Bau — eines von
    Playwright nicht, deshalb stehen hier nur die gebündelten Pakete."""
    lock = _lock()
    eingetragen = json.loads((FRONTEND / "package-lock.json").read_text())["packages"]
    assert any("yjs" in p for p in lock["packages"]), "yjs fehlt in der Paketliste — Lock kaputt?"
    anders = sorted(f"{p}: gebaut mit {v}, jetzt {eingetragen.get(p, {}).get('version', 'fehlt')}"
                    for p, v in lock["packages"].items()
                    if eingetragen.get(p, {}).get("version") != v)
    assert not anders, ("Gebündelte Pakete haben sich geändert:\n  " + "\n  ".join(anders)
                        + f"\n\n{BEFEHL}")


def test_die_eigenen_dateien_des_buendels_sind_alle_eingetragen():
    """Die Gegenrichtung: Eine neue Datei unter embed/notiz, die nicht im Lock
    steht, ist entweder unbenutzt oder seit dem letzten Bau dazugekommen."""
    lock = _lock()
    eigene = {str(p.relative_to(WURZEL)) for p in (FRONTEND / "embed" / "notiz").rglob("*")
              if p.is_file() and p.name != "bundle.lock.json"}
    fehlt = sorted(eigene - set(lock["inputs"]))
    assert not fehlt, f"Nicht im Bündel (oder nicht neu gebaut): {fehlt} — {BEFEHL}"
