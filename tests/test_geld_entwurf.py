"""Die Facette `entwurf` — der Haushaltsentwurf des offenen Jahres.

Prüfstein (gemessen 29.11.2026): „Wie hoch ist das Defizit im Haushalt 2027?"
bekam Vollzug 2026 und Jahresabschluss 2025, die Zahl des Entwurfs aber nicht;
„Warum fehlt der Stadt 2027 so viel Geld?" bekam gar keinen Baustein."""
import pytest

from council import qa
from council.geld import entwurf
from tests.test_budget_draft import MIO, bestand  # noqa: F401 — Plan 2026, Entwurf 2027

NAME = entwurf.NAME

ZIEHT = [
    "Was steht im Haushaltsentwurf?",
    "Was plant die Verwaltung im Entwurf für den Haushalt 2027?",
    "Wie hoch ist das Defizit im Haushalt 2027?",
    "Warum fehlt der Stadt 2027 so viel Geld?",
    "Wie groß ist das Minus im Haushalt der Stadt?",
    "Wie ist die Haushaltslage?",
]
ZIEHT_NICHT = [
    # Das Defizit eines anderen — eine Frage an dessen Abschluss.
    "Wie hoch ist das Defizit des Klinikums?",
    "Was kostet die Feuerwehr?",
    "Wie viele Einwohner hat Oldenburg?",
    "Wie ist der Stand beim Stadion?",
    # „Stadion" ist nicht „Stadt".
    "Wie hoch ist das Defizit beim Stadion?",
]


@pytest.mark.parametrize("frage", ZIEHT)
def test_fragen_zum_entwurf_ziehen_die_facette(frage):
    assert NAME in qa.geld_facetten(frage, "topic"), frage


@pytest.mark.parametrize("frage", ZIEHT_NICHT)
def test_andere_fragen_ziehen_sie_nicht(frage):
    assert NAME not in qa.geld_facetten(frage, "topic"), frage


def test_der_baustein_traegt_entwurf_vergleich_und_gruende(bestand):  # noqa: F811
    d = bestand.entwurf_context(["Defizit", "Haushalt"], None)
    assert (d["year"], d["previous_year"]) == (2027, 2026)
    b = entwurf.block(d)
    assert "HAUSHALTSENTWURF 2027" in b and "NOCH NICHT" in b
    assert "- Erträge 2027 (Entwurf): 610,0 Mio. €" in b
    assert "- ordentliches Ergebnis 2027 (Entwurf): -181,0 Mio. € — ein Minus" in b
    # Das Vorjahr ist als BESCHLOSSEN gekennzeichnet — zwei Arten von Zahl.
    assert "BESCHLOSSENE Plan 2026: Erträge 600,0 Mio. €" in b
    # Die Gründe: jede Zeile nennt beide Jahre und die Richtung.
    assert "  - Steuern 2027 gegenüber 2026: +40,0 Mio. €" in b
    assert "  - Personal 2027 gegenüber 2026: -20,0 Mio. €" in b
    assert "  - Gewerbesteuer (Ertrag), 2026 und 2027: 2026 380,0 Mio. €, 2027 420,0 Mio. €" in b
    assert "  - ordentliches Ergebnis 2028 (Finanzplanung): -150,0 Mio. €" in b
    assert len(b) <= entwurf.FACETTE.grenze


def test_ein_anderes_jahr_ist_keine_frage_an_den_entwurf(bestand):  # noqa: F811
    """„Wie hoch war das Defizit 2025?" meint den Jahresabschluss. Der Entwurf
    2027 daneben wäre die falsche Zahl unter der richtigen Frage."""
    assert bestand.entwurf_context(["Defizit"], 2025) is None
    assert bestand.entwurf_context(["Defizit"], 2027) is not None
    assert entwurf.block(None) == ""


def test_das_jahresergebnis_steht_neben_dem_ordentlichen(bestand, source):  # noqa: F811
    """Vorbericht und Presse nennen das JAHRESERGEBNIS (2027: −170,1), die
    Haushaltsseite das ordentliche (−172,7). Steht nur eine der beiden im
    Baustein, hält das Modell die andere für einen Fehler."""
    zeilen = [dict(r) for r in bestand.get_ergebnishaushalt() if r["plan_budget_year"] == 2027]
    zeilen.append({"year": 2027, "kind": "budget", "nr": 24,
                   "label": "außerordentliches Ergebnis", "amount": 2.5 * MIO, "is_total": True})
    bestand.save_ergebnishaushalt(2027, zeilen, source("2027 005 Vw Gesamtergebnishaushalt"))
    b = entwurf.block(bestand.entwurf_context([], None))
    assert "- Jahresergebnis 2027 (Entwurf; ordentliches plus außerordentliches Ergebnis" in b
    assert "-178,5 Mio. €" in b


def test_ein_neuer_zuschnitt_wird_gesagt():
    """Wechselt eine Aufgabe den Teilhaushalt, ist die Veränderung nicht nur
    mehr oder weniger Geld — der Baustein sagt es an der Zeile."""
    b = entwurf.block({
        "year": 2027, "previous_year": 2026,
        "totals": {"revenues": 1.0, "expenses": 2.0, "result": -1.0}, "previous": None,
        "bridge": None, "movers": [], "outlook": [], "upcoming": [], "beleg": None,
        "areas": [{"sub_budget_no": 6, "area": "Kultur und Museen",
                   "previous_area": "Kultur, Museen, Sport", "revenues": 0.0,
                   "expenses": 27.4 * MIO, "previous_revenues": 0.0,
                   "previous_expenses": 39.7 * MIO}]})
    assert ("Kultur und Museen, Aufwendungen 2026 und 2027: 2026 39,7 Mio. €, "
            "2027 27,4 Mio. €") in b
    assert "hieß 2026 noch „Kultur, Museen, Sport“" in b
