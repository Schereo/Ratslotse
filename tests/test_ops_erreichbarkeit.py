"""Der Anpinger von außen (scripts/ops_erreichbarkeit.py) — ein Meldeweg.

Vom 08. bis 10.12.2026 gab jede öffentliche Ratsseite Gästen 500, und der
Anpinger blieb grün, weil er nur die Startseite und zwei API-Pfade fragte. Was
er seitdem als Störung erkennt, steht hier fest: Ein Meldeweg, der still
kaputtgeht, ist schlimmer als keiner.
"""
from __future__ import annotations

import json
import sys
from pathlib import Path

import pytest

WURZEL = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(WURZEL))

from scripts import ops_erreichbarkeit as oe  # noqa: E402

RATSSEITE = ('<html><head><title>Beschluss | Ratslotse</title>'
             '<link rel="canonical" href="https://ratslotse.de/council/decision?id=1"/>'
             '</head><body><h1>Radweg</h1></body></html>')
NOINDEX = RATSSEITE.replace("</head>", '<meta name="robots" content="noindex, follow"/></head>')


@pytest.fixture
def ohne_netz(monkeypatch):
    """Jeder Abruf bleibt ohne Antwort — die Proben werden trotzdem gebaut."""
    monkeypatch.setattr(oe, "abruf", lambda _url: (0, ""))


def probe(pfad: str) -> oe.Probe:
    return next(p for b in oe.bereiche("http://nirgends") for p in b.proben if p.pfad.startswith(pfad))


def test_ratsseite_scheitert_an_status_und_inhalt(ohne_netz):
    seite = oe.seite("/council/archiv")
    assert oe.bewerten(seite, 200, RATSSEITE).ok
    assert oe.bewerten(seite, 500, "Internal Server Error").befund == "antwortet 500"
    assert oe.bewerten(seite, 200, RATSSEITE.replace("canonical", "x")).befund == "ohne Canonical"
    # Nur das Gerüst, der Inhalt käme erst per Skript: für Crawler leer.
    assert oe.bewerten(seite, 200, RATSSEITE.replace("<h1>", "<p>")).befund == "ohne Überschrift im HTML"
    assert oe.bewerten(seite, 200, NOINDEX).befund == "steht auf noindex"
    # Die Suche sagt noindex mit Absicht.
    assert oe.bewerten(probe("/suche"), 200, NOINDEX).ok


def test_ohne_ermittelte_adresse_scheitert_die_probe_statt_zu_fehlen(ohne_netz):
    assert not oe.bewerten(probe("/council/decision"), 200, RATSSEITE).ok


def test_robots_mit_den_dev_regeln_ist_eine_stoerung(ohne_netz):
    prod = ("User-Agent: *\nAllow: /council/decision\nDisallow: /api/\n\n"
            "Sitemap: https://ratslotse.de/sitemap.xml\n")
    assert oe.bewerten(probe("/robots.txt"), 200, prod).ok
    assert not oe.bewerten(probe("/robots.txt"), 200, "User-Agent: *\nDisallow: /\n").ok


def test_ein_aussetzer_ist_keine_stoerung(monkeypatch):
    antworten = iter([(0, ""), (200, "")])
    monkeypatch.setattr(oe, "abruf", lambda _url: next(antworten))
    liste = [oe.Bereich("api", "API", [oe.Probe("/api/health")])]
    assert oe.befund_zeile(oe.pruefen("http://h", liste, versuche=3, pause=0)) == ""


def test_anmerkung_und_befund_ueberstehen_ihren_weg():
    """Die Anmerkung liest die Statusseite als JSON; der Befund geht über SSH
    in eine einfach gequotete Shell-Zeile."""
    liste = [oe.Bereich("ratsseiten", "Ratsseiten ohne Konto", [oe.Probe("/a?q=100%'x")])]
    ergebnisse = {"ratsseiten": [oe.Ergebnis("/a?q=100%'x", 200, "ohne <title>")]}
    kopf, text = oe.anmerkung(liste, ergebnisse).split("::", 2)[1:]
    assert kopf == "notice title=ratslotse-status"
    assert "%25" in text
    daten = json.loads(text.replace("%0A", "\n").replace("%0D", "\r").replace("%25", "%"))
    assert daten["bereiche"] == [{"key": "ratsseiten", "name": "Ratsseiten ohne Konto", "ok": False,
                                  "befunde": ["/a?q=100%'x: ohne <title>"]}]
    assert oe.befund_zeile(ergebnisse) == " /a?q=100%x:200 (ohne <title>)"
