"""The counted votes read from the wording of the minutes (council/votes.py).

A wrong number here turns up on the decision page and in answers as a fact
about a vote, and nobody would notice."""
import pytest

from council.votes import counted_votes


@pytest.mark.parametrize("wording, expected", [
    ("- mehrheitlich bei 17 Gegenstimmen und drei Enthaltungen -", (17, 3)),
    ("- einstimmig bei einer Enthaltung -", (None, 1)),
    ("- bei 5 Ja-Stimmen, 5 Nein-Stimmen und keiner Enthaltung abgelehnt.", (5, 0)),
    ("Enthaltungen: 1 Ja-Stimmen: 3 Nein-Stimmen: 7", (7, 1)),
    # Names a side but no number.
    ("mehrheitlich bei Gegenstimmen der CDU und Enthaltung der FDP", (None, None)),
    # The Ratsinfo prints this where nobody voted.
    ("zur Kenntnis genommen Abstimmung: Ja: 0, Nein: 0, Enthaltung: 0, Befangen: 0", (None, None)),
    # Two votes in one sentence: the row does not say which one it is.
    ("Nummer 1 mehrheitlich bei drei Gegenstimmen, Nummer 2 mehrheitlich bei achtzehn Gegenstimmen", (None, None)),
    ("Teil A: - einstimmig. Teil B: - bei 9 Gegenstimmen abgelehnt.", (None, None)),
    (None, (None, None)),
])
def test_counted_votes(wording, expected):
    assert counted_votes(wording) == expected
