"""Who holds the floor (``council/live_floor.py``).

A wrong name puts words into somebody's mouth, and nobody notices during the
session. The lines are the chair's own from 2026; residents have made-up names.
"""
from __future__ import annotations

import pytest

from council.live_floor import ChairFloor, Person

PEOPLE = [
    Person("Kurt Bernhardt", "Bündnis 90/Die Grünen", "Herr", chair=True),
    Person("Lidia Bernhardt", "AfD", "Frau"),
    Person("Nicolai Beerheide", "Bündnis 90/Die Grünen", "Herr"),
    Person("Christoph Baak", "OBM", "Herr"),
    Person("Dara Bako", "Bündnis 90/Die Grünen", "Herr"),
    Person("Holger Wilkens", "Zukunft Oldenburg", "Herr"),
    Person("Ralf Butzin", "Zukunft Oldenburg", "Herr"),
    Person("Dr. Holger Onken", "BSW", "Herr"),
    Person("Dr. Gero Büsselmann", "FDP", "Herr"),
    Person("Andreas Paul", "AfD", "Herr"),
    Person("Felix Wolf", "AfD", "Herr"),
    Person("Niklas Howad", "CDU", "Herr"),
    Person("Olaf Klaukien", "CDU", "Herr"),
    Person("Daniel Schilling", "Volt", "Herr"),
    Person("Paul Behrens", "SPD", "Herr"),
    Person("Bernhard Ellberg", "SPD", "Herr"),
    Person("Steven Haseloh", "Die Linke", "Herr"),
    Person("Lena Nzume", "Bündnis 90/Die Grünen", "Frau"),
    Person("Heike Boldt", "Die Linke", "Frau"),
    Person("Ingrid Kruse", "Bündnis 90/Die Grünen", "Frau"),
    Person("Barbara Woltmann", "CDU", "Frau"),
    Person("Petra Averbeck", "CDU", "Frau"),
    Person("Ruth Regina Drügemöller", "Bündnis 90/Die Grünen", "Frau"),
    Person("Dr. Julia Figura", "Verwaltung", "Frau", "Erste Stadträtin"),
    Person("Jascha Rohr", "Verwaltung", "Herr", "Oberbürgermeister"),
]


def _floor(*segments: tuple[float, str]) -> ChairFloor:
    floor = ChairFloor(PEOPLE)
    floor.feed(list(segments))
    return floor


@pytest.mark.parametrize(("line", "speaker"), [
    ("Besten Dank, Herr Butzin. Jetzt ist Herr Onken dran. Bitte schön, Herr Onken.", "Dr. Holger Onken"),
    # Two or three names in one breath: the first one called speaks.
    ("Frau Boldt, bitte, und danach Herr Paul.", "Heike Boldt"),
    ("Herr Büsselmann, Herr Paul, jetzt wäre Herr Wilkens dran zunächst mal und dann Herr Dr. Büsselmann.",
     "Holger Wilkens"),
    ("Dann hätte sich Herr Butzin noch gemeldet. Bitteschön.", "Ralf Butzin"),
    ("Herr Oberbürgermeister, bitte schön.", "Jascha Rohr"),
    ("Frau Dr. Figura, unsere Stadtkämmerin, bitte schön.", "Dr. Julia Figura"),
    # As the recognition writes them: Baak and Howad.
    ("Jetzt wäre Herr Barg dran.", "Christoph Baak"),
    ("Jetzt wäre Herr Hover dran, bitteschön.", "Niklas Howad"),
    # Same surname: "Herr"/"Frau" decides, and the chair never calls himself.
    ("Jetzt aber Frau Bernhardt und anschließend Herr Butzin.", "Lidia Bernhardt"),
    ("Bitte schön, Herr Bernhardt.", None),
    # A guest who shares a surname with a member of the other gender.
    ("Bitte schön, Frau Onken.", None),
    # Residents stay unnamed, even if the name sounds like a member's.
    ("Achso, Herr Ellberg, bitte schön, stellen Sie Ihre drei Fragen.", None),
    # Not calls at all.
    ("Herr Behrens hatte sich noch gemeldet, aber der Antrag ist jetzt sozusagen zurückgezogen.", None),
])
def test_calls(line, speaker):
    assert _floor((10.0, line)).current.speaker == speaker


def test_a_speech_keeps_its_name_until_the_chair_ends_it():
    floor = _floor(
        (100.0, "Jetzt wäre Herr Klaukien dran und anschließend Frau Kruse. Bitte schön, Herr Klaukien."),
        (110.0, "Vielen Dank, Herr Vorsitzender. Liebe Kolleginnen und Kollegen."),
        (115.0, "Also ihr könnt jetzt den Wortbeitrag von Herrn Schilling 1 zu 1 unterschreiben."),
        (160.0, "Herr Ellberg hat sich ja schon gemeldet aus der Einwohnerfragestunde, das war gut so."),
        (200.0, "Die Zeit ist um, Herr Klaukien, bitte."),
    )
    assert floor.current.speaker == "Olaf Klaukien"
    floor.feed([(220.0, "Besten Dank. Dann können wir jetzt zur Abstimmung kommen.")])
    assert floor.current.speaker is None


def test_one_segment_can_hold_two_speeches():
    floor = _floor((100.0, "Jetzt wäre Herr Wolf dran."))
    text = "Das kostet 3 Euro je Stunde. Ja, besten Dank, Herr Wolf. Jetzt wäre Frau Woltmann dran."
    passage = floor.feed([(200.0, text)])[0]
    assert passage.turn_at(0).speaker == "Felix Wolf"
    assert passage.turn_at(text.index("Jetzt")).speaker == "Barbara Woltmann"


def test_an_unheard_call_falls_back_to_who_was_announced():
    floor = _floor(
        (100.0, "Jetzt hat sich Herr Ellberg gemeldet. Bitte schön, Herr Ellberg."),
        (107.0, "Danach kommt Frau Nzume."),
        (240.0, "Vielen Dank."),
        (242.0, "Tumme bitte. Und danach wäre dann Frau Boldt dran."),
    )
    assert floor.current.speaker == "Lena Nzume"


def test_thanks_name_an_unnamed_speech_and_split_a_missed_change():
    floor = _floor(
        (10.0, "Frau Vorsitzende, bitte schön. Und Frau Drügemöller."),
        (20.0, "Sehr geehrter Herr Ratsvorsitzender, der Beitrag steigt auf 4 Euro."),
    )
    passage = floor.feed([(60.0, "Das sind 20 Prozent mehr.")])[0]
    assert passage.turn_at().speaker is None
    floor.feed([(190.0, "Ja, besten Dank Frau Averbeck. Jetzt wäre Frau Drügemöller dran.")])
    assert passage.turn_at().speaker == "Petra Averbeck"

    floor = _floor((100.0, "Besten Dank. Jetzt ist Frau Kruse dran."), (260.0, "Vielen Dank."))
    late = floor.feed([(300.0, "Unsere Unterkünfte sind nicht sicher.")])[0]
    floor.feed([(400.0, "Ja, besten Dank, Herr Haseloh.")])
    assert floor.at(150.0).speaker == "Ingrid Kruse"
    assert late.turn_at().speaker == "Steven Haseloh"


def test_contradicting_signs_leave_no_name():
    floor = _floor((100.0, "Bitte schön, Herr Howad."), (110.0, "Ja, Herr Ratsvorsitzender, ich fange an."))
    passage = floor.feed([(150.0, "Es geht um 14 Ausschüsse.")])[0]
    floor.feed([(260.0, "Besten Dank, Herr Rohr. Herr Ellberg hat sich gemeldet. Bitte schön.")])
    assert passage.turn_at().speaker is None
    assert floor.current.speaker == "Bernhard Ellberg"


def test_a_resident_with_a_council_surname_stays_unnamed():
    """Made-up residents: the surname alone would have named the council member."""
    speech = [(130.0 + 4 * i, "Und noch ein Satz aus der Frage.") for i in range(10)]
    floor = _floor((100, "Gut, dann haben wir jetzt aber die nächste Einwohnerfrage."),
                   (103, "Und zwar von Herrn Baak."), (106, "Bitte schön, Herr Baak."),
                   (110, "Sehr geehrter Herr Vorsitzender, ich wohne in Kreyenbrück."), *speech,
                   (172, "Besten Dank, Herr Baak."))
    assert {t.speaker for t in floor.turns} == {None}
    # The hour is over: the same call means the council member again.
    floor = _floor((100, "Das war die letzte Einwohnerfrage."), (103, "Dann schließe ich die Einwohnerfragestunde."),
                   (110, "Jetzt wäre Herr Baak dran."))
    assert floor.current.speaker == "Christoph Baak"


def _by_name(name: str) -> Person:
    return next(p for p in PEOPLE if p.name == name)


def test_a_name_set_by_hand_counts_for_the_whole_speech_and_ends_with_it():
    floor = _floor((100.0, "Jetzt wäre Herr Barg dran."))
    passage = floor.feed([(130.0, "Das kostet 3 Euro je Stunde.")])[0]
    assert passage.turn_at().speaker == "Christoph Baak"
    floor.set_by_hand(150.0, "member", _by_name("Dara Bako"))
    assert passage.turn_at().speaker == "Dara Bako"
    # Thanks under another name do not take it back; the next call counts again.
    floor.feed([(300.0, "Besten Dank, Herr Baak. Jetzt ist Frau Kruse dran.")])
    assert passage.turn_at().speaker == "Dara Bako"
    assert floor.current.speaker == "Ingrid Kruse"


def test_a_missed_change_set_by_hand_leaves_the_speech_before_alone():
    floor = _floor((100.0, "Besten Dank. Jetzt ist Frau Kruse dran."), (260.0, "Vielen Dank."))
    floor.feed([(300.0, "Unsere Unterkünfte sind nicht sicher.")])
    floor.set_by_hand(310.0, "member", _by_name("Steven Haseloh"))
    assert floor.at(150.0).speaker == "Ingrid Kruse"
    assert floor.at(300.0).speaker == "Steven Haseloh"
    # Set for a moment the chair has already moved on from: nothing changes.
    floor.feed([(400.0, "Besten Dank. Jetzt wäre Herr Wolf dran.")])
    floor.set_by_hand(399.0, "chair")
    assert floor.current.speaker == "Felix Wolf"
