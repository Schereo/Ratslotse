"""Topic matches stay with their item when an agenda is renumbered.

``council_agenda_matches`` says „Ö 7.1 belongs to your topic". A motion added on
the day of the session moves everything below it by one, and nobody matches a
session again that is over. On 24.12.2026 25 of 783 matches on prod sat on the
wrong item; „Es ist entschieden" would have reported the result of that one.

The texts of an item move inside ``CouncilStore.save_session``. The matches lie
in the other database, so each row remembers title and template of its item,
and ``follow_items`` holds them against today's agenda. It runs wherever a job
has read agendas again; a second run finds nothing.
"""
from __future__ import annotations

from collections import defaultdict
from collections.abc import Iterable, Mapping
from typing import Any

from .course import renumbered, strip_result


def identities(items: Iterable[Mapping[str, Any]]) -> dict[str, dict]:
    """number → what makes the item recognisable under another number."""
    return {i["item_number"]: {"title": strip_result(i["title"]), "template_number": i["template_number"] or ""}
            for i in items if i["item_number"]}


def follow_items(accounts: Any, council: Any) -> dict[str, int]:
    """Move every match to where its item stands today. A match whose number
    now belongs to another item goes; one whose item is gone keeps its number.

    ``accounts``: ``kern.store.Store``, ``council``: ``CouncilStore``."""
    count = {"moved": 0, "dropped": 0}
    groups: dict[tuple[int, int], list[dict]] = defaultdict(list)
    for row in accounts.agenda_match_rows():
        if row["title"]:
            groups[row["ksinr"], row["owner_id"]].append(row)
    today: dict[int, dict[str, dict]] = {}
    old, new = [], []
    for (ksinr, _), rows in groups.items():
        if ksinr not in today:
            today[ksinr] = identities(council.agenda_items(ksinr))
        agenda = today[ksinr]
        where = renumbered(identities(rows), agenda)
        for row in rows:
            number = where[row["item_number"]]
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
    if any(count.values()):
        print(f"Themen-Treffer: {count['moved']} umgezogen, {count['dropped']} entfernt")
    return count
