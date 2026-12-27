"""Which side the counted Gegenstimmen of a rejected motion were on.

Wordings and head counts are from real minutes. Getting it wrong turns a vote
upside down on the decision page, and nothing else would notice."""
import pytest

from council import dissent


def _present(n: int, without_party: int = 0) -> list[dict]:
    return ([{"party": "SPD", "role": "member"}] * n + [{"party": None, "role": "member"}] * without_party
            + [{"party": "Verwaltung", "role": "administration"}] * 9)


@pytest.mark.parametrize("committee, present, no_votes, abstentions, raw, side", [
    # The council counted those who voted it down (02.11.2026, 16.12.2024).
    ("Rat", 51, 38, None, "mehrheitlich mit 38 Gegenstimmen abgelehnt", "against"),
    ("Rat", 41, 27, None, "mehrheitlich mit 27 Gegenstimmen abgelehnt", "against"),
    # … and the few who wanted it.
    ("Rat", 50, 6, None, "- mehrheitlich bei 6 Gegenstimmen –", "for"),
    ("Rat", 48, 10, None, "- mehrheitlich bei sechs Enthaltungen und zehn Gegenstimmen -", "for"),
    # A tie, or close to one: open.
    ("Rat", 50, 25, None, "- mehrheitlich bei 25 Gegenstimmen -", None),
    ("Rat", 50, 14, None, "- mehrheitlich bei 14 Gegenstimmen und 22 Enthaltungen -", None),
    # Committees: 19 names on the list, eleven votes. The wording settles it …
    ("Ausschuss für Stadtgrün, Umwelt und Klima", 19, 8, None,
     "mehrheitlich bei 3 Ja-Stimmen und 8 Nein-Stimmen abgelehnt", "against"),
    ("Verkehrsausschuss", 21, 4, 3, "- 4 Ja-Stimmen zu 4 Gegenstimmen und drei Enthaltungen -", "against"),
    # … and without it the long list must not turn six of eleven into a minority.
    ("Verkehrsausschuss", 21, 6, None, "mehrheitlich bei 6 Gegenstimmen abgelehnt", None),
    ("Verkehrsausschuss", 12, 3, None, "mehrheitlich abgelehnt bei drei Gegenstimmen", "for"),
    # An election needs a majority of all members, not of the votes.
    ("Rat", 48, 18, 6, "mit 18 Gegenstimmen und 6 Enthaltungen nicht für eine weitere Amtszeit gewählt", None),
    # No attendance list at all.
    ("Rat", 0, 12, None, "mehrheitlich bei 12 Gegenstimmen", None),
])
def test_side_of_the_counted_votes(committee, present, no_votes, abstentions, raw, side):
    d = {"outcome": "rejected", "committee": committee, "no_votes": no_votes,
         "abstentions": abstentions, "raw_result": raw}
    assert dissent.dissent_side(d, _present(present)) == side


def test_an_accepted_motion_needs_no_side():
    d = {"outcome": "accepted", "committee": "Rat", "no_votes": 11, "abstentions": 0, "raw_result": ""}
    assert dissent.dissent_side(d, _present(50)) is None
    assert dissent.outvoted(d, _present(50)) == 11


def test_the_outvoted_side_is_what_counts_as_contested():
    d = {"outcome": "rejected", "committee": "Rat", "no_votes": 41, "abstentions": None,
         "raw_result": "- mehrheitlich mit 41 Gegenstimmen -"}
    assert dissent.outvoted(d, _present(44)) == 3
