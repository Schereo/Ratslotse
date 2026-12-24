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


def test_a_quote_says_for_whom_it_was_said():
    assert rp.seat_then("CDU", "Oldenburgs Bürgerliche Mitte") == "CDU"
    assert rp.seat_then("Fraktion DIE LINKE.", "BSW") == "Linke"
    # The same party under another name, or in a group with others.
    assert rp.seat_then("Bündnis 90/Die Grünen", "Grüne") is None
    assert rp.seat_then("DIE LINKE.", "Linke") is None
    assert rp.seat_then("FDP/Volt", "Volt") is None
    assert rp.seat_then("Beschäftigtenvertreter", "Linke") == "für die Beschäftigten"
    assert rp.seat_then(None, "SPD") is None


def test_plates_tell_namesakes_apart():
    plate = rp.plates(["Kurt Bernhardt", "Dr. Lidia Bernhardt", "Susanne Menge"])
    assert plate == {"Kurt Bernhardt": "K. Bernhardt", "Dr. Lidia Bernhardt": "L. Bernhardt", "Susanne Menge": "Menge"}
