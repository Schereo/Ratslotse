"""Decisions from the agenda results of sessions without a protocol
(``council/agenda_results.py``) — real Ratsinfo titles from 2012."""
from council.agenda_results import decision_from_item


def test_result_leaves_the_title_and_carries_outcome_and_votes():
    d = decision_from_item("Ö 8.1", "Aufwandsspaltung für die Hüllsteder Straße Beschluss: ungeändert "
                                    "beschlossen Abstimmung: Ja: 11, Nein: 0, Enthaltung: 0, Befangen: 0",
                           "11/0858")
    assert (d["item_number"], d["title"], d["outcome"], d["vote"], d["no_votes"], d["abstentions"]) == (
        "8.1", "Aufwandsspaltung für die Hüllsteder Straße", "accepted", "unanimous", 0, 0)


def test_rejected_and_referred_back():
    assert decision_from_item("Ö 10", "Antrag Beschluss: abgelehnt Abstimmung: Ja: 3, Nein: 8")["outcome"] == "rejected"
    assert decision_from_item("Ö 6.3", "Übung Beschluss: an Fachausschuss (zurück-)verwiesen")["outcome"] == "postponed"


def test_procedural_items_and_items_without_result_stay_out():
    assert decision_from_item("Ö 2", "Genehmigung der Tagesordnung (öffentlicher Teil) Beschluss: ungeändert "
                                     "beschlossen") is None
    assert decision_from_item("Ö 11", "Antrag ohne Ergebnis") is None


def test_all_zero_votes_are_the_empty_form_not_a_unanimous_vote():
    d = decision_from_item("Ö 6", "Telemedizin in Oldenburg - Bericht Beschluss: zur Kenntnis genommen "
                                  "Abstimmung: Ja:\xa00, Nein:\xa00, Enthaltung:\xa00, Befangen:\xa00")
    assert (d["outcome"], d["vote"], d["no_votes"], d["abstentions"]) == ("noted", None, None, None)
