"""What search engines quote about real people: wrong here means a person is
announced with an office they no longer hold (until 12/2026: 147 former
members as "Ratsmitglied in Oldenburg")."""
from __future__ import annotations

from app import person_preview

RAT = {"committee": "Rat", "role": "Ratsmitglied"}


def _seat(**kw):
    return {"list_short": "SPD", "council_years": [], "affiliation": None, **kw}


def _text(**kw):
    p = person_preview.council_preview("Erika Beispiel", **{"person": None, "seat": None, "term_start": "2026-11-01", **kw})
    return p["page_title"], p["description"]


def test_who_left_is_not_announced_as_a_member():
    person = {"party": "SPD", "speeches_total": 1, "committees": [{"committee": "Rat", "last": "2026-10-26"}],
              "ris": {"memberships": [{**RAT, "valid_from": "2006-11-01", "valid_until": "2026-10-31"}]}}
    title, text = _text(person=person)
    assert title == "Erika Beispiel (SPD) · bis 2026 im Rat der Stadt Oldenburg | Ratslotse"
    assert text.startswith("Erika Beispiel (SPD) gehörte bis 2026 dem Rat der Stadt Oldenburg an. 1 Wortbeitrag ")


def test_years_party_and_chair_of_a_member_in_office():
    chair = {"committee": "Schulausschuss", "role": "Ausschussvorsitzende/r", "valid_from": "2026-11-02", "valid_until": None}
    former_chair = {**chair, "committee": "Sozialausschuss", "valid_until": "2021-10-31"}
    title, text = _text(person={"party": "SPD", "ris": {"memberships": [chair, former_chair]}},
                        seat=_seat(council_years=[{"first": 2011, "last": 2013}, {"first": 2025, "last": None}]))
    assert title == "Erika Beispiel (SPD) · Ratsmitglied in Oldenburg | Ratslotse"
    assert text == "Erika Beispiel (SPD) sitzt seit 2025 im Rat der Stadt Oldenburg. Vorsitz: Schulausschuss."
    # New, and back after a break: the running time starts with the new term.
    assert "seit November 2026" in _text(seat=_seat())[1]
    assert "seit November 2026" in _text(seat=_seat(council_years=[{"first": 2011, "last": 2016}]))[1]
    # Left the list after the election: not announced under it.
    left = _seat(affiliation={"label": "fraktionslos (Neue Liste)", "note": None, "source": None})
    assert _text(person={"party": "SPD"}, seat=left)[0].startswith("Erika Beispiel (fraktionslos) ·")
