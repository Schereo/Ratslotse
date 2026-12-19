"""Kuratierte Themenakten (council/themenakten.py, Pilot: Stadionneubau).

Hält die teuren Invarianten fest:
- Automatische Aktualisierung mit ``matters.build()`` samt stabiler
  Wiederholbarkeit und dauerhaften manuellen Ein-/Ausschlüssen.
- Harte Abgrenzung gegen Namensvettern (LzO, Straßenumbenennungen,
  Marschwegstadion, Stadionsingen).
- Gezielte Auswahl bei großen Akten (Meilensteine und gefragte Teilthemen
  werden nicht durch monatliche Sachstandsberichte oder Jahresabschlüsse
  verdrängt).
- Saubere Kapselung hinter dem Feature-Schalter ``themenakten``.
"""
from __future__ import annotations

import pytest

from council import akte_suche, matters, themenakten
from council.store import CouncilStore


def _stadion_store(tmp_path) -> CouncilStore:
    store = CouncilStore(str(tmp_path / "stadion.sqlite"))
    c = store._conn
    # Sitzungen über mehrere Jahre (inkl. Nachbarvorhaben und Namensvettern).
    c.executemany(
        "INSERT INTO council_sessions (ksinr, committee, session_date, session_time, "
        "location, fetched_at) VALUES (?, ?, ?, '', '', '2026-12-01')",
        [
            (100, "Ausschuss für Stadtgrün", "2007-02-08"),
            (101, "Rat", "2008-05-26"),
            (102, "Rat", "2024-04-15"),
            (103, "Rat", "2024-10-28"),
            (104, "Rat", "2025-12-15"),
            (105, "Rat", "2026-04-13"),
            (106, "Ausschuss für Allgemeine Angelegenheiten", "2026-05-11"),
            (107, "Rat", "2026-06-01"),
            (108, "Ausschuss für Finanzen", "2026-06-03"),
            (109, "Rat", "2026-06-29"),
            (110, "Ausschuss für Finanzen", "2026-12-02"),
        ],
    )
    # Vorlagen inkl. einer offenen Vorlage ohne Beschluss (26/0944).
    c.executemany(
        "INSERT INTO council_templates (kvonr, template_number, title, raw_text, fetched_at) "
        "VALUES (?, ?, ?, ?, '2026-12-01')",
        [
            (10, "07/0095", "Neubau LzO Straßburger Straße / Maastrichter Straße", "LzO"),
            (11, "08/0223", "Straßenumbenennungen: Berliner Platz, Schlossplatz und Maastrichter Straße", "Umbenennung"),
            (12, "24/0158", "Stadionneubau Maastrichter Straße - Beschluss", "Grundsatzbeschluss"),
            (13, "24/0511", "Neubau Stadion Maastrichter Straße; Rechtsgutachten zum Notifizierungsverfahren", "EU"),
            (14, "25/0875", "Richtlinien der Stadt Oldenburg über die Überlassung und Entgelte zur Nutzung des Marschwegstadions", "Marschweg"),
            (15, "26/0172", "Bebauungsplan 831 (Stadion Maastrichter Straße) - Satzungsbeschluss", "B-Plan 831"),
            (16, "26/0399", "Bürgerbegehren - Prüfung der Zulässigkeit im Rahmen der Vorabentscheidung", "Bürgerbegehren Stadiongesellschaft"),
            (17, "26/0396", "Stadion Oldenburg GmbH & Co. KG: Stadionneubau Maastrichter Straße - Beschluss", "57,339 Mio"),
            (18, "26/0374", "Ausfallbürgschaft der Stadt Oldenburg für die Stadion Oldenburg GmbH & Co. KG", "44,7 Mio"),
            (19, "26/0944", "Stadionneubau Maastrichter Straße: Gesamtkosten, EU-Beihilferahmen und Belastung des städtischen Haushalts", "Gesamtkosten"),
        ],
    )
    # Beratungsfolge für die offene Vorlage 26/0944.
    c.execute(
        "INSERT INTO council_deliberations (id, kvonr, date, committee, result, fetched_at) "
        "VALUES (501, 19, '2026-12-02', 'Ausschuss für Finanzen', 'Kenntnisnahme', '2026-12-01')"
    )
    # Beschlüsse: Kern-Meilensteine + Namensvettern + 15 Routine-Sachstandsberichte/Abschlüsse.
    decs = [
        (33552, 100, 1, "1", "Neubau LzO Straßburger Straße / Maastrichter Straße", "07/0095", "noted"),
        (32688, 101, 1, "1", "Straßenumbenennungen: Berliner Platz, Schlossplatz und Maastrichter Straße", "08/0223", "accepted"),
        (19127, 102, 1, "8", "Stadionneubau Maastrichter Straße", "24/0158", "accepted"),
        (19207, 103, 1, "6", "Neubau Stadion Maastrichter Straße; Rechtsgutachten zum Notifizierungsverfahren", "24/0511", "accepted"),
        (20588, 104, 1, "9", "Richtlinien über die Überlassung und Entgelte zur Nutzung des Marschwegstadions", "25/0875", "accepted"),
        (20885, 105, 1, "6.2", "Bebauungsplan 831 (Stadion Maastrichter Straße) - Satzungsbeschluss", "26/0172", "accepted"),
        (21118, 106, 1, "4", "Bürgerbegehren - Prüfung der Vorabentscheidung - Bericht", "26/0399", "noted"),
        (20947, 107, 1, "6.1", "Stadion Oldenburg GmbH & Co. KG: Stadionneubau Maastrichter Straße - Beschluss", "26/0396", "accepted"),
        (20949, 107, 2, "6.2", "Ausfallbürgschaft der Stadt Oldenburg für die Stadion Oldenburg GmbH & Co. KG - Beschluss", "26/0374", "accepted"),
        (21026, 109, 1, "5.1", "Stadion Oldenburg Beteiligungs-GmbH: Jahresabschluss 2025", "26/0422", "accepted"),
        (21027, 109, 2, "5.2", "Stadion Oldenburg GmbH & Co. KG: Jahresabschluss 2025", "26/0423", "accepted"),
    ]
    # 14 jüngere Sachstandsberichte, die naive „neueste 16“ überfluten würden.
    for i in range(14):
        decs.append((
            30000 + i, 108, 10 + i, f"7.{i+1}", "Sachstandsbericht Stadionplanung",
            f"26/{500 + i:04d}", "noted",
        ))
    c.executemany(
        "INSERT INTO council_decisions (id, ksinr, position, item_number, title, "
        "template_number, kind, outcome) VALUES (?, ?, ?, ?, ?, ?, 'decision', ?)",
        decs,
    )
    # Entitäten wie im echten Bestand: zersplittert + breiter Ort maastrichter-strasse.
    c.executemany(
        "INSERT INTO council_entities (id, slug, name, kind, n) VALUES (?, ?, ?, ?, ?)",
        [
            (1, "maastrichter-strasse", "Maastrichter Straße", "place", 51),
            (2, "stadionneubau-maastrichter-strasse", "Stadionneubau Maastrichter Straße", "project", 16),
            (3, "stadion-maastrichter-strasse", "Stadion Maastrichter Straße", "project", 18),
            (4, "stadion", "Stadion Oldenburg", "organisation", 35),
            (5, "marschwegstadion", "Marschwegstadion", "place", 45),
        ],
    )
    c.executemany(
        "INSERT INTO council_entity_links (entity_id, decision_id) VALUES (?, ?)",
        [
            (1, 33552), (1, 32688), (1, 19127), (1, 20885), (1, 20947),
            (2, 19127), (2, 20947),
            (3, 19207), (3, 20885),
            (4, 20947), (4, 20949), (4, 21026), (4, 21027),
            (5, 20588),
        ],
    )
    # Pressemitteilungen: echte Neubau-Meldungen + Stadionsingen + Marschweg + Sperrung.
    c.executemany(
        "INSERT INTO council_press (id, url, title, date, text, fetched_at) "
        "VALUES (?, ?, ?, ?, ?, '2026-12-01')",
        [
            (3358, "https://example.org/p3358", "Neue Arena nimmt Gestalt an", "2026-10-02",
             "Der Stadion-Neubau an der Maastrichter Straße mit Hellmich nimmt Gestalt an."),
            (3112, "https://example.org/p3112",
             "Stadion-Neubau: EU und Kommunalaufsicht geben endgültig grünes Licht", "2026-08-12",
             "Die Europäische Kommission hat die Beihilfe genehmigt."),
            (3638, "https://example.org/p3638",
             "Ausverkauftes Stadionsingen: Vor vollem Haus dreifach Gutes tun", "2026-11-30",
             "Stadionsingen im Marschwegstadion."),
            (3453, "https://example.org/p3453",
             "DFB-Pokal im Marschwegstadion: Verkehrliche Einschränkungen", "2026-10-22",
             "Verkehr rund um das Marschwegstadion."),
            (202, "https://example.org/p202",
             "Maastrichter Straße: Abschnitt ab Anfang Juli voll gesperrt", "2026-06-18",
             "Bauarbeiten in der Maastrichter Straße."),
        ],
    )
    c.commit()
    matters.build(store)
    return store


def test_build_materialisiert_und_trennt_namensvettern_hart(tmp_path):
    store = _stadion_store(tmp_path)
    try:
        rep = themenakten.audit_dossier(store, themenakten.STADION_KEY)
        assert rep["from_materialized"] is True
        dec_ids = set(rep["decision_ids"])
        # Alle drei Referenz-Meilensteine + manuell eingeschlossenes Bürgerbegehren drin.
        assert {19127, 20885, 20947, 20949, 19207, 21118} <= dec_ids
        # Offene Vorlage 26/0944 über Grundakte + Beratungsfolge dabei.
        assert 501 in rep["deliberation_ids"]
        # Harte Abgrenzung: LzO, Straßenumbenennungen und Marschwegstadion raus.
        assert {33552, 32688, 20588}.isdisjoint(dec_ids)
        # Presse: manuelle + automatische Neubau-Meldungen drin, Stadionsingen/Marschweg/Sperrung raus.
        assert rep["press_ids"] == [3112, 3358]
    finally:
        store.close()


def test_wiederaufbau_erhaelt_manuelle_overrides_und_aktualisiert_neue_vorlagen(tmp_path):
    store = _stadion_store(tmp_path)
    try:
        # Neue Vorlage kommt nach dem ersten Aufbau hinzu.
        store._conn.execute(
            "INSERT INTO council_decisions (id, ksinr, position, item_number, title, "
            "template_number, kind, outcome) VALUES (31000, 109, 9, '9', "
            "'Nordwest-Stadion: Nachtrag Erschließung', '26/0999', 'decision', 'accepted')"
        )
        store._conn.commit()
        matters.build(store)
        rep = themenakten.audit_dossier(store, themenakten.STADION_KEY)
        assert 31000 in rep["decision_ids"]
        assert 21118 in rep["decision_ids"]  # manueller Einschluss überlebt Neuaufbau
        assert 33552 not in rep["decision_ids"]  # manueller Ausschluss überlebt Neuaufbau
    finally:
        store.close()


def test_gezielte_auswahl_sichert_meilensteine_gegen_routineflut(tmp_path):
    store = _stadion_store(tmp_path)
    try:
        # 14 Sachstandsberichte + 2 Jahresabschlüsse liegen zeitlich nach 19127/20885/20947.
        # Ohne Budgetierung würden sie 19127, 19207 und 20885 verdrängen.
        m = akte_suche.material(
            store, "Wie ist der aktuelle Stand beim Stadionneubau?",
            [{"id": 20947}], use_curated=True,
        )
        ids = {d["id"] for d in m["decisions"]}
        assert m.get("curated") is True
        assert {19127, 19207, 20885, 20947, 20949, 21118} <= ids
        assert {33552, 32688, 20588}.isdisjoint(ids)
        assert [p["id"] for p in m["press"]] == [3358, 3112]
        assert [st["id"] for st in m["announced"]] == [501]
        # Routine (Sachstandsberichte + Jahresabschlüsse) bleibt streng gedeckelt.
        routine_ids = {21026, 21027} | set(range(30000, 30014))
        assert len(ids & routine_ids) <= 2
    finally:
        store.close()


def test_einheitlicher_umfang_ueber_verschiedene_einstiegs_ids(tmp_path):
    store = _stadion_store(tmp_path)
    try:
        ergebnisse = [
            {d["id"] for d in akte_suche.material(
                store, "Wie ist der Stand beim Stadionneubau?", [{"id": did}], use_curated=True,
            )["decisions"]}
            for did in (19127, 20885, 20947)
        ]
        # Alle drei Einstiege landen in derselben kuratierten Akte und liefern alle Kern-IDs.
        assert ergebnisse[0] == ergebnisse[1] == ergebnisse[2]
        assert {19127, 20885, 20947} <= ergebnisse[0]
    finally:
        store.close()


@pytest.mark.parametrize("frage,entry_id", [
    ("Was wurde zur Sanierung und den Entgelten im Marschwegstadion beschlossen?", 20588),
    ("Was hat der Rat zum Neubau der LzO an der Maastrichter Straße beschlossen?", 33552),
    ("Welche Straßenumbenennungen gab es an der Maastrichter Straße?", 32688),
    ("Wann findet das nächste Stadionsingen statt?", 20947),
])
def test_harte_abgrenzung_blockiert_namensvettern_auf_frageebene(tmp_path, frage, entry_id):
    store = _stadion_store(tmp_path)
    try:
        assert themenakten.match_dossier(store, frage, [entry_id]) is None
        m = akte_suche.material(store, frage, [{"id": entry_id}], use_curated=True)
        assert not m.get("curated")
    finally:
        store.close()


def test_schalter_aus_bewahrt_bisheriges_verhalten(tmp_path, monkeypatch):
    store = _stadion_store(tmp_path)
    try:
        monkeypatch.setenv("FEATURE_FLAGS", "akten-suche")
        m_aus = akte_suche.material(
            store, "Wie ist der Stand beim Stadionneubau?", [{"id": 19127}],
        )
        assert not m_aus.get("curated")
        # Ohne Schalter klebt maastrichter-strasse LzO und Straßenumbenennung an 19127.
        assert 33552 in {d["id"] for d in m_aus["decisions"]}

        monkeypatch.setenv("FEATURE_FLAGS", "akten-suche,themenakten")
        m_an = akte_suche.material(
            store, "Wie ist der Stand beim Stadionneubau?", [{"id": 19127}],
        )
        assert m_an.get("curated") is True
        assert 33552 not in {d["id"] for d in m_an["decisions"]}
        assert {19127, 20885, 20947} <= {d["id"] for d in m_an["decisions"]}
    finally:
        store.close()


def test_rueckfall_schirmt_nachbarvorhaben_gegen_fremde_themenakte_ab(tmp_path):
    store = _stadion_store(tmp_path)
    try:
        # Flag AUS: LzO (33552) klebt über maastrichter-strasse an Stadion-Beschlüssen.
        m_aus = akte_suche.material(
            store, "Was hat der Rat zum Neubau der LzO an der Maastrichter Straße beschlossen?",
            [{"id": 33552}], use_curated=False,
        )
        assert 20947 in {d["id"] for d in m_aus["decisions"]}

        # Flag AN: Rückfall bleibt auf LzO beschränkt — keine Stadion-Leaks in material oder kern.
        m_an = akte_suche.material(
            store, "Was hat der Rat zum Neubau der LzO an der Maastrichter Straße beschlossen?",
            [{"id": 33552}], use_curated=True,
        )
        assert not m_an.get("curated")
        assert {19127, 20885, 20947, 20949}.isdisjoint({d["id"] for d in m_an["decisions"]})
        assert 33552 in {d["id"] for d in m_an["decisions"]}

        k_an = akte_suche.kern(
            store, [33552],
            "Was hat der Rat zum Neubau der LzO an der Maastrichter Straße beschlossen?",
            use_curated=True,
        )
        assert {19127, 20885, 20947, 20949}.isdisjoint({d["id"] for d in k_an["decisions"]})
    finally:
        store.close()


def test_kein_hijacking_bei_generischen_ratsfragen(tmp_path):
    store = _stadion_store(tmp_path)
    try:
        c = store._conn
        c.execute(
            "INSERT INTO council_decisions (id, ksinr, position, item_number, title, "
            "template_number, kind, outcome) VALUES (21871, 106, 5, '5', "
            "'Bürgerbegehren zur Baumschutzsatzung', '25/0872', 'decision', 'accepted')"
        )
        c.execute(
            "INSERT INTO council_decisions (id, ksinr, position, item_number, title, "
            "template_number, kind, outcome) VALUES (21872, 106, 6, '6', "
            "'Baumschutzsatzung: Prüfauftrag', '25/0873', 'decision', 'accepted')"
        )
        c.commit()
        matters.build(store)

        # Ein einzelner Stadion-Treffer auf Rang 3 darf eine Baumschutzsatzungs-Frage
        # weder in material() noch in kern() kapern.
        assert themenakten.match_dossier(
            store,
            "Was wurde beim Bürgerbegehren zur Baumschutzsatzung beschlossen?",
            [21871, 21872, 21118],
            for_kern=False,
        ) is None
        assert themenakten.match_dossier(
            store,
            "Was wurde beim Bürgerbegehren zur Baumschutzsatzung beschlossen?",
            [21871, 21118],
            for_kern=True,
        ) is None
    finally:
        store.close()


def test_unmaterialisierter_web_request_rechnet_nicht_voll_on_the_fly(tmp_path, monkeypatch):
    store = _stadion_store(tmp_path)
    try:
        # Materialisierte Tabellen leeren (simuliert unmaterialisierten Stand nach Spiegel).
        store._conn.execute("DELETE FROM council_curated_dossier_matters")
        store._conn.execute("DELETE FROM council_curated_dossier_items")
        store._conn.commit()
        monkeypatch.setenv("FEATURE_FLAGS", "akten-suche,themenakten")

        # Live-Pfad (use_curated=None → allow_compute=False) fällt sofort sauber zurück.
        assert themenakten.match_dossier(
            store, "Wie ist der Stand beim Stadionneubau?", [20947], allow_compute=False,
        ) is None
        m = akte_suche.material(store, "Wie ist der Stand beim Stadionneubau?", [{"id": 20947}])
        assert not m.get("curated")
    finally:
        store.close()


def test_nach_beschluss_einwohnerfragen_ueberleben_grosse_altdebatte(tmp_path):
    store = _stadion_store(tmp_path)
    try:
        c = store._conn
        c.execute(
            "INSERT INTO council_sessions (ksinr, committee, session_date, session_time, "
            "location, fetched_at) VALUES (111, 'Ausschuss für Finanzen', '2026-09-30', '', '', '2026-12-01')"
        )
        # 60 ältere Debattenbeiträge an TOP 8 (24/0158), die ohne Kontingent alle 50 Plätze füllen.
        old_speeches = [
            (7000 + i, 102, i + 1, "speech", "8", f"Redner {i}",
             f"Diskussion zum Grundsatzbeschluss Stadionneubau Beitrag {i}.", None)
            for i in range(60)
        ]
        # Späte Einwohnerfrage + Antwort nach dem letzten Ratsbeschluss (ohne Beschluss-TOP).
        old_speeches.append((
            130442, 111, 1, "citizen_question", "4", "Brümann",
            "Einwohnerfrage zum Stadion-Sachstandsbericht und dem Normenkontrollverfahren beim OVG.",
            "Die Verwaltung bestätigt das anhängige Normenkontrollverfahren beim OVG.",
        ))
        c.executemany(
            "INSERT INTO council_speeches (id, ksinr, position, kind, top, speaker, text, answer, extracted_at) "
            "VALUES (?, ?, ?, ?, ?, ?, ?, ?, '2026-12-01')",
            old_speeches,
        )
        c.commit()
        matters.build(store)

        m = akte_suche.material(
            store, "Welche Einwohnerfragen gab es nach Juni 2026 zum Stadionneubau?",
            [{"id": 20947}], use_curated=True,
        )
        assert 130442 in {w["id"] for w in m["speeches"]}
    finally:
        store.close()


def test_focused_excerpt_zeitleiste_und_key_facts_spatenstich(tmp_path):
    store = _stadion_store(tmp_path)
    try:
        # Langer Mehr-Fragen-Bericht in 26/0944: späte Passagen (Frage 2, Frage 7) bleiben erreichbar.
        long_report = (
            "Anlass: Berichtsvorlage.\n"
            "Frage 1: Zusammensetzung der Kosten\n"
            + ("Allgemeiner Einleitungstext zum Stadionprojekt. " * 25)
            + "\nFrage 2: EU-Beihilferahmen\n"
            "Die erforderliche Investitionsbeihilfe beträgt 75.488.900 Euro. "
            "Betriebsbeihilfen bis 2039 liegen bei 3.525.000 Euro.\n"
            + ("Zwischenabschnitt zu sonstigen Details. " * 25)
            + "\nFrage 7: Gerichtsverfahren\n"
            "Gegen den Bebauungsplan 831 ist ein Normenkontrollverfahren beim "
            "Niedersächsischen Oberverwaltungsgericht anhängig."
        )
        store._conn.execute(
            "UPDATE council_templates SET raw_text = ? WHERE template_number = '26/0944'",
            (long_report,),
        )
        store._conn.commit()

        m = akte_suche.material(
            store, "Gibt es ein Normenkontrollverfahren gegen den Bebauungsplan 831?",
            [{"id": 20885}], use_curated=True,
        )
        tl = akte_suche.zeitleiste(m["decisions"], m["speeches"], m["press"], m["announced"])
        assert "Oberverwaltungsgericht" in tl

        # H1: Fremd-Presse (Stadionsingen, Marschweg) wird aus vorab geladenen Treffern entfernt.
        pre_press = store.presse_by_ids([3638, 3453, 3358])
        clean_press, _, _ = themenakten.filter_foreign_context(
            themenakten.STADION_KEY,
            "Wie ist der aktuelle Stand beim Stadionneubau?",
            press=pre_press,
            keep_press_ids={p["id"] for p in m["press"]},
        )
        assert [p["id"] for p in clean_press] == [3358]

        # key_facts bewahrt kuratierte PM „Neue Arena nimmt Gestalt an“ (p=3358) trotz fehlendem Titelwort „Stadion“.
        k = akte_suche.kern(
            store, [20947], "Wie ist der aktuelle Stand beim Stadionneubau?", use_curated=True,
        )
        kf = akte_suche.key_facts(
            store.get_decisions_by_ids([20947]),
            k["decisions"], k["press"], [], "2026-12-19",
            "Wie ist der aktuelle Stand beim Stadionneubau?",
        )
        assert kf is not None
        assert kf["latest"] is not None
        assert kf["latest"]["kind"] == "press"
        assert "Neue Arena" in kf["latest"]["title"]
    finally:
        store.close()


def test_r2_process_cache_invalidiert_bei_presse_update_und_os_replace(tmp_path):
    import os

    p1 = tmp_path / "db1.sqlite"
    p2 = tmp_path / "db2.sqlite"
    s1 = CouncilStore(str(p1))
    try:
        c = s1._conn
        c.execute(
            "INSERT INTO council_sessions (ksinr, committee, session_date, session_time, "
            "location, fetched_at) VALUES (1, 'Rat', '2026-06-01', '', '', '2026-12-01')"
        )
        c.execute(
            "INSERT INTO council_decisions (id, ksinr, position, item_number, title, "
            "template_number, kind, outcome) VALUES (20947, 1, 1, '1', "
            "'Stadionneubau Maastrichter Straße', '26/0396', 'decision', 'accepted')"
        )
        c.execute(
            "INSERT INTO council_press (id, url, title, date, text, fetched_at) "
            "VALUES (100, 'https://example.org/p100', 'Stadion-Neubau startet', "
            "'2026-06-02', 'Stadion-Neubau an der Maastrichter Straße.', '2026-12-01')"
        )
        c.commit()
        matters.build(s1)
        # Materialisierte Tabellen leeren, damit load_dossier den Read-Only-Cache nutzt.
        c.execute("DELETE FROM council_curated_dossier_matters")
        c.execute("DELETE FROM council_curated_dossier_items")
        c.commit()

        sc1 = themenakten.load_dossier(s1, themenakten.STADION_KEY, allow_compute=True)
        assert sc1 is not None
        assert [iid for (t, iid) in sc1.extra_items if t == "press"] == [100]

        # 1) Neue Pressemitteilung ohne Änderung an council_matters.built_at
        c.execute(
            "INSERT INTO council_press (id, url, title, date, text, fetched_at) "
            "VALUES (200, 'https://example.org/p200', 'Stadion-Neubau: Richtfest', "
            "'2026-10-02', 'Stadion-Neubau an der Maastrichter Straße.', '2026-12-01')"
        )
        c.commit()
        sc2 = themenakten.load_dossier(s1, themenakten.STADION_KEY, allow_compute=True)
        assert sc2 is not None
        assert sorted(iid for (t, iid) in sc2.extra_items if t == "press") == [100, 200]
    finally:
        s1.close()

    # 2) os.replace() tauscht die Datei am selben Pfad (anderer Inhalt, gleiches built_at).
    s2 = CouncilStore(str(p2))
    try:
        c2 = s2._conn
        c2.execute(
            "INSERT INTO council_sessions (ksinr, committee, session_date, session_time, "
            "location, fetched_at) VALUES (2, 'Rat', '2024-04-15', '', '', '2026-12-01')"
        )
        c2.execute(
            "INSERT INTO council_decisions (id, ksinr, position, item_number, title, "
            "template_number, kind, outcome) VALUES (19127, 2, 1, '1', "
            "'Stadionneubau Maastrichter Straße', '24/0158', 'decision', 'accepted')"
        )
        c2.commit()
        matters.build(s2)
        c2.execute("DELETE FROM council_curated_dossier_matters")
        c2.execute("DELETE FROM council_curated_dossier_items")
        c2.commit()
    finally:
        s2.close()

    os.replace(p2, p1)
    s3 = CouncilStore(str(p1))
    try:
        sc3 = themenakten.load_dossier(s3, themenakten.STADION_KEY, allow_compute=True)
        assert sc3 is not None
        assert {m["key"] for m in sc3.matters.values()} == {"v:24/0158"}
    finally:
        s3.close()


def test_r3_erhaelt_p250_bei_fremder_frage_und_filtert_exclude_matter_keys(tmp_path):
    store = _stadion_store(tmp_path)
    try:
        c = store._conn
        c.execute(
            "INSERT INTO council_decisions (id, ksinr, position, item_number, title, "
            "template_number, kind, outcome) VALUES (40001, 108, 99, '99', "
            "'Förderung Klärschlammbeckensanierung Allgemein', '26/0800', 'decision', 'accepted')"
        )
        c.execute(
            "INSERT INTO council_press (id, url, title, date, text, fetched_at) "
            "VALUES (250, 'https://example.org/p250', "
            "'1,2 Millionen Euro Förderung für Klärschlammbeckensanierung an Maastrichter Straße', "
            "'2026-06-09', 'NBank fördert die Sanierung.', '2026-12-01')"
        )
        c.commit()
        matters.build(store)

        # R3a: Eigenständige Nicht-Stadion-Frage ohne Überschneidung behält Titeltreffer p=250.
        m_ks = akte_suche.material(
            store, "Förderung Klärschlammbeckensanierung", [{"id": 40001}], use_curated=True,
        )
        assert not m_ks.get("curated")
        assert 250 in {p["id"] for p in m_ks["press"]}

        # R3b: filter_foreign_context berücksichtigt exclude_matter_keys (v:25/0872 Baumschutz).
        cands = [
            {"id": 21871, "template_number": "25/0872", "title": "Bürgerbegehren - Entscheidung über die Zulässigkeit"},
            {"id": 21118, "template_number": "26/0399", "title": "Bürgerbegehren - Prüfung der Vorabentscheidung"},
        ]
        _, decs_clean, _ = themenakten.filter_foreign_context(
            themenakten.STADION_KEY,
            "Warum wurde das Bürgerbegehren zum Stadionneubau als unzulässig eingestuft?",
            decisions=cands,
            keep_decision_ids={21118},
        )
        assert [d["id"] for d in decs_clean] == [21118]
    finally:
        store.close()


def test_h5a_latest_topic_context_bevorzugt_angenommen_am_selben_tag_und_bewahrt_ablehnung():
    from council import qa

    ctx = [
        {"id": 20987, "session_date": "2026-06-01", "committee": "Rat", "outcome": "rejected",
         "title": "Stadionneubau erst nach EU-Rückmeldung", "score": 0.90},
        {"id": 20949, "session_date": "2026-06-01", "committee": "Rat", "outcome": "accepted",
         "title": "Ausfallbürgschaft der Stadt für die Stadion GmbH", "score": 0.88},
        {"id": 20947, "session_date": "2026-06-01", "committee": "Rat", "outcome": "accepted",
         "title": "Stadionneubau Maastrichter Straße - Beschluss", "score": 0.85},
    ]
    ordered, latest = qa.latest_topic_context(
        ctx, "Was hat der Rat zuletzt zum Stadionneubau beschlossen?",
    )
    assert latest is not None
    assert latest["id"] == 20947
    assert latest["outcome"] == "accepted"
    # Abgelehnter Gegenantrag bleibt als abgelehnt im Kontext erhalten.
    by_id = {d["id"]: d for d in ordered}
    assert 20987 in by_id
    assert by_id[20987]["outcome"] == "rejected"


def test_h4a_seltene_vorlagen_zieht_keine_fremden_altvorlagen_auf_vorgeschichte(tmp_path):
    from council import qa

    store = _stadion_store(tmp_path)
    try:
        # 15 sachfremde Alt-Vorlagen mit dem Allerweltswort „Vorgeschichte“ im Volltext.
        store._conn.executemany(
            "INSERT INTO council_templates (kvonr, template_number, title, raw_text, status, fetched_at) "
            "VALUES (?, ?, ?, ?, 'ok', '2026-12-01')",
            [
                (900 + i, f"10/{i:04d}", f"Sperrzeiten Gaststätten {i}",
                 f"Zur Vorgeschichte dieser Regelung in Fall {i}.", )
                for i in range(15)
            ],
        )
        store._conn.commit()
        assert qa.seltene_vorlagen_fuer(
            store, "Was war die Vorgeschichte zum Stadionneubau mit Machbarkeitsstudie?",
        ) == []
    finally:
        store.close()


def test_focused_excerpt_bewahrt_2200_anfang_und_antwort_zu_frage_passagen():
    lead_block = (
        "Anlass: Berichtsvorlage.\n"
        "Antwort zu Frage 1:\n"
        + ("Einleitung zum Festpreis von 57.339.000 Euro. " * 40)
        + "Die Altlastenrückstellung beträgt 8,7 Millionen Euro.\n"
    )
    tail_block = (
        "Antwort zu Frage 2:\n"
        "Die Investitionsbeihilfe beträgt 75.488.900 Euro und Betriebsbeihilfen laufen bis 2039.\n"
        "Frage 5: Haftung und Haushaltswirkung?\n"
        "Antwort zu Frage 5:\n"
        "Für 2027 wird ein Jahresfehlbetrag von 991.500 Euro geplant.\n"
        "Frage 6: Mittelabfluss?\n"
        "Antwort zu Frage 6:\n"
        "Abgerufen wurden 2.704.870 Euro; laut Zahlungsplan fließen 5.483.000 Euro ab.\n"
        "Frage 7: Rechtliche Risiken?\n"
        "Antwort zu Frage 7:\n"
        "Das Normenkontrollverfahren hat keine automatische aufschiebende Wirkung.\n"
    )
    text = lead_block + tail_block
    ex = themenakten.focused_excerpt(
        text,
        "Wie hoch sind die Gesamtkosten, die EU-Beihilfe und die Bürgschaft für den Stadionneubau?",
        lead_chars=2200, match_chars=4400, max_chunks=16,
    )
    assert "8,7 Millionen Euro" in ex
    assert "75.488.900 Euro" in ex
    assert "991.500 Euro" in ex
    assert "2.704.870 Euro" in ex
    assert "5.483.000 Euro" in ex
