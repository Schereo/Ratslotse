"""Die Facette `sicherung` — Haushaltssicherung und die Maßnahmen des Konzepts.

Prüfstein (gemessen 29.11.2026): „Muss Oldenburg in die Haushaltssicherung?"
bekam Produktzeilen zur „Sicherstellung Datenschutz", „Reicht die Rücklage der
Stadt noch?" gar nichts — und „Wird die Grundsteuer erhöht?" wusste nichts von
der Maßnahme, weil die Volltextsuche nur den Anfang einer Anlage kennt."""
import pytest

from council import qa
from council.geld import sicherung

NAME = sicherung.NAME

ZIEHT = [
    "Muss Oldenburg in die Haushaltssicherung?",
    "Was steht im Haushaltssicherungskonzept?",
    "Reicht die Rücklage der Stadt noch?",
    "Ist die Überschussrücklage aufgebraucht?",
    "Welche Sparmaßnahmen plant die Stadt?",
    "Wo will die Stadt sparen?",
    # Der zweite Weg: Ob etwas teurer wird oder wegfällt.
    "Wird die Grundsteuer erhöht?",
    "Werden die Parkgebühren teurer?",
    "Welche Zuschüsse werden gestrichen?",
]
ZIEHT_NICHT = [
    "Was kostet die Feuerwehr?",
    "Wie hoch ist die Grundsteuer?",
    "Wie viele Einwohner hat Oldenburg?",
    "Wie ist der Stand beim Stadion?",
    "Was hat der Rat zur Baumschutzsatzung beschlossen?",
    # „gestrichen" und „erhöht" ohne Geldbezug: Farbe und Bordsteine.
    "Wurde die Fassade des Rathauses gestrichen?",
    "Wird der Bordstein an der Haltestelle erhöht?",
]

JAHRE = (2027, 2028, 2029, 2030)


def _massnahme(code, label, kind, *betraege):
    return {"code": code, "label": label, "kind": kind,
            "amounts": [{"year": y, "amount": float(b)} for y, b in zip(JAHRE, betraege)]}


MASSNAHMEN = [
    _massnahme("HSK27_20.40", "Erhöhung der Grundsteuer", "revenue", 5e6, 5e6, 5e6, 5e6),
    _massnahme("HSK27_41.88", "Anpassung der allgemeinen Parkgebühren sowie die Gebühren der "
               "Bewohnerparkausweise", "revenue", 1e6, 2e6, 3e6, 3e6),
    _massnahme("HSK27_11.21", "Reduzierung des Zuschusses für den GO! Startup Incubator",
               "expense", 30_000, 30_000, 30_000, 30_000),
    _massnahme("HSK27_55.137", "befristeter Wegfall des Sicherheitsdienstes", "expense",
               100_000, 0, 0, 0),
]
SICHERUNG = {
    "statement": "Die Stadt Oldenburg wird sich daher ab dem Jahr 2027 in die "
                 "Haushaltssicherung begeben müssen.",
    "source": {"label": "2027 001 Vw Vorbericht", "url": "https://example.org/v.pdf",
               "as_of": None},
    "reserve": {"amount": 197.8e6, "forecast_year": 2026, "forecast_deficit": 64.9e6,
                "remaining": 132.9e6, "remaining_as_of": "2026-12-31",
                "draft_deficit": 170_145_721.0, "uncovered": 37.2e6},
    "concept": {"source": {"label": "2027 027 Vw Konsolidierungskonzept 2027",
                           "url": "https://example.org/k.pdf", "as_of": None},
                "years": [{"year": 2027, "deficit": -170_145_721.0, "revenue_measures": 6_155_300.0,
                           "expense_measures": 805_868.0, "relief": 6_961_168.0,
                           "deficit_after": -163_184_553.0}],
                "measures": MASSNAHMEN},
}


class _Store(sicherung.Store):
    """Die Facette ohne Datenbank: Der Entwurf kommt aus dem Test."""


@pytest.fixture()
def store(monkeypatch):
    monkeypatch.setattr(sicherung.budget_draft, "overview",
                        lambda _store: {"year": 2027, "security": SICHERUNG})
    return _Store()


@pytest.mark.parametrize("frage", ZIEHT)
def test_fragen_zur_sicherung_ziehen_die_facette(frage):
    assert NAME in qa.geld_facetten(frage, "topic"), frage


@pytest.mark.parametrize("frage", ZIEHT_NICHT)
def test_andere_fragen_ziehen_sie_nicht(frage):
    assert NAME not in qa.geld_facetten(frage, "topic"), frage


def test_die_frage_nach_der_sicherung_bekommt_alles(store):
    d = store.sicherung_context(["Muss", "Oldenburg", "Haushaltssicherung"], None)
    b = sicherung.block(d)
    assert "HAUSHALTSSICHERUNG AB 2027" in b and "§ 110 NKomVG" in b
    assert "„Die Stadt Oldenburg wird sich daher ab dem Jahr 2027" in b
    # Die Rechnung des Vorberichts, jede Zahl unter ihrem Jahr.
    assert "- Überschussrücklage Ende 2025: 197,8 Mio. €" in b
    assert "- erwarteter Fehlbedarf 2026 (Prognose der Verwaltung): 64,9 Mio. €" in b
    assert "- verbleibende Rücklage am 31.12.2026: 132,9 Mio. €" in b
    assert "- ungedeckter Fehlbetrag 2027 (NICHT durch die Rücklage gedeckt): 37,2 Mio. €" in b
    assert ("  - 2027: Fehlbedarf laut Entwurf 170,1 Mio. €, Maßnahmen des Konzepts 2027 "
            "7,0 Mio. €, Fehlbedarf 2027 danach 163,2 Mio. €") in b
    # Die Maßnahmen: größte zuerst, als Vorschlag gekennzeichnet.
    assert "VORSCHLÄGE der Verwaltung" in b
    assert b.index("Erhöhung der Grundsteuer") < b.index("Parkgebühren")
    assert ("- Maßnahme „Erhöhung der Grundsteuer“ (HSK27_20.40, Mehrertrag), je Jahr "
            "2027 bis 2030: 2027 5,0 Mio. €") in b
    assert len(b) <= sicherung.FACETTE.grenze


def test_die_frage_nach_einer_erhoehung_bekommt_nur_ihre_massnahme(store):
    """„Wird die Grundsteuer erhöht?" — die eine Maßnahme, und der Hinweis,
    dass es ein Vorschlag ist. Nicht die Rücklage, nicht die Tabelle."""
    d = store.sicherung_context(["Wird", "Grundsteuer", "erhöht"], None)
    assert [m["code"] for m in d["measures"]] == ["HSK27_20.40"]
    b = sicherung.block(d)
    assert "MASSNAHMEN AUS DEM HAUSHALTSSICHERUNGSKONZEPT" in b
    assert "nie „wird erhöht“" in b and "NOCH NICHT" in b
    assert "- Maßnahme „Erhöhung der Grundsteuer“ (HSK27_20.40, Mehrertrag)" in b
    assert "Überschussrücklage" not in b and "Parkgebühren" not in b


def test_plural_und_umlaut_finden_die_massnahme(store):
    """„Zuschüsse" (zuschuesse) muss „Zuschusses" finden — die Liste schreibt
    im Genitiv."""
    d = store.sicherung_context(["Welche", "Zuschüsse", "gestrichen"], None)
    assert [m["code"] for m in d["measures"]] == ["HSK27_11.21"]
    d = store.sicherung_context(["Werden", "Parkgebühren", "teurer"], None)
    assert [m["code"] for m in d["measures"]] == ["HSK27_41.88"]


def test_ohne_passende_massnahme_schweigt_der_zweite_weg(store):
    """„Wird das Stadion teurer?" zieht die Facette am Wort „teurer" — aber
    keine Maßnahme nennt das Stadion. Dann hat diese Quelle nichts zu sagen."""
    assert store.sicherung_context(["Wird", "Stadion", "teurer"], None) is None
    # Die Auslöser selbst und Allerweltswörter der Liste finden nichts.
    assert store.sicherung_context(["Erhöhung", "Anpassung", "Stadt"], None) is None


def test_ohne_entwurf_oder_ohne_satz_gibt_es_nichts(monkeypatch):
    for antwort in ({"year": None, "security": None}, {"year": 2027, "security": None}):
        monkeypatch.setattr(sicherung.budget_draft, "overview", lambda _s, a=antwort: a)
        assert _Store().sicherung_context(["Haushaltssicherung"], None) is None
    assert sicherung.block(None) == ""
