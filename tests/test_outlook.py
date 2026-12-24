"""Where an agenda item comes from and goes to (``council/store_outlook.py``).

A wrong stop reads like a fact („danach Rat 21.12.“), and nobody notices one:
the guards are what these tests hold. The template heads are the wording of
26/0965 and 26/0681/1.
"""
from __future__ import annotations

import datetime

import pytest

from council import store_outlook
from council.store import CouncilStore
from council.store_outlook import without_known_stops

KOPF = ("Vorlage 26/0965 Beratungsfolge: Termin: Verkehrsausschuss 14.12.2026 "
        "Verwaltungsausschuss 21.12.2026 Rat 21.12.2026 Straßenbenennung Beschlussvorschlag: …")


@pytest.fixture
def store(tmp_path, monkeypatch):
    class Heute(datetime.date):
        @classmethod
        def today(cls):
            return datetime.date(2026, 12, 12)
    monkeypatch.setattr(store_outlook, "date", Heute)
    s = CouncilStore(tmp_path / "council.sqlite")
    yield s
    s.close()


def _sitzung(store, ksinr, gremium, datum, punkte, zeit="17:00"):
    with store._conn:
        store._conn.execute(
            "INSERT INTO council_sessions (ksinr, committee, session_date, session_time, location, fetched_at) "
            "VALUES (?, ?, ?, ?, '', datetime('now'))", (ksinr, gremium, datum, zeit))
        store._conn.executemany(
            "INSERT INTO council_agenda_items (ksinr, item_number, title, template_number, kvonr, is_public) "
            "VALUES (?, ?, ?, ?, ?, 1)", [(ksinr, nr, t, tn, kv) for nr, t, tn, kv in punkte])


def _vorlage(store, kvonr, nummer, titel, text):
    with store._conn:
        store._conn.execute(
            "INSERT INTO council_templates (kvonr, template_number, title, raw_text, fetched_at) "
            "VALUES (?, ?, ?, ?, datetime('now'))", (kvonr, nummer, titel, text))


def _termin(store, gremium, datum, zeit="18:00"):
    with store._conn:
        store._conn.execute("INSERT INTO council_scheduled_sessions VALUES (?, ?, ?, '', '')", (gremium, datum, zeit))


def _stopps(store, ksinr, nr="Ö 10"):
    item = store.session_course(ksinr, outlook=True)["items"][nr]
    return [(s["committee"], s["session_date"], s["public"], s["ksinr"]) for s in item.get("next_stops", [])]


def test_planned_route_after_this_session(store):
    _vorlage(store, 1, "26/0965", "Alexanderheide", KOPF)
    _sitzung(store, 10, "Verkehrsausschuss", "2026-12-14", [("Ö 10", "Alexanderheide - Beschluss", "26/0965", 1)])
    assert _stopps(store, 10) == [("Verwaltungsausschuss", "2026-12-21", False, None),
                                  ("Rat", "2026-12-21", True, None)]
    # Mails and the session sentence do not ask for the outlook.
    assert "next_stops" not in store.session_course(10)["items"]["Ö 10"]
    # Once the item stands on the council's agenda, the stop links there.
    _sitzung(store, 11, "Rat", "2026-12-21", [("Ö 12", "Alexanderheide - Beschluss", "26/0965", 1)], "18:00")
    assert _stopps(store, 10)[-1] == ("Rat", "2026-12-21", True, 11)


def test_planned_route_is_left_out_where_it_no_longer_holds(store):
    _vorlage(store, 1, "26/0965", "Alexanderheide", KOPF)
    # Another evening than the route names: a stale head.
    _sitzung(store, 9, "Verkehrsausschuss", "2026-12-13", [("Ö 10", "Alexanderheide - Beschluss", "26/0965", 1)])
    assert _stopps(store, 9) == []
    # Postponed here: the route after it is off.
    _sitzung(store, 10, "Verkehrsausschuss", "2026-12-14",
             [("Ö 10", "Alexanderheide - Beschluss Beschluss: zurückgestellt/abgesetzt", "26/0965", 1),
              ("Ö 11", "Alexanderheide - Beschluss", "26/0965", 1)])
    assert _stopps(store, 10) == []
    # Withdrawn: the minutes call that „no decision“, not „postponed“.
    assert len(_stopps(store, 10, "Ö 11")) == 2
    with store._conn:
        store._conn.execute(
            "INSERT INTO council_decisions (ksinr, position, item_number, title, kind, outcome, raw_result) "
            "VALUES (10, 1, '11', 'Alexanderheide', 'decision', 'no_decision', '- zurückgezogen -')")
    assert _stopps(store, 10, "Ö 11") == []


def test_what_happened_since_overrules_the_route(store):
    _vorlage(store, 1, "26/0965", "Alexanderheide", KOPF.replace("Verkehrsausschuss 14.12.2026",
             "Verkehrsausschuss 07.12.2026 nur ausgewählte Punkte im Verkehrsausschuss am 15.12.2026"))
    _sitzung(store, 9, "Verkehrsausschuss", "2026-12-07", [("Ö 10", "Alexanderheide - Beschluss", "26/0965", 1)])
    # Half a sentence is no committee.
    assert [s[0] for s in _stopps(store, 9)] == ["Verwaltungsausschuss", "Rat"]
    # The council has decided earlier than planned: nothing comes after it.
    _sitzung(store, 11, "Rat", "2026-12-10", [("Ö 12", "Alexanderheide - Beschluss", "26/0965", 1)])
    assert [s[3] for s in _stopps(store, 9)] == [11]


def test_on_one_evening_the_hour_decides(store):
    # The council's agenda was read first; the committee sat two hours before.
    _sitzung(store, 11, "Rat", "2026-12-21", [("Ö 12", "Gebühren - Beschluss", "26/0743", 7)], "18:00")
    _sitzung(store, 12, "Ausschuss für Allgemeine Angelegenheiten", "2026-12-21",
             [("Ö 6", "Gebühren - Beschluss", "26/0743", 7)], "16:00")
    assert _stopps(store, 11, "Ö 12") == []
    assert [s[3] for s in _stopps(store, 12, "Ö 6")] == [11]


def test_calendar_can_contradict_the_route(store):
    _vorlage(store, 1, "26/0965", "Alexanderheide", KOPF)
    _sitzung(store, 10, "Verkehrsausschuss", "2026-12-14", [("Ö 10", "Alexanderheide - Beschluss", "26/0965", 1)])
    # The council meets on another evening — and with it the administrative committee.
    _termin(store, "Rat", "2027-02-22")
    assert _stopps(store, 10) == []
    _termin(store, "Rat", "2026-12-21")
    assert _stopps(store, 10)[-1][:2] == ("Rat", "2026-12-21")


def test_path_across_template_versions_and_not_across_a_series(store):
    _sitzung(store, 1, "Sozialausschuss", "2026-09-15", [("Ö 6", "Aktionsplan gegen Gewalt", "26/0681", 5)])
    _sitzung(store, 2, "Rat", "2026-09-28", [("Ö 9.1", "Aktionsplan gegen Gewalt", "26/0681/1", 6)])
    weg = store.session_course(2, outlook=True)["items"]["Ö 9.1"]["journey"]
    assert [(s["ksinr"], s.get("template_number")) for s in weg] == [(1, "26/0681"), (2, None)]
    # Four versions can be one matter (24/0264), and two can be a series: the
    # monthly report has a new version every month, in February the second.
    for i in range(1, 5):
        _sitzung(store, 20 + i, "Schulausschuss", f"2026-0{i}-10", [
            ("Ö 5", "Beratung von nichtöffentlichen Tagesordnungspunkten im Verwaltungsausschuss - Bericht", f"26/0019/{i}", 50 + i),
            ("Ö 6", "Neubau der Grundschule - Beschluss", f"26/0264/{i}", 60 + i)])
    k = store.session_course(24, outlook=True)["items"]
    assert (len(k["Ö 5"]["journey"]), len(k["Ö 6"]["journey"])) == (1, 4)


def test_path_of_a_motion_without_template_across_committees(store):
    titel = "Tempo 30 nur nachts (Ratsherr Baak vom 23.11.2026)"
    _sitzung(store, 1, "Verkehrsausschuss", "2026-12-07", [("Ö 16.3", f"{titel} - Berichtsantrag", None, None)])
    _sitzung(store, 2, "Rat", "2026-12-21", [
        ("Ö 15.4", f"{titel} - Beschlussantrag", None, None),
        ("Ö 15.5", "Tempo 30 (Ratsherr Baak vom 01.12.2026)", None, None)])
    k = store.session_course(2, outlook=True)["items"]
    assert [s["ksinr"] for s in k["Ö 15.4"]["journey"]] == [1, 2]
    assert k["Ö 15.5"]["journey"] == []
    assert _stopps(store, 1, "Ö 16.3") == [("Rat", "2026-12-21", True, 2)]


def test_templates_named_in_the_text(store):
    _vorlage(store, 1, "26/0069", "2. Grundwassermonitoring - Bericht", "")
    _vorlage(store, 2, "26/0780", "Etwas anderes - Bericht", "")
    _vorlage(store, 3, "26/0967", "5. Grundwassermonitoring - Bericht",
             "Vorlage 26/0967. Im Bericht vom 12.02.2026, Vorlagen-Nr. 26/0069 wurden … Aktenzeichen 26/07800, 12/2026.")
    _sitzung(store, 1, "Umweltausschuss", "2026-02-12", [
        ("Ö 10", "2. Grundwassermonitoring - Bericht Beschluss: zur Kenntnis genommen", "26/0069", 1),
        ("Ö 11", "Etwas anderes - Bericht", "26/0780", 2)])
    _sitzung(store, 2, "Umweltausschuss", "2026-12-17", [("Ö 8", "5. Grundwassermonitoring - Bericht", "26/0967", 3)])
    genannt = store.session_item(2, "Ö 8", outlook=True)["cited_templates"]
    assert [(v["template_number"], v["ksinr"], v["item_number"], v["outcome"]) for v in genannt] == [
        ("26/0069", 1, "Ö 10", "noted")]


def test_next_meeting_from_the_calendar(store):
    _sitzung(store, 10, "Verkehrsausschuss", "2026-12-14", [("Ö 1", "Bericht", None, None)])
    _termin(store, "Verkehrsausschuss", "2027-02-08", "17:00")
    k = store.session_course(10, outlook=True)
    assert k["next_scheduled"] == {"session_date": "2027-02-08", "session_time": "17:00", "location": None}
    assert k["next_session"] is None  # the app reads ksinr there: never a date without one
    # A session with an agenda comes first.
    _sitzung(store, 11, "Verkehrsausschuss", "2027-01-18", [("Ö 1", "Bericht", None, None)])
    k = store.session_course(10, outlook=True)
    assert "next_scheduled" not in k and k["next_session"]["ksinr"] == 11


def test_dossier_drops_only_the_known_stops():
    def satz(rolle, text):
        return {"text": text, "role": rolle, "date": "2026-12-21"}
    d = {"sections": [{"key": "next", "statements": [
        satz("next_deliberation", "Der Rat berät am 21.12.2026."),
        satz("next_deliberation", "Der Verwaltungsausschuss berät am 21.12.2026."), satz("in_force", "Tritt in Kraft.")]},
        {"key": "costs", "statements": []}]}
    # The administrative committee is not on the path: its sentence is all there is.
    rest = without_known_stops(d, [{"session_date": "2026-12-21", "committee": "Rat"}])["sections"]
    assert [a["text"][:6] for a in rest[0]["statements"]] == ["Der Ve", "Tritt "] and rest[1]["key"] == "costs"
