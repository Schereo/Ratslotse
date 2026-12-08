"""Die Kontaktadresse steht an zwei Stellen — und darf nicht auseinanderlaufen.

Web und App können sich keine Konstante teilen: Swift importiert nichts aus
TypeScript. Also gibt es zwei Kopien, und damit genau die Sorte zweiter
Wahrheit, die lautlos veraltet. Bis 09/2026 stand die Adresse sogar sechsmal
wörtlich im Frontend; wer sie geändert hätte, hätte fünf Stellen erwischt und
die sechste übersehen — auf einer Rechtsseite, die niemand nachliest.

Dieser Wächter räumt nichts auf, er hält: Eine geänderte Adresse muss in
beiden Kopien ankommen, und im Frontend darf sie nirgends mehr wörtlich
stehen.
"""
from __future__ import annotations

import re
from pathlib import Path

WURZEL = Path(__file__).resolve().parents[1]
WEB = WURZEL / "web" / "frontend" / "lib" / "kontakt.ts"
IOS = (WURZEL / "ios" / "Packages" / "RatslotseFeatures" / "Sources"
       / "RatslotseFeatures" / "AuthViews.swift")


def _web_adresse() -> str:
    treffer = re.search(r'KONTAKT_EMAIL\s*=\s*"([^"]+)"', WEB.read_text(encoding="utf-8"))
    assert treffer, f"KONTAKT_EMAIL nicht gefunden in {WEB}"
    return treffer.group(1)


def _ios_adresse() -> str:
    quelle = IOS.read_text(encoding="utf-8")
    treffer = re.search(r'enum RatslotseKontakt\s*\{[^}]*?static let email\s*=\s*"([^"]+)"',
                        quelle, re.DOTALL)
    assert treffer, f"RatslotseKontakt.email nicht gefunden in {IOS}"
    return treffer.group(1)


def test_beide_kopien_nennen_dieselbe_adresse():
    web, ios = _web_adresse(), _ios_adresse()
    assert web == ios, (
        f"Web sagt {web!r}, die App sagt {ios!r}. Beide Stellen ändern: "
        f"{WEB.relative_to(WURZEL)} und {IOS.relative_to(WURZEL)}.")


def test_das_backend_nennt_dieselbe_adresse_und_denselben_namen():
    """Die dritte Kopie: „Frag den Rat“ nennt Betreiber und Adresse, wenn
    jemand nach Ratslotse selbst fragt (``kern/kontakt.py``, 12/2026)."""
    from kern.kontakt import BETREIBER_NAME, KONTAKT_EMAIL

    name = re.search(r'name:\s*"([^"]+)"', WEB.read_text(encoding="utf-8"))
    assert name, f"ANSCHRIFT.name nicht gefunden in {WEB}"
    assert (KONTAKT_EMAIL, BETREIBER_NAME) == (_web_adresse(), name.group(1)), (
        "kern/kontakt.py weicht von web/frontend/lib/kontakt.ts ab — beide ändern.")


def test_das_frontend_tippt_die_adresse_nirgends_mehr_ab():
    """Sechs wörtliche Kopien waren der Ausgangszustand. Eine neue wäre ein
    Rückschritt — auch eine „nur schnell hier"."""
    adresse = _web_adresse()
    basis = WURZEL / "web" / "frontend"
    nachzuegler = []
    for pfad in list(basis.glob("app/**/*.tsx")) + list(basis.glob("components/**/*.tsx")) \
            + list(basis.glob("lib/**/*.ts")):
        if pfad == WEB or "node_modules" in pfad.parts or ".next" in str(pfad):
            continue
        if adresse in pfad.read_text(encoding="utf-8"):
            nachzuegler.append(str(pfad.relative_to(WURZEL)))
    assert not nachzuegler, (
        "Diese Dateien tippen die Kontaktadresse ab, statt KONTAKT_EMAIL aus "
        f"lib/kontakt.ts zu nehmen: {sorted(nachzuegler)}")


def test_die_postanschrift_steht_nur_in_kontakt_ts():
    """Dieselbe Regel für die Postanschrift: Impressum und Datenschutz nannten
    sie bis 11/2026 je wörtlich — ein Umzug hätte eine der beiden vergessen."""
    treffer = re.search(r'street:\s*"([^"]+)"', WEB.read_text(encoding="utf-8"))
    assert treffer, f"ANSCHRIFT.street nicht gefunden in {WEB}"
    strasse = treffer.group(1)
    basis = WURZEL / "web" / "frontend"
    nachzuegler = []
    for pfad in list(basis.glob("app/**/*.tsx")) + list(basis.glob("components/**/*.tsx")) \
            + list(basis.glob("lib/**/*.ts")):
        if pfad == WEB or "node_modules" in pfad.parts or ".next" in str(pfad):
            continue
        if strasse in pfad.read_text(encoding="utf-8"):
            nachzuegler.append(str(pfad.relative_to(WURZEL)))
    assert not nachzuegler, (
        "Diese Dateien tippen die Postanschrift ab, statt ANSCHRIFT aus "
        f"lib/kontakt.ts zu nehmen: {sorted(nachzuegler)}")
