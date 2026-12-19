"""Die Prüfungen, durch die ein entworfener Gold-Fall muss (eval/build_gold_breit.py).

Ein Modell entwirft Frage und Fakten aus den Beschlüssen eines Vorgangs. Was
davon in den breiten Satz kommt, entscheidet kein Modell allein: Das Zitat
eines Fakts muss in seiner Quelle stehen, und jede Zahl des Fakts in den
Quellen. Lässt eine dieser Prüfungen nach, steht ein erfundener Betrag als
Goldwert im Satz — und jede richtige Antwort gilt danach als falsch.
"""
from eval import build_gold_breit as breit

STATION = {"id": 18021, "session_date": "2023-02-27", "committee": "Rat", "item_number": "12.3",
           "title": "Ausweitung Begrüßungsgeld", "outcome": "accepted", "vote": "majority",
           "no_votes": None, "abstentions": 1, "template_number": "23/0069",
           "raw_result": "- mehrheitlich bei einer Enthaltung -",
           "text": "Das Begrüßungsgeld in der Stadt Oldenburg wird von 50 € auf 100 € erhöht. "
                   "Die Erhöhung wird zum 01.07.2023 wirksam."}


def _entwurf(**fakt):
    basis = {"gewicht": 3, "quelle": 1,
             "fakt": "Der Rat erhöhte das Begrüßungsgeld am 27.02.2023 von 50 € auf 100 €.",
             "zitat": "Das Begrüßungsgeld in der Stadt Oldenburg wird von 50 € auf 100 € erhöht."}
    return {"pflicht": [{**basis, **fakt}]}


def test_fakt_mit_zitat_und_zahlen_aus_der_quelle_bleibt():
    behalten, gestrichen = breit.check_draft(_entwurf(), [STATION])
    assert [f["gewicht"] for f in behalten] == [3] and not gestrichen


def test_zitat_das_nicht_in_der_quelle_steht_streicht_den_fakt():
    behalten, gestrichen = breit.check_draft(
        _entwurf(zitat="Das Begrüßungsgeld wird auf 100 € verdoppelt und gilt für alle."), [STATION])
    assert not behalten and "Zitat" in gestrichen[0]


def test_gerundete_oder_erfundene_zahl_streicht_den_fakt():
    # 150 € steht nirgends; ein falsches Datum ebenso wenig.
    for fakt in ("Der Rat erhöhte das Begrüßungsgeld auf 150 €.",
                 "Der Rat erhöhte das Begrüßungsgeld am 28.02.2023 auf 100 €."):
        behalten, gestrichen = breit.check_draft(_entwurf(fakt=fakt), [STATION])
        assert not behalten and "Zahl" in gestrichen[0], fakt


def test_zahlen_gelten_nur_als_ganze_zahl():
    """„100“ belegt nicht „1.100“ und nicht „10“ — sonst trägt jede lange
    Zahl der Quelle alle ihre Teilstücke."""
    pool = breit.norm(breit.render(STATION, 1))
    assert breit.unsupported_figures("Es sind 1.100 € und 10 Gruppen.", pool) == ["1.100", "10"]
    assert breit.unsupported_figures("Datum 27.2.2023, Betrag 100 €, Vorlage 23/0069.", pool) == []


def test_schwerer_fall_behaelt_wenige_kernfakten():
    """Jeder Kernfakt allein lässt einen Fall durchfallen. Ein Verlauf behält
    den Stand nach dem jüngsten Beschluss, ein Vergleich einen Fakt je Jahr —
    der Entwurf setzte im Pilot drei bis vier Kernfakten je Fall."""
    def fakten(*quellen):
        return [{"gewicht": 3, "quelle": q} for q in quellen]

    verlauf = fakten(2, 4, 4)
    breit.limit_core(verlauf, "stand")
    assert [f["gewicht"] for f in verlauf] == [2, 3, 2]
    vergleich = fakten(1, 1, 2)
    breit.limit_core(vergleich, "vergleich")
    assert [f["gewicht"] for f in vergleich] == [3, 2, 3]
    einzel = fakten(1, 1, 1)
    breit.limit_core(einzel, "beschluss")
    assert [f["gewicht"] for f in einzel] == [3, 3, 3]
