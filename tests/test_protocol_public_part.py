"""Only the public part of the minutes is read (council/protocols.py::public_part)."""
from __future__ import annotations

from council.protocols import page_offsets, public_part

AGENDA = "Tagesordnung\nÖffentlicher Teil\n1 Eröffnung\nNichtöffentlicher Teil\n7 gesperrte Information\n"
OPEN = "Öffentlicher Teil\nzu 1 Eröffnung\nDer Vorsitzende eröffnet die Sitzung.\n"
CLOSED = "Nichtöffentlicher Teil\nzu 7 Beispielpunkt\nHierüber wurde nichtöffentlich beraten.\n"


def test_the_closed_part_goes_and_the_agenda_list_stays():
    text = AGENDA + OPEN + CLOSED
    offsets = [0, len(AGENDA), len(text) - 10]
    assert public_part(text, offsets) == (AGENDA + OPEN, [0, len(AGENDA), len(AGENDA + OPEN)])


def test_a_public_part_after_the_closed_one_is_kept():
    pages = [CLOSED, OPEN]
    text = "\n".join(pages)
    cut, offsets = public_part(text, page_offsets(pages))
    assert (cut, offsets) == (OPEN, [0, 0])


def test_minutes_without_a_closed_part_stay_as_they_are():
    text = AGENDA + OPEN + "Nichtöffentlicher Teil\ngesperrter Bereich\n"
    assert public_part(text, [0, 5]) == (text, [0, 5])


def test_every_closed_part_goes_even_with_a_page_header_before_its_first_item():
    header = "Nichtöffentlicher Teil\nSeite 7 von 9\nzu N 8 Beispielpunkt\nVertraulich.\n"
    assert public_part(CLOSED + OPEN + header, [0])[0] == OPEN
