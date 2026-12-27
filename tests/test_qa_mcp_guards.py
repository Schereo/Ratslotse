"""Regression guards for MCP whats_new, video-result session fallback,
rare proper-noun template lookup, latest_topic relevance guard and scope hints."""
from __future__ import annotations

import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from council import mcp_tools, qa  # noqa: E402
from council.store import CouncilStore  # noqa: E402


def _seed_session_with_video(store: CouncilStore) -> None:
    store._conn.execute(  # noqa: SLF001
        "INSERT INTO council_sessions (ksinr, committee, session_date, session_time, location, fetched_at) "
        "VALUES (4712, 'Rat', '2026-11-30', '18:00', 'PFL', '2026-11-30T10:00:00')"
    )
    store._conn.execute(  # noqa: SLF001
        "INSERT INTO council_agenda_items (ksinr, item_number, title, template_number, kvonr, is_public) "
        "VALUES (4712, 'Ö 10.1', 'Haushalt 2027 Eckdaten', '26/0835', 260835, 1)"
    )
    store._conn.execute(  # noqa: SLF001
        "INSERT INTO council_templates (kvonr, template_number, title, kind, raw_text, status, fetched_at) "
        "VALUES (260835, '26/0835', 'Haushalt 2027 Eckdaten', 'Beschlussvorlage', "
        "'Eckdaten des Haushalts 2027.', 'ok', '2026-11-25T10:00:00')"
    )
    store.save_video_results(4712, "vid123", "test-model", [{
        "item_number": "10.1",
        "outcome": "accepted",
        "vote": "majority",
        "no_votes": 5,
        "abstentions": 2,
        "quote": "Mehrheitlich angenommen bei 5 Gegenstimmen und 2 Enthaltungen.",
        "video_seconds": 1200,
    }])
    store._conn.commit()  # noqa: SLF001


def test_mcp_whats_new_und_suchhinweis(tmp_path):
    store = CouncilStore(tmp_path / "council.sqlite")
    try:
        _seed_session_with_video(store)
        res = json.loads(mcp_tools.ausfuehren(
            store, "whats_new", {"since": "2026-11-23"}, "https://ratslotse.example"
        ))
        assert len(res["sessions"]) == 1
        assert res["sessions"][0]["ksinr"] == 4712
        assert res["sessions"][0]["video_results"][0]["outcome"] == "angenommen"
        assert res["sessions"][0]["video_results"][0]["provisional"] is True
        assert res["templates"][0]["template_number"] == "26/0835"
        assert res["decisions"] == []
        assert "Protokoll" in res["note"]

        empty = json.loads(mcp_tools.ausfuehren(
            store, "search_decisions", {"date_from": "2026-11-23"}, "https://ratslotse.example"
        ))
        assert empty["results"] == []
        assert "whats_new" in empty["hint"]
    finally:
        store.close()


def test_video_ergebnisse_in_protokollloser_ratssitzung(tmp_path):
    store = CouncilStore(tmp_path / "council.sqlite")
    try:
        _seed_session_with_video(store)
        sitz = qa.finde_sitzungen(store, "Was wurde in der letzten Ratssitzung beschlossen?")
        assert sitz and sitz[0]["ksinr"] == 4712
        assert len(sitz[0]["video_results"]) == 1
        block = qa._sitzungen_block(sitz)  # noqa: SLF001
        assert "vorläufig" in block.lower()
        assert "Haushalt 2027 Eckdaten" in block
        assert "angenommen" in block
        leer = qa.sitzungs_leer_text(sitz)
        assert "vorläufige" in leer
    finally:
        store.close()


def test_seltene_eigennamen_finden_vorlage(tmp_path):
    store = CouncilStore(tmp_path / "council.sqlite")
    try:
        store._conn.execute(  # noqa: SLF001
            "INSERT INTO council_templates (kvonr, template_number, title, kind, raw_text, status, fetched_at) "
            "VALUES (7331, '09/0203', 'Geplantes Parkhaus Amalienstraße', 'Antrag', "
            "'Gutachten des Ingenieurbüros Dr. Schwerdhelm & Tjardes.', 'ok', '2026-01-01T00:00:00')"
        )
        store._conn.commit()  # noqa: SLF001
        hits = qa.seltene_vorlagen_fuer(store, "Gibt es Unterlagen zu Schütter, Schwerdhelm & Wolters?")
        assert [h["template_number"] for h in hits] == ["09/0203"]
        assert qa.seltene_vorlagen_fuer(store, "Was wurde zur Stadt Oldenburg beschlossen?") == []
    finally:
        store.close()


def test_latest_topic_context_schuetzt_gegen_themenfremde_neuzugaenge():
    topic_ok = {"id": 20462, "session_date": "2025-09-29", "outcome": "accepted",
                "title": "Projekt Nachtkultur", "summary": "Konzept Nachtkultur", "score": 0.72}
    topic_report = {"id": 20992, "session_date": "2026-06-16", "outcome": "noted",
                    "title": "Zwischenbericht Nachtkultur", "summary": "Bericht Nachtkultur", "score": 0.76}
    off_topic = {"id": 22102, "session_date": "2026-11-02", "outcome": "accepted",
                 "title": "Benennung der Mitglieder in den Gremien", "summary": "Sainte-Laguë", "score": 0.24}

    ordered, latest = qa.latest_topic_context(
        [topic_report, topic_ok, off_topic],
        "Was hat der Rat zuletzt zu nachtbürgermeister beschlossen?",
        "Nachtbürgermeister Nachtkultur",
    )
    assert latest is not None and latest["id"] == 20462
    assert ordered[0]["id"] == 20462

    # Nur thematisch passende Berichte + themenfremder angenommener Beschluss:
    # der themenfremde darf NIE als neueste echte Entscheidung nach vorn.
    ordered2, latest2 = qa.latest_topic_context(
        [topic_report, off_topic],
        "Was hat der Rat zuletzt zu nachtbürgermeister beschlossen?",
        "Nachtbürgermeister Nachtkultur",
    )
    assert latest2 is None
    assert ordered2[0]["id"] == 20992
    msgs, _ = qa._answer_messages(  # noqa: SLF001
        "Was hat der Rat zuletzt zu nachtbürgermeister beschlossen?",
        ordered2,
        latest_override=latest2,
    )
    assert "Der ERSTE Kontext-Eintrag [22102]" not in msgs[0]["content"]
    assert "kein angenommener oder abgelehnter Beschluss" in msgs[0]["content"]


def test_zuletzt_with_a_subject_never_calls_the_best_match_the_newest():
    """"Zuletzt zum Hallenbad in Eversten" (12/2026): the hits came in order of
    relevance, the prompt called the first one the newest decision."""
    ort = {"id": "eversten", "name": "Eversten", "kind": "local_area", "aliases": ("Everstener Moor",)}
    frage = "Was wurde zuletzt zum Hallenbad in Eversten beschlossen?"
    alt = {"id": 1, "session_date": "2022-09-07", "outcome": "accepted", "score": 0.8,
           "title": "Hallenbad Eversten: Sanierung"}
    neu = {"id": 2, "session_date": "2026-09-30", "outcome": "accepted", "score": 0.6,
           "title": "Hallenbad: Betrieb"}
    fremd = {"id": 3, "session_date": "2026-10-26", "outcome": "accepted", "score": 0.4,
             "title": "Radweg in Eversten"}

    assert not qa.latest_without_subject(ort, frage)
    assert qa.latest_without_subject(ort, "Welche Entscheidungen wurden zuletzt für das Everstener Moor getroffen?")
    ordered, latest = qa.latest_topic_context([alt, neu, fremd], frage, "Hallenbad", place=ort)
    assert latest is not None and latest["id"] == 2 and ordered[0]["id"] == 2

    msgs, _ = qa._answer_messages(frage, [alt, neu, fremd], typ="place")  # noqa: SLF001
    assert "NICHT nach Datum" in msgs[0]["content"]
    assert "ermittelte neueste echte Entscheidung" not in msgs[0]["content"]


def test_ausserhalb_block_buergerservice_und_meta():
    assert "oldenburg.de" in qa.ausserhalb_block("Wie kann ich einen Personalausweis beantragen?")
    assert "oldenburg.de" in qa.ausserhalb_block("Wo kann ich mich in Oldenburg ummelden?")
    assert qa.ausserhalb_block("Was wurde im Rat zum Bürgerbüro beschlossen?") == ""
    assert qa.ausserhalb_block("Wie viel kostet das neue Stadion?") == ""
