"""How an item went on elsewhere (``council/item_stations.py``). On 24.12.2026
the answer on the page of a committee decision said "Ja, beschlossen" about a
school the council had turned down three weeks later."""
from __future__ import annotations

from council import item_stations
from council.store import CouncilStore


def _store(tmp_path) -> CouncilStore:
    s = CouncilStore(tmp_path / "council.sqlite")
    with s._conn:
        for ksinr, committee, day, time in ((1, "Schulausschuss", "2024-11-05", "17:05"),
                                            (2, "Sportausschuss", "2024-11-25", "16:00"),
                                            (3, "Rat", "2024-11-25", "18:03")):
            s._conn.execute("INSERT INTO council_sessions (ksinr, committee, session_date, session_time, location, "
                            "fetched_at) VALUES (?, ?, ?, ?, '', datetime('now'))", (ksinr, committee, day, time))
        for ksinr, nr, title, template in (
                (1, "Ö 5", "Neubau der Grundschule - Beschluss", "24/0264"),
                (2, "Ö 5", "Neubau der Grundschule - Beschluss Beschluss: gilt als behandelt", "24/0264/3"),
                (3, "Ö 4", "Einwohnerfragestunde", ""),
                (3, "Ö 7.1", "Neubau der Grundschule - Beschluss", "24/0264/3"),
                (3, "Ö 7.2", "Ein anderer Neubau - Beschluss", "24/02640")):
            s._conn.execute("INSERT INTO council_agenda_items (ksinr, item_number, title, template_number, is_public) "
                            "VALUES (?,?,?,?,1)", (ksinr, nr, title, template))
        s._conn.execute("INSERT INTO council_decisions (ksinr, position, kind, item_number, title, outcome, vote, no_votes) "
                        "VALUES (3, 1, 'decision', '7.1/7.2', 'Neubau der Grundschule', 'rejected', 'majority', 26)")
        s._conn.execute("INSERT INTO council_decisions (ksinr, position, kind, item_number, title, outcome) "
                        "VALUES (3, 2, 'decision', '4', 'Haushaltsplan 2025', 'accepted')")
    return s


def test_the_council_after_the_committee_is_named(tmp_path):
    s = _store(tmp_path)
    stations = item_stations.later(s, "24/0264", 1)
    assert [(x["ksinr"], x["outcome"]) for x in stations] == [(2, "settled"), (3, "rejected")]
    text = item_stations.later_state(stations, "24/0264", today="2024-12-01")
    assert f"Rat am 25.11.2024 (Vorlage 24/0264/3): abgelehnt, mehrheitlich, 26 Gegenstimmen [{stations[1]['decision_id']}]" in text
    assert "jünger als diese Seite" in text
    # Before the sessions it is an announcement, no result.
    assert "steht noch bevor" in item_stations.later_state(stations, "24/0264", today="2024-11-10")
    assert item_stations.later(s, "24/0264/3", 3) == []


def test_a_decision_with_the_same_number_does_not_belong_to_question_time(tmp_path):
    s = _store(tmp_path)
    assert s.agenda_item_subject(3, "Ö 4")["decision_id"] is None
    assert s.agenda_item_subject(3, "Ö 7.2")["decision_id"] == s.agenda_item_subject(3, "Ö 7.1")["decision_id"] is not None


def test_what_the_minutes_say_without_a_vote():
    text = ("\nzu 10.4 Dokumentation der Abstimmung (Gruppe vom 17.08.2026) - Beschlussantrag\nVorlage: 26/0679\n"
            "Der Tagesordnungspunkt wurde verwiesen.\nzu 10.5 Lärm\nVorlage: 26/0293\n- abgesetzt -\n"
            "zu 10.6 Haushalt\nVorlage: 26/0667\n" + "Ratsherr A begründet den Antrag ausführlich. " * 9 + "\nzu 11 Ende\n")
    assert item_stations.minutes_note(text, "Ö 10.4") == "Der Tagesordnungspunkt wurde verwiesen."
    assert item_stations.minutes_note(text, "Ö 10.5") == "abgesetzt"
    assert item_stations.minutes_note(text, "Ö 10.6") is None
