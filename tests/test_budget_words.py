"""What the search for budget tasks claims about an everyday word.

A wrong match is silent and looks like a fact: „Waldkindergarten“ once came out
as „Im Haushaltsplan steht das unter ‚Unterh. von öffentlichem Grün‘“ with
9.1 million euros next to it, because the word begins with „Wald“ (12/2026).
"""
import pytest

from council.budget_words import search_tasks


def _task(number: str, name: str, text: str = "") -> dict:
    return {"product_no": f"P10.{number}", "product_name": name, "office": "Amt",
            "short_description": text, "earlier_description": None}


ROWS = [
    _task("360001", "Kindertagesbetreuung", "Betreuung von Kindern in Kitas"),
    _task("551200", "Unterh. von öffentlichem Grün", "Hierzu zählen Grünanlagen, Spielplätze"),
    _task("540002", "Verkehrsflächen und -anlagen"),
    _task("281002", "Kultur- u. Künstlerförderung"),
    _task("553000", "Friedhofs- und Bestattungswesen"),
    _task("360006", "Jugendhilfezentrum", "Es hält die Straßensozialarbeit bereit"),
    _task("111003", "Rechnungswesen"),
    _task("111100", "Liegenschaften", "An- und Verkauf von Grundstücken"),
]
GRANTS = [{"product_no": "111003.005", "amount": 10_189_720.0,
           "description": "Ausgleichsleistung Bäderbetriebsgesellschaft Oldenburg"}]


@pytest.mark.parametrize("word, tasks, claimed, sure", [
    # The word itself, in any number: the plan's name is a fact.
    ("Kitas", ["Kindertagesbetreuung"], ["Kindertagesbetreuung"], True),
    ("Gräber", ["Friedhofs- und Bestattungswesen"], ["Friedhofs- und Bestattungswesen"], True),
    # A compound means what stands at its end, and only as the nearest fit.
    ("Waldkindergarten", ["Kindertagesbetreuung"], ["Kindertagesbetreuung"], False),
    ("Kunstrasen", ["Unterh. von öffentlichem Grün"], ["Unterh. von öffentlichem Grün"], False),
    # In the plan's own text: that hit, no guess at the street.
    ("Straßensozialarbeit", ["Jugendhilfezentrum"], [], True),
    # Umlauts between singular and plural.
    ("Spielplatz", ["Unterh. von öffentlichem Grün"], [], True),
    ("Grün", ["Unterh. von öffentlichem Grün"], [], True),
    # They begin like „Hort“, „Müll“ and „Grab“ and mean something else.
    ("Hortensien", [], [], True),
    ("Müller", [], [], True),
    ("Graben", [], [], True),
])
def test_what_a_word_leads_to(word, tasks, claimed, sure):
    found, meant = search_tasks(ROWS, GRANTS, word)
    assert [r["product_name"] for r in found] == tasks
    assert (meant["plan_words"], meant["plan_words_sure"]) == (claimed, sure)


@pytest.mark.parametrize("word", ["Freibad", "Freibäder", "Hallenbäder", "Schwimmkurs"])
def test_pools_lead_to_their_company_with_what_the_city_pays(word):
    _, meant = search_tasks(ROWS, GRANTS, word)
    assert {"key": "bbgo", "amount": 10_189_720.0} in meant["companies"]
