"""Public search copy must never borrow a price or a vote from a neighbouring item."""
from council.topics import search_metadata


def test_report_keeps_its_own_figures_and_does_not_become_a_vote():
    report = {"outcome": "noted", "title": "Wohnungsbau", "report_text": "16 Wohnungen für 6,40 €/m²."}
    copy = {"seo_title": "Oldenburg – 16 Wohnungen", "seo_description": "Der Bericht nennt eine Miete von 6,40 €/m²."}
    assert search_metadata(report, copy) == copy
    assert not search_metadata(report, dict(copy, seo_description="Die Miete liegt bei 8,40 €/m²."))
    assert not search_metadata(report, dict(copy, seo_title="Oldenburg hat 16 Wohnungen beschlossen"))
    assert not search_metadata(report, dict(copy, seo_description=["Keine Beschreibung"]))


def test_rejection_must_be_visible_even_when_only_the_title_is_shown():
    row = {"outcome": "rejected", "title": "Grundsteuer", "official_text": "Die Grundsteuer steigt."}
    copy = {"seo_title": "Oldenburg lehnt höhere Grundsteuer ab",
            "seo_description": "Der Rat hat die Erhöhung der Grundsteuer abgelehnt."}
    assert search_metadata(row, copy) == copy
    assert not search_metadata(row, dict(copy, seo_title="Oldenburg erhöht die Grundsteuer"))
    assert not search_metadata(row, dict(copy, seo_description="Die Grundsteuer wird erhöht."))


def test_tentative_deadline_in_a_report_is_not_promised():
    row = {"outcome": "noted", "report_text": "Fertigstellung voraussichtlich im Sommer 2027."}
    copy = {"seo_title": "Oldenburg – Neubau am Stillen Weg",
            "seo_description": "Laut Bericht ist der Neubau voraussichtlich im Sommer 2027 fertig."}
    assert search_metadata(row, copy) == copy
    assert not search_metadata(row, dict(copy, seo_description="Im Sommer 2027 ist der Bau fertig."))
    assert not search_metadata(row, dict(copy, seo_title="Oldenburg lehnt den Neubau ab"))


def test_starting_a_plan_does_not_replace_the_existing_one():
    row = {"title": "Bebauungsplan 871 – Aufstellungsbeschluss", "outcome": "accepted",
           "official_text": "Die Aufstellung im Bereich des Plans 434 wird beschlossen."}
    copy = {"seo_title": "Oldenburg startet Planung für Bebauungsplan 871",
            "seo_description": "Der Bebauungsplan 871 ersetzt den Plan 434."}
    assert not search_metadata(row, copy)
