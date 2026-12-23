"""Which side the counted "Gegenstimmen" of a rejected motion were on.

For an accepted motion the word is plain: these people voted against it. For
a rejected one the minutes use it both ways — "mehrheitlich mit 38
Gegenstimmen abgelehnt" counts the majority that voted the motion down,
"mehrheitlich bei 4 Gegenstimmen abgelehnt" the few who wanted it. Showing the
wrong one turns the vote upside down, so this answers only when the wording or
the number of people present settles it, and ``None`` otherwise.
"""
from __future__ import annotations

import re
from collections.abc import Iterable, Mapping
from typing import Any, Literal

from council.session_highlight import NUMBER_WORDS

Side = Literal["for", "against"]

#: How far the count has to be from a tie. The attendance list names everyone
#: who was there at some point, not who was in the room for this vote.
MARGIN = 2

#: No committee has fewer voting seats. Their attendance lists also name
#: advisory members and stand-ins with a party (up to 32 people for eleven
#: votes), so there the list only sets the upper end.
COMMITTEE_VOTES = 10

#: "8 Nein-Stimmen", "Nein: 10" — then the number is spelled out as against.
_NO = re.compile(r"\bnein\s*(?:-\s*stimm|stimm|:)", re.I)
#: "2 Ja-Stimmen und 9 Gegenstimmen": both sides named, so is ours.
_YES = re.compile(r"\bja\s*(?:-\s*stimm|stimm|:)|\bstimmen dafür", re.I)
#: "bei sechs Enthaltungen", "und 1 Enthaltung"
_ABSTAINED = re.compile(r"(\w+)\s+enthaltung", re.I)
#: Elections need a majority of all members; more yes than no is not enough.
_ELECTION = re.compile(r"\bgewählt|\babgewählt|\bwahl\b", re.I)


def voters(attendance: Iterable[Mapping[str, Any]], committee: str | None) -> tuple[int, int]:
    """How many of those present could vote: at least, at most.

    Members without a party are either independents or people who only advise
    (parents, churches, associations) — the list does not say which."""
    with_party = without = 0
    for a in attendance:
        if (a.get("role") or "member") not in ("member", "chair"):
            continue
        party = (a.get("party") or "").strip()
        if party == "Verwaltung":
            continue
        if party:
            with_party += 1
        else:
            without += 1
    most = with_party + without
    least = with_party if (committee or "").strip() == "Rat" else min(with_party, COMMITTEE_VOTES)
    return least, most


def _abstained(decision: Mapping[str, Any]) -> int | None:
    """The abstentions, also where only the wording names them. ``None``: it
    mentions some but not how many."""
    counted = decision.get("abstentions")
    raw = (decision.get("raw_result") or "").lower()
    if counted is not None or "enthalt" not in raw:
        return counted or 0
    m = _ABSTAINED.search(raw)
    if not m:
        return None
    return int(m[1]) if m[1].isdecimal() else NUMBER_WORDS.get(m[1])


def dissent_side(decision: Mapping[str, Any], attendance: Iterable[Mapping[str, Any]]) -> Side | None:
    """``against``: the counted votes were against the motion (the majority);
    ``for``: they were the outvoted minority that wanted it."""
    n = decision.get("no_votes") or 0
    if decision.get("outcome") != "rejected" or n <= 0:
        return None
    raw = decision.get("raw_result") or ""
    if _ELECTION.search(raw):
        return None
    if _NO.search(raw) or _YES.search(raw):
        return "against"
    least, most = voters(attendance, decision.get("committee"))
    if n >= most:
        return None  # nobody left on the other side: the list is incomplete
    abstained = _abstained(decision)
    if n > most - n - (abstained or 0) + MARGIN:
        return "against"
    if abstained is not None and n < least - n - abstained - MARGIN:
        return "for"
    return None


def outvoted(decision: Mapping[str, Any], attendance: Iterable[Mapping[str, Any]]) -> int:
    """How many the majority outvoted — the measure of how contested it was.

    Usually the counted Gegenstimmen; where those *are* the majority, whoever
    is left: 41 against and 3 for is not a close call."""
    attendance = list(attendance)
    n = int(decision.get("no_votes") or 0)
    if dissent_side(decision, attendance) != "against":
        return n
    least, _ = voters(attendance, decision.get("committee"))
    return max(0, min(n, least - n - (_abstained(decision) or 0)))


def counted(decision: Mapping[str, Any]) -> str:
    """"5 dagegen" — on a rejected motion the minutes' own "5 Gegenstimmen",
    because there it can be the side that wanted it."""
    n = decision.get("no_votes") or 0
    if decision.get("outcome") != "rejected":
        return f"{n} dagegen"
    return "1 Gegenstimme" if n == 1 else f"{n} Gegenstimmen"
