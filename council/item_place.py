"""What belongs to a person stays with its agenda item when an agenda is
renumbered: topic matches, own notes, shared notes.

All of them hang on „ksinr + number". A motion added on the day of the session
moves everything below it by one, and nobody matches a session again that is
over. On 24.12.2026 23 of 783 matches on prod sat on the wrong item; „Es ist
entschieden" would have reported the result of that one.

The texts of an item move inside ``CouncilStore.save_session``. These rows lie
in the other database, so each remembers title and template of its item, and
``follow_items`` holds them against today's agenda. It runs wherever a job has
read agendas again; a second run finds nothing.
"""
from __future__ import annotations

from collections.abc import Iterable, Mapping
from typing import Any

from .course import renumbered, strip_result

#: Behind the number of a note whose item is gone while the number belongs to
#: another one. No page asks for such a key; „Meine Notizen" still lists it.
GONE = " (entfallen)"


def identities(items: Iterable[Mapping[str, Any]]) -> dict[str, dict]:
    """number → what makes the item recognisable under another number."""
    return {i["item_number"]: {"title": strip_result(i["title"]), "template_number": i["template_number"] or ""}
            for i in items if i["item_number"]}


def place_of(number: str, title: str, template_number: str, agenda: dict[str, dict]) -> str | None:
    """Where this item stands in ``agenda`` — ``None`` if it is not there."""
    return renumbered({number: {"title": strip_result(title), "template_number": template_number}}, agenda)[number]


class _Agendas:
    """Today's agendas, each read once."""

    def __init__(self, council: Any):
        self._council = council
        self._read: dict[int, dict[str, dict]] = {}

    def __call__(self, ksinr: int) -> dict[str, dict]:
        if ksinr not in self._read:
            self._read[ksinr] = identities(self._council.agenda_items(ksinr))
        return self._read[ksinr]


def follow_items(accounts: Any, council: Any) -> dict[str, int]:
    """Move matches and notes to where their item stands today.

    ``accounts``: ``kern.store.Store``, ``council``: ``CouncilStore``."""
    agendas = _Agendas(council)
    count = {**_matches(accounts, agendas), "notes": _notes(accounts, agendas)}
    if any(count.values()):
        print(f"Themen-Treffer: {count['moved']} umgezogen, {count['dropped']} entfernt; "
              f"Notizen: {count['notes']} umgezogen")
    return count


def _matches(accounts: Any, agendas: _Agendas) -> dict[str, int]:
    """A match whose number now belongs to another item goes; one whose item
    is gone keeps its number."""
    count = {"moved": 0, "dropped": 0}
    old, new = [], []
    for row in accounts.agenda_match_rows():
        if not row["title"]:
            continue
        agenda = agendas(row["ksinr"])
        number = place_of(row["item_number"], row["title"], row["template_number"], agenda)
        if number is None:
            if row["item_number"] in agenda:
                old.append(row)
                count["dropped"] += 1
            continue
        fresh = {**row, "item_number": number, **agenda[number]}
        if fresh != row:
            old.append(row)
            new.append(fresh)
            count["moved"] += number != row["item_number"]
    if old:
        accounts.replace_match_rows(old, new)
    return count


def follow_notes(accounts: Any, council: Any, ksinr: int) -> int:
    """The same for the notes of one session, before somebody reads or writes
    one: between reading an agenda again and ``follow_items`` a job may take
    minutes, and the page already shows the new numbers."""
    return _notes(accounts, _Agendas(council), ksinr)


def _notes(accounts: Any, agendas: _Agendas, ksinr: int | None = None) -> int:
    """A note is somebody's text: it moves or stays, it is never dropped."""
    changes = []
    moved = 0
    for row in accounts.item_note_rows(ksinr):
        session, _, number = row["target_key"].partition("|")
        number = number.removesuffix(GONE)
        agenda = agendas(int(session))
        if row["title"]:
            place = place_of(number, row["title"], row["template_number"], agenda)
        else:  # written before 12/2026: today's item is the best there is
            place = number if number in agenda else None
        if place is not None:
            fresh = {"target_key": f"{session}|{place}", **agenda[place]}
        else:
            fresh = {"target_key": f"{session}|{number}{GONE if row['title'] and number in agenda else ''}"}
        if any(row[k] != v for k, v in fresh.items()):
            changes.append({**row, **fresh})
            moved += fresh["target_key"] != row["target_key"]
    if changes:
        accounts.move_item_notes(changes)
    return moved
