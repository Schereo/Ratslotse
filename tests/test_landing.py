"""The start page must not state a proposal as the result (council/landing.py)."""
from council import landing
from council.store import CouncilStore

ITEM = {"short_title": "Beratende Mitglieder in Ausschüssen"}
PLAIN = "Fünf beratende Mitglieder in sieben Fachausschüssen"


def test_headline_of_the_proposal_only_where_it_passed_as_written(tmp_path):
    """The plain headline is written before the vote. Rat, 02.11.2026: it said
    five members, the council had decided on four."""
    store = CouncilStore(tmp_path / "council.sqlite")

    def title(outcome, text="", live=None):
        decision = None if live else {"id": 1, "ksinr": 1, "item_number": "Ö 9", "outcome": outcome,
                                      "official_text": text}
        return landing._headline(store, ITEM, PLAIN, outcome=outcome, decision=decision, live=live, label=None)

    try:
        assert title("accepted", "Der Rat beschließt die Benennung.") == PLAIN
        assert title("accepted", "Der Rat beschließt die Vorlage in geänderter Fassung.") == ITEM["short_title"]
        assert title("rejected") == ITEM["short_title"]
        assert title("postponed") == ITEM["short_title"]
        assert title("accepted", live={"quote": "mit der geänderten Fassung einstimmig"}) == ITEM["short_title"]
    finally:
        store.close()
