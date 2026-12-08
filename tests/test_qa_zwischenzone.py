"""Guards for Paket 1: Zwischenzone (current templates before protocol arrival),
direct template_number lookup, committee abbreviations, and privacy."""
from __future__ import annotations

from datetime import date, timedelta

from council import qa
from council.store import CouncilStore


def _store_zwischenzone(tmp_path) -> CouncilStore:
    store = CouncilStore(tmp_path / "z.sqlite")
    gestern = (date.today() - timedelta(days=3)).isoformat()
    morgen = (date.today() + timedelta(days=3)).isoformat()
    alt = (date.today() - timedelta(days=40)).isoformat()
    with store._conn:
        for ksinr, committee, tag in (
            (10, "Ausschuss für Finanzen und Beteiligungen", gestern),
            (11, "Betriebsausschuss Eigenbetrieb Gebäudewirtschaft und Hochbau", morgen),
            (12, "Betriebsausschuss Abfallwirtschaftsbetrieb", gestern),
            (13, "Rat", alt),
        ):
            store._conn.execute(
                "INSERT INTO council_sessions (ksinr, committee, session_date, "
                "session_time, location, fetched_at) VALUES (?, ?, ?, '17:00', 'Rathaus', '')",
                (ksinr, committee, tag),
            )
        # Public current templates without decisions yet + one non-public template
        for kvonr, nr, title, text in (
            (100, "26/0916", "Sitzungstermine 2027 - Ausschuss für Finanzen und Beteiligungen",
             "Bericht:\nFür 2027 sind vorgesehen: Mittwoch, 3. Februar."),
            (101, "26/0874", "Sitzungstermine 2027 - Betriebsausschuss Eigenbetrieb Gebäudewirtschaft und Hochbau",
             "Bericht:\nFür 2027 sind vorgesehen: Donnerstag, 4. Februar."),
            (102, "26/0999", "Vertrauliche Grundstücksvergabe 2027",
             "Sachverhalt:\nNichtöffentlicher Inhalt."),
            (103, "22/0730/1", "Grundsatzbeschluss für die Vergabe städtischer Wohnbaugrundstücke",
             "Sachverhalt:\nVergabekriterien für Wohnbaugrundstücke in Oldenburg."),
        ):
            store._conn.execute(
                "INSERT INTO council_templates (kvonr, template_number, title, kind, "
                "raw_text, status, fetched_at) VALUES (?, ?, ?, 'Bericht', ?, 'ok', datetime('now'))",
                (kvonr, nr, title, text),
            )
        for ksinr, item_nr, title, nr, kvonr, is_pub in (
            (10, "Ö 15", "Sitzungstermine 2027 - AFB", "26/0916", 100, 1),
            (11, "Ö 11", "Sitzungstermine 2027 - EGH", "26/0874", 101, 1),
            (10, "N 1", "Vertrauliche Grundstücksvergabe 2027", "26/0999", 102, 0),
        ):
            store._conn.execute(
                "INSERT INTO council_agenda_items (ksinr, item_number, title, "
                "template_number, kvonr, is_public) VALUES (?, ?, ?, ?, ?, ?)",
                (ksinr, item_nr, title, nr, kvonr, is_pub),
            )
        store._conn.execute(
            "INSERT INTO council_decisions (ksinr, position, item_number, kind, "
            "title, template_number, outcome) VALUES (13, 0, 'Ö 8', 'decision', "
            "'Grundsatzbeschluss Wohnbaugrundstücke', '22/0730/1', 'accepted')"
        )
    return store


def test_zwischenzone_excludes_non_public_and_embeddings_include_undecided(tmp_path):
    store = _store_zwischenzone(tmp_path)
    try:
        # Privacy: non-public agenda item 26/0999 must never appear in Zwischenzone.
        offen = store.aktuelle_vorlagen_ohne_beschluss()
        nrs = {r["template_number"] for r in offen}
        assert {"26/0916", "26/0874"} <= nrs
        assert "26/0999" not in nrs

        # Embeddings: undecided templates (26/0916, 26/0874) must be included too.
        embed_nrs = {r["template_number"] for r in store.vorlagen_missing_embeddings()}
        assert {"26/0916", "26/0874", "22/0730/1"} <= embed_nrs

        # Multi-committee Zwischenzone lookup finds both AFB and EGH templates.
        found = qa.finde_aktuelle_vorlagen(
            store, "Welche Termine 2027 haben AFB und EGH festgelegt?",
            "Sitzungstermine 2027 AFB EGH",
        )
        assert {v["template_number"] for v in found} == {"26/0916", "26/0874"}
    finally:
        store.close()


def test_direkte_vorlagen_lookup_and_unclear_override(tmp_path):
    store = _store_zwischenzone(tmp_path)
    try:
        # Valid numbers resolve; month/year 10/2026 is rejected by DB validation.
        assert qa.vorlagennummern_in_frage("Stand 10/2026 und Vorlage 22/0730/1") == ["10/2026", "22/0730/1"]
        hits = qa.direkte_vorlagen(store, "Stand 10/2026 und Vorlage 22/0730/1")
        assert [h["template_number"] for h in hits] == ["22/0730/1"]
        assert len(hits[0]["decision_ids"]) == 1
        assert qa.rueckfrage_noetig({"unklar": True}, vorlagen=hits) is False

        # Template without decision still resolves cleanly.
        neu = qa.direkte_vorlagen(store, "Was steht in 26/0916?")
        assert [h["template_number"] for h in neu] == ["26/0916"]
        assert neu[0]["decision_ids"] == []
    finally:
        store.close()


def test_committee_abbreviations_and_short_dates(tmp_path):
    store = _store_zwischenzone(tmp_path)
    try:
        assert qa._datum_in_frage("Wirtschaftsplan des EGH vom 3.12 einmal zusammen") == (None, "-12-03")
        assert qa._datum_in_frage("Was kostet das, 3.5 Millionen?") == (None, None)

        sitz = qa.finde_sitzungen(store, "Wann war der letzte AWB?")
        assert len(sitz) == 1
        assert "Abfallwirtschaftsbetrieb" in sitz[0]["committee"]

        # Topic + time range must not hijack into session lookup.
        assert qa.finde_sitzungen(store, "Was hat der AWB im letzten Jahr zu Sperrmüll beschlossen?") == []
    finally:
        store.close()


def test_zwischenzone_greift_nicht_bei_jeder_themenfrage(tmp_path):
    """Ohne Sitzungs- oder Gremiumsanker nur bei einer Frage nach Aktuellem —
    sonst traf die Zwischenzone 82 von 170 Eval-Fragen und setzte jedes Mal
    „solide“ (07.12.2026). Und ein Titelwort zählt nur als Anfang eines
    Kompositums: „schule“ steckt in „Flötenteichschule“, ist aber kein Treffer."""
    store = _store_zwischenzone(tmp_path)
    try:
        # Historische Themenfrage ohne Aktualitätssignal: keine Zwischenzone.
        assert qa.finde_aktuelle_vorlagen(store, "Was sagte die SPD zu den Sitzungsterminen?") == []
        # Dieselbe Sache als Frage nach Aktuellem: Treffer, aber ohne Anker.
        aktuell = qa.finde_aktuelle_vorlagen(store, "Welche Sitzungstermine sind geplant?")
        assert {v["template_number"] for v in aktuell} == {"26/0916", "26/0874"}
        assert not any(v["anchored"] for v in aktuell)
        # Mit genanntem Gremium: verankert, trägt also die Beleglage.
        afb = qa.finde_aktuelle_vorlagen(store, "Sitzungstermine 2027 des AFB")
        assert [v["template_number"] for v in afb] == ["26/0916"]
        assert afb[0]["anchored"] is True
        # Kompositum: nur der Anfang zählt.
        assert qa._wort_trifft_titel("haushaltsentwurf", ["haushalt"])
        assert not qa._wort_trifft_titel("floetenteichschule", ["schule"])
    finally:
        store.close()


def test_vorlagen_ohne_beschluss_bekommen_marker_und_karte(tmp_path):
    """Marker im Kontext und Karte in den Belegen müssen dieselbe Nummer
    tragen — das Frontend ordnet „[A3]“ über die Nummer der Karte zu. Ohne
    Marker stand „Laut Vorlage 26/0916“ ohne Fußnote da (Tim, 08.12.2026)."""
    store = _store_zwischenzone(tmp_path)
    try:
        zone = qa.finde_aktuelle_vorlagen(store, "Sitzungstermine 2027 des AFB")
        belege = qa.vorlagen_als_belege([], zone, start=2)  # zwei Anlagen davor
        assert [(b["nr"], b["template_number"]) for b in belege] == [(3, "26/0916")]
        assert belege[0]["url"] and "100" in belege[0]["url"]  # kvonr der Vorlage
        assert "[A3] Vorlage 26/0916" in qa.aktuelle_vorlagen_block(zone)
    finally:
        store.close()
