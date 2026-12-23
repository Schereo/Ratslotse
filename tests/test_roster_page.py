"""The page "Personen" quotes people. What must not break silently: who is
quoted, and that a quote is a whole thought (``app/roster_page.py``)."""
from __future__ import annotations

import re

from app import roster_page as rp


def test_a_quote_is_the_sentence_that_names_the_topic():
    text = ("Er dankt für den Bericht. Rund ca. 30 Mio. Euro koste das Stadion, z. B. wegen der Tribüne. "
            "Das sei zu viel.")
    assert rp.saying(text, re.compile("Stadion")) == (
        "Rund ca. 30 Mio. Euro koste das Stadion, z. B. wegen der Tribüne.")
    assert rp.saying(text, re.compile("Radweg")) is None


def test_a_sentence_that_is_too_long_is_cut_at_a_word_or_left_out():
    long = "Das Stadion " + "koste sehr viel Geld und " * 20 + "sei zu teuer."
    cut = rp.saying(long, re.compile("Stadion"))
    assert cut and cut.endswith(" …") and len(cut) <= rp.SENTENCE_MAX + 2 and not cut.endswith("un …")
    # The topic only turns up after the cut: then the quote would not name it.
    assert rp.saying("Er " + "meint und " * 40 + "nennt das Stadion.", re.compile("Stadion")) is None


def test_the_first_quotes_come_from_different_parties():
    said = [{"slug": s, "text": "", "date": "2026-06-01", "committee": "Rat", "ksinr": 1, "decision_id": None,
             "title": ""} for s in ("a", "b", "c", "d", "e")]
    party = {"a": "SPD", "b": "SPD", "c": "SPD", "d": "Grüne", "e": "CDU"}
    assert rp.lead(said, party) == ["a", "d", "e"]


def test_plates_tell_namesakes_apart():
    plate = rp.plates(["Kurt Bernhardt", "Dr. Lidia Bernhardt", "Susanne Menge"])
    assert plate == {"Kurt Bernhardt": "K. Bernhardt", "Dr. Lidia Bernhardt": "L. Bernhardt", "Susanne Menge": "Menge"}
