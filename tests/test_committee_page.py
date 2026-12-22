"""Who sits in a committee — statements about named people, so a wrong one is
expensive. The council information system keeps entries of the previous term;
``council/committee_rules.py`` says which ones, and only those may go."""
from __future__ import annotations

from app import committee_page
from council import committee_rules
from council.store_personen import PersonenMixin

SPORT = "Sportausschuss"
ECONOMY = "Ausschuss für Wirtschaftsförderung, Digitalisierung und internationale Zusammenarbeit"


def _row(name: str, role: str = "Ratsmitglied") -> dict:
    return {"name": name, "role": role, "voting": 1, "kpenr": 1, "faction": "SPD"}


def _others(n: int) -> list[dict]:
    return [_row(f"Person {i}") for i in range(n)]


def test_left_over_member_goes_only_while_there_is_one_too_many():
    size = committee_rules.composition_for(SPORT).council_seats
    names = {r["name"] for r in committee_page._seated(SPORT, [*_others(size), _row("Bernhard Ellberg")])}
    assert len(names) == size and "Bernhard Ellberg" not in names
    # Elected into the committee later on: the count fits, everybody stays.
    names = {r["name"] for r in committee_page._seated(SPORT, [*_others(size - 1), _row("Bernhard Ellberg")])}
    assert "Bernhard Ellberg" in names


def test_two_chairs_leave_the_current_one_or_none():
    rows = [_row("Bernhard Ellberg", "Vorsitz"), _row("Eberhard Peusch", "Vorsitz"), _row("C", "Stellv. Vorsitz")]
    office = {r["name"]: r["office"] for r in committee_page._seated(ECONOMY, rows)}
    assert office == {"Bernhard Ellberg": None, "Eberhard Peusch": "chair", "C": "deputy"}
    # Two chairs nobody has explained: better none than a wrong one.
    rows = [_row("A", "Vorsitz"), _row("B", "Vorsitz")]
    assert [r["office"] for r in committee_page._seated("Kulturausschuss", rows)] == [None, None]


def test_person_page_closes_what_the_term_left_open():
    m = {"committee": ECONOMY, "role": "Vorsitz", "valid_from": "2021-11-01", "valid_until": None}
    now, before = PersonenMixin._without_left_over("Bernhard Ellberg", [m])
    assert (now["role"], now["valid_from"], now["valid_until"]) == ("Ausschussmitglied", "2026-11-01", None)
    assert (before["role"], before["valid_until"]) == ("Vorsitz", "2026-10-31")
    assert PersonenMixin._without_left_over("Eberhard Peusch", [m]) == [m]
