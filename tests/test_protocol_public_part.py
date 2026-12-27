"""Only the public part of the minutes is read (council/protocols.py::public_part)."""
from __future__ import annotations

import pytest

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


@pytest.mark.parametrize("item", ["zu 8 Beispielpunkt", "zu N 8 Beispielpunkt", "Zu\n8 Beispielpunkt",
                                  "zu\u00a08 Beispielpunkt", "Seite 7 von 9\nTOP 8 Beispielpunkt"])
def test_every_closed_part_goes_however_its_first_item_is_set(item):
    assert public_part(CLOSED + OPEN + f"Nichtöffentlicher Teil\n{item}\nVertraulich.\n", [0])[0] == OPEN


@pytest.mark.parametrize("closed", ["II. Nichtöffentlicher Teil\nzu 8 Punkt\n", "Nichto\u0308ffentlicher Teil\nzu 8 Punkt\n",
                                    "\u00a0Nichtöffentlicher\u00a0Teil\nzu 8 Punkt\n"])
def test_the_closed_part_goes_however_its_heading_is_set(closed):
    assert public_part(OPEN + closed, [0])[0] == OPEN
