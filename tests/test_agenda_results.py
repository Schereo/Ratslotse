"""Decisions from the agenda results of sessions without a protocol
(``council/agenda_results.py``) — real Ratsinfo titles from 2012."""
from council.agenda_results import decision_from_item, missing_decisions
from council.store import CouncilStore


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


def _items():
    def item(number, title, tn="", kvonr=None, public=1):
        return {"item_number": number, "title": title, "template_number": tn, "kvonr": kvonr, "is_public": public}
    return [
        item("Ö 3", "Genehmigung der Protokolle Nr. 03/13 und 04/13 Beschluss: ungeändert beschlossen"),
        item("Ö 8", "Haushalt Beschluss: geändert beschlossen"),   # a heading above 8.1 and 8.2
        item("Ö 8.1", "Stellenplan 2017 Beschluss: ungeändert beschlossen Abstimmung: Ja: 40, Nein: 3", "16/0900", 11),
        item("Ö 8.2", "Haushaltssatzung Beschluss: geändert beschlossen", "16/0901", 12),
        item("Ö 9", "Baumschutz Beschluss: zurückgestellt/abgesetzt"),
        item("Ö 10", "Radweg Beschluss: abgelehnt"),
        item("Ö 11", "Bericht ohne Ergebnis"),
        item("N 2", "Grundstück Beschluss: ungeändert beschlossen", public=0),
    ]


def test_missing_decisions_are_the_printed_results_the_minutes_left_out():
    """Covered by number, by title or by Vorlage: the minutes number some items differently."""
    stored = [{"item_number": "Ö 10", "title": "Radweg", "kvonr": None},
              {"item_number": "8.9", "title": "Haushaltssatzung und Haushaltsplan", "kvonr": 12}]
    assert [(d["item_number"], d["outcome"]) for d in missing_decisions(_items(), stored)] == [
        ("8.1", "accepted"), ("9", "postponed")]


def test_a_neighbour_with_the_same_beginning_covers_only_its_own_item():
    """ASUK, 12.11.2020: 33 items "Leitantrag … Punkt 7.1/7.2/…", some without a decision."""
    head = "Leitantrag Fridays for Future – Ergebnisse aus dem Workshop - Punkt "
    items = [{"item_number": f"Ö 7.{n}", "title": f"{head}7.{n} Beschluss: zurückgestellt/abgesetzt",
              "template_number": "20/0755", "kvonr": 7, "is_public": 1} for n in (1, 2, 3, 4)]
    stored = [{"item_number": "7.1", "title": f"{head}7.1", "kvonr": 7},
              {"item_number": "7.2/7.3", "title": f"{head}7.2 und 7.3", "kvonr": 7}]
    assert [d["item_number"] for d in missing_decisions(items, stored)] == ["7.4"]


def test_added_decisions_take_their_place_and_leave_the_others_alone(tmp_path):
    store = CouncilStore(tmp_path / "c.sqlite")
    for pos, (kind, number) in enumerate([("decision", "8.2"), ("subvote", None), ("decision", "10")]):
        store._insert_decision(5, pos, kind, None, number, f"T {number}", "Wortlaut", "accepted", None, None, None,
                               [], None, None, None)
    assert store.add_missing_decisions(5, missing_decisions(_items(), store.items_and_decisions(5)[1])) == 2
    rows = [tuple(r) for r in store._conn.execute(
        "SELECT position, kind, item_number, official_text FROM council_decisions WHERE ksinr = 5 ORDER BY position")]
    assert rows == [(0, "decision", "8.1", None), (1, "decision", "8.2", "Wortlaut"), (2, "subvote", None, "Wortlaut"),
                    (3, "decision", "9", None), (4, "decision", "10", "Wortlaut")]
    assert missing_decisions(_items(), store.items_and_decisions(5)[1]) == []
    store.close()
