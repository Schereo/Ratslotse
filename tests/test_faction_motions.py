"""Numbers per party on the page "Parteien": a misread title or a vote counted
twice is a wrong public statement about a party, and nobody would notice."""
from __future__ import annotations

import pytest

from council.faction_motions import (Motion, Station, add_outcomes, amendment_record, collect,
                                     faction_lookup, read_title, result_of)
from council.parties import parties_for_faction


# Real agenda titles.
@pytest.mark.parametrize("title, subject, movers, day", [
    ("Winterquartier prüfen (Gruppe Zukunft Oldenburg vom 16.11.2026) - Beschlussantrag",
     "Winterquartier prüfen", ("Zukunft Oldenburg",), "2026-11-16"),
    ("Antrag FDP-Fraktion vom 12.11.2026: Ehemaliger Fliegerhorst – Verfahren zur Bearbeitung",
     "Ehemaliger Fliegerhorst – Verfahren zur Bearbeitung", ("FDP",), "2026-11-12"),
    ("Satzung (Bebauungsplan M-789) (SPD-Fraktion vom 13. Januar 2026) - Bericht",
     "Satzung (Bebauungsplan M-789)", ("SPD",), "2026-01-13"),
    ("Zeitplan Bürgerhaus (Gruppe FDP/Volt vom 22.05.23) - Bericht Beschluss: zur Kenntnis genommen",
     "Zeitplan Bürgerhaus", ("FDP", "Volt"), "2023-05-22"),
    ("Haushalt (CDU-Fraktion vom 03.12.2021 - Beschluss", "Haushalt", ("CDU",), "2021-12-03"),
])
def test_reads_mover_and_day(title, subject, movers, day):
    read = read_title(title)
    assert read is not None
    assert (read.subject, set(read.movers), read.day) == (subject, set(movers), day)


@pytest.mark.parametrize("title", [
    "Straßenreinigung (beratendes Mitglied Muster vom 01.11.2026) - Antrag",
    "Änderung der Satzung vom 17.03.2020",
    "Tempo 30 nur nachts (Ratsherr Muster vom 23.11.2026) - Beschlussantrag",
])
def test_nobody_named_no_faction(title):
    assert read_title(title) is None


def test_a_single_member_counts_for_the_faction_of_the_day():
    lookup = faction_lookup([
        ("Vera Muster", "SPD", "2022-01-01"), ("Vera Muster", None, "2023-10-01"),
        ("Kurt Beispiel", "CDU", "2022-01-01"), ("Lea Beispiel", "AfD", "2022-01-01")])
    assert lookup("muster", "2022-05-01") == "SPD"
    assert lookup("muster", "2023-12-01") is None
    assert lookup("beispiel", "2022-05-01") is None      # two members, two factions
    read = read_title("Garagen (Ratsfrau Muster vom 01.05.2022) - Antrag", lookup)
    assert read is not None and read.movers == ("SPD",)


def _item(ksinr, committee, day, top, matter, title):
    return {"ksinr": ksinr, "committee": committee, "session_date": day, "item_number": top,
            "matter_id": matter, "title": title}


def test_one_motion_through_three_sessions_counts_once():
    title = "Altlasten (FDP-Fraktion vom 12.11.2026) - Beschlussantrag"
    motions = collect([
        # Without a template the council's item has a file of its own.
        _item(3, "Rat", "2026-12-21", "Ö 15.1", 9, title.replace("Altlasten", "„Altlas-ten“")),
        _item(2, "Umweltausschuss", "2026-12-21", "Ö 19.1", 7, title),
        _item(1, "Hauptausschuss", "2026-11-30", "Ö 9.1", 7, title),
        _item(1, "Hauptausschuss", "2026-11-30", "Ö 9.2", 8, "Alt (FDP-Fraktion vom 27.08.2026)"),
    ], day_from="2026-11-01", day_to="9999-12-31")
    assert len(motions) == 1
    assert [s.committee for s in motions[0].stations] == ["Hauptausschuss", "Umweltausschuss", "Rat"]
    add_outcomes(motions, [{"ksinr": 1, "item_number": "9.1", "outcome": "postponed"}],
                 [{"ksinr": 1, "item_number": "9.1", "outcome": "accepted"},
                  {"ksinr": 3, "item_number": "15.1", "outcome": "removed"}])
    assert [(s.outcome, s.preliminary) for s in motions[0].stations] == [
        ("postponed", False), (None, False), ("postponed", True)]


@pytest.mark.parametrize("title, stations, result", [
    # The council's word stands; a report heard later does not undo it.
    ("Vorkaufsrecht", [("Rat", "accepted"), ("Finanzausschuss", "postponed")], "accepted"),
    # Accepted in the committee, adjourned in the council: not decided yet.
    ("Ringbus", [("Verkehrsausschuss", "accepted"), ("Rat", "postponed")], "open"),
    ("Schwimmbäder", [("Sportausschuss", "rejected"), ("Rat", "no_decision")], "open"),
    ("Marschweg", [("Verkehrsausschuss", "noted")], "noted"),
    ("Ohne Protokoll", [("Verkehrsausschuss", None)], "open"),
    ("Umbesetzung von Ausschüssen und Gremien", [("Rat", "accepted")], None),
    ("Ausschussumbesetzungen", [("Rat", "accepted")], None),
    ("Verfahren der Stellenbesetzung beschleunigen", [("Hauptausschuss", "noted")], "noted"),
])
def test_what_became_of_a_motion(title, stations, result):
    motion = Motion(title, ("SPD",), "2024-01-01", None,
                    [Station(i, body, f"2024-02-0{i + 1}", "1", outcome) for i, (body, outcome) in enumerate(stations)])
    assert result_of(motion) == result


def test_the_agenda_speaks_where_the_minutes_hold_no_vote():
    title = "Bezahlkarte (SPD-Fraktion vom 11.06.2025) - Berichtsantrag Beschluss: zur Kenntnis genommen"
    motions = collect([_item(1, "Hauptausschuss", "2025-06-25", "Ö 9.1", 7, title)], day_from="2025-01-01", day_to="2025-12-31")
    add_outcomes(motions, [{"ksinr": 1, "item_number": "9.1", "outcome": "no_decision"}], [])
    assert motions[0].stations[0].outcome == "noted"


def _vote(title, outcome, *factions, ksinr=1, item="9.1"):
    return {"ksinr": ksinr, "parent_item": item, "title": title, "outcome": outcome,
            "factions": list(factions)}


def test_amendments_are_counted_not_votes():
    votes = [
        # One list, voted on per part of the budget.
        _vote("Änderungsliste der CDU zum Erfolgsplan", "rejected", "CDU", item="5.5"),
        _vote("Änderungsliste der CDU zum Finanzhaushalt", "rejected", "CDU", item="5.6"),
        # One amendment, voted on point by point.
        _vote("Änderungsantrag der Gruppe FDP/Volt: Punkt 1 (Bau)", "rejected", "FDP/Volt"),
        _vote("Änderungsantrag der Gruppe FDP/Volt: Punkt 2 zum Wasser", "accepted", "FDP/Volt"),
        _vote("Änderungsantrag der CDU-Fraktion: Bericht", "accepted", "CDU"),
        # No amendments, though a faction is named.
        _vote("Einzelabstimmung über Position 85 der Änderungsliste auf Antrag der CDU", "accepted", "CDU"),
        _vote("Abstimmung über Beschlussvorschlag 1: Stadion", "accepted", "SPD", "CDU"),
        _vote("Vertagungsantrag der BSW-Fraktion", "rejected", "BSW"),
        _vote("Änderungsantrag der SPD-Fraktion", "postponed", "SPD"),
    ]
    assert amendment_record(votes, parties_for_faction) == {"CDU": (1, 2), "FDP": (1, 1), "Volt": (1, 1)}
