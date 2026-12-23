"""The documents of an agenda item in the prompt of "Frag den Rat": contact
data stays out on both ways in (whole text, chosen places), and a budget of
millions of characters does not blow up the prompt."""
from __future__ import annotations

import pytest

from council import embeddings, item_documents

CONTACT = "Ansprechpartnerin Erika Mustermann, Tel. 0441 235-1234, E-Mail erika.mustermann@example.org"


class Store:
    def __init__(self, texts: dict[int, str]):
        self.texts = texts

    def item_documents(self, ksinr: int, item_number: str) -> list[dict]:
        return [{"document_id": i, "label": f"Unterlage {i}", "url": f"https://example.org/{i}",
                 "doc_type": "template" if i == 1 else "attachment"} for i in self.texts]

    def document_texts(self, ids: list[int]) -> dict[int, str]:
        return self.texts

    def document_profiles(self, ids: list[int]) -> dict[int, dict]:
        # A page every 1,000 characters.
        return {i: {"page_offsets": list(range(0, len(t), 1_000))} for i, t in self.texts.items()}


@pytest.fixture(autouse=True)
def no_model(monkeypatch: pytest.MonkeyPatch) -> None:
    def broken(_texts: list[str]) -> None:
        raise RuntimeError("no model")
    monkeypatch.setattr(embeddings, "embed", broken)


@pytest.mark.parametrize("filler", [0, 6_000], ids=["whole", "chosen places"])
def test_contact_data_is_masked(filler: int) -> None:
    long = "Die Turnhalle wird saniert.\n" * filler + f"Kosten der Turnhalle: 12.000 Euro. {CONTACT}\n"
    docs = item_documents.for_item(Store({1: "Beschlussvorschlag: Die Halle wird saniert. " + CONTACT, 2: long}),
                                   1, "Ö 1", "Was kosten die Arbeiten?", "Kosten Euro")
    block = item_documents.prompt_block(docs)
    assert "12.000 Euro" in block
    assert "erika.mustermann" not in block
    assert "235-1234" not in block


def test_a_cut_through_an_address_leaves_nothing() -> None:
    """The beginning, a place and a page end somewhere; wherever that is, no
    half of the address may stand on either side."""
    for start in [*range(640, 710, 6), *range(930, 1_000, 6), *range(1_540, 1_610, 6)]:
        for length in (6_000, 34_000):   # in full with page borders, and in places
            text = ("Halle " * 400)[:start] + CONTACT + " Halle" * (length // 6)
            block = item_documents.prompt_block(
                item_documents.for_item(Store({1: "Die Halle wird saniert, sagt die Vorlage.", 2: text}), 1, "Ö 1", "Halle?"))
            for rest in ("mustermann@", "erika.m", "@exam", "ample.org", "0441", "235-", "-1234"):
                assert rest not in block, (start, length, rest)


def test_the_prompt_stays_within_its_size_without_the_model() -> None:
    docs = item_documents.for_item(
        Store({i: f"Teilhaushalt {i}: Ansatz und Erläuterung.\n" * 20_000 for i in range(1, 30)}), 1, "Ö 1", "Ansatz?")
    assert [d["nr"] for d in docs] == list(range(1, item_documents.DOCUMENTS_MAX + 1))
    assert sum(len(d["text"]) for d in docs) < item_documents.TOTAL_CHARS * 1.1
