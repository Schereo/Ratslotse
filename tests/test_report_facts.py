"""The blocks of the deep-research report that fill themselves from the database
(`council/report_facts.py`): the deliberation-sequence parser and the steps of
a land-use plan. Both decide which dates and results a reader sees as fact."""
import sqlite3

from council import report_facts


def test_planned_sequence_reads_both_layouts_and_wrapped_names():
    nebeneinander = ("Beratungsfolge: Termin:\nAusschuss für Allgemeine Angelegenheiten 28.09.2026\n"
                     "Verwaltungsausschuss 28.09.2026\nRat 28.09.2026\n \nAnlass:\nDie Fraktion …")
    untereinander = ("Beratungsfolge:\nTermin:\nAusschuss für Finanzen und Beteiligungen\n02.12.2026\n"
                     "Verwaltungsausschuss\n21.12.2026\nRat\n21.12.2026\n \nBeschlussvorschlag:\n…")
    umbruch = ("Beratungsfolge: Termin:\nBetriebsausschuss Eigenbetrieb Gebäudewirtschaft und \nHochbau\n"
               "05.03.2026\n \nBericht:\nDer Vertrag endet zum 31.12.2026.")
    assert report_facts.planned_sequence(nebeneinander) == [
        ("Ausschuss für Allgemeine Angelegenheiten", "2026-09-28"),
        ("Verwaltungsausschuss", "2026-09-28"), ("Rat", "2026-09-28")]
    assert report_facts.planned_sequence(untereinander)[-1] == ("Rat", "2026-12-21")
    # The date in the body text is no station.
    assert report_facts.planned_sequence(umbruch) == [
        ("Betriebsausschuss Eigenbetrieb Gebäudewirtschaft und Hochbau", "2026-03-05")]
    assert report_facts.planned_sequence("Kein Kopf") == []


def _db() -> sqlite3.Connection:
    conn = sqlite3.connect(":memory:")
    conn.executescript("""
        CREATE TABLE council_sessions (ksinr INTEGER, committee TEXT, session_date TEXT);
        CREATE TABLE council_decisions (id INTEGER, ksinr INTEGER, title TEXT, outcome TEXT, vote TEXT,
            no_votes INTEGER, abstentions INTEGER, template_number TEXT, kind TEXT, factions TEXT,
            item_number TEXT, parent_item TEXT, position INTEGER);
        CREATE TABLE council_templates (kvonr INTEGER, template_number TEXT, title TEXT, office TEXT, raw_text TEXT);
        CREATE TABLE council_deliberations (kvonr INTEGER, date TEXT, committee TEXT, result TEXT,
            is_public INTEGER, ksinr INTEGER);
        CREATE TABLE council_bplan_outlines (key TEXT, nr TEXT, name TEXT, status TEXT, resolution_date TEXT,
            adoption_date TEXT, effective_date TEXT);
        CREATE TABLE council_beteiligungen (schritt TEXT, valid_from TEXT, valid_until TEXT, status TEXT,
            plan_nrs TEXT);
        INSERT INTO council_sessions VALUES (1, 'Ausschuss für Stadtplanung und Bauen', '2025-08-21'),
                                            (2, 'Ausschuss für Stadtplanung und Bauen', '2026-08-27');
        INSERT INTO council_decisions VALUES
          (10, 1, 'Bebauungsplan 847 (südlich Rohdenweg) - Aufstellungsbeschluss', 'accepted', 'unanimous',
           NULL, NULL, '25/0487', 'decision', '[]', '5', NULL, 1),
          (11, 2, 'Bebauungsplan 847 (südlich Rohdenweg) - Beschluss zur Veröffentlichung des Entwurfs',
           'accepted', 'unanimous', NULL, NULL, '26/0593', 'decision', '[]', '6', NULL, 1),
          (12, 2, 'Änderung 1 des Bebauungsplanes 847 - Satzungsbeschluss', 'accepted', NULL,
           NULL, NULL, NULL, 'decision', '[]', '7', NULL, 1);
        INSERT INTO council_templates VALUES (1, '26/0593', 'Bebauungsplan 847', 'Stadtplanungsamt', '');
        INSERT INTO council_bplan_outlines VALUES ('847', '847', 'südlich Rohdenweg', 'in_procedure',
                                                   '2025-08-25', NULL, NULL);
        INSERT INTO council_beteiligungen VALUES
          ('Beteiligung der Öffentlichkeit gemäß § 3 (2) und Beteiligung der Behörden gemäß § 4 (2) BauGB',
           '2026-11-23', '2026-12-28', 'laufend', '["bp-847"]');
    """)
    return conn


def test_land_use_plan_steps_come_from_decisions_and_participation():
    p = report_facts.procedure(_db(), {"beleg": "[11]"}, heute="2026-12-04")
    assert (p["art"], p["kennung"], p["amt"], p["plan"]) == ("bplan", "Bebauungsplan 847", "Stadtplanungsamt", "847")
    schritte = {s["schritt"]: s for s in p["stationen"]}
    assert schritte["Aufstellungsbeschluss"]["datum"] == "2025-08-21"  # the decision, not the publication
    # Before a step that happened, the early participation happened as well — only its date is missing.
    assert schritte["Frühzeitige Beteiligung"]["status"] == "erledigt"
    assert schritte["Frühzeitige Beteiligung"]["datum"] == ""
    entwurf = schritte["Veröffentlichung des Entwurfs"]
    assert (entwurf["status"], entwurf["datum"], entwurf["fenster_bis"]) == ("laeuft", "2026-08-27", "2026-12-28")
    # The adoption of amendment 1 is not the adoption of plan 847.
    assert schritte["Satzungsbeschluss"]["status"] == "aussteht"


def test_unknown_decision_fills_nothing():
    assert report_facts.procedure(_db(), {"beleg": "[999]"}, heute="2026-12-04") == {}
    assert report_facts.vote(_db(), {"beleg": "keine"}) == {}
