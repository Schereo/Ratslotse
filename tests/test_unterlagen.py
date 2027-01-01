"""Unterlagen als eigene Schicht (docs/plan-vorlagen-aufbereiten.md, PR 6):
Kennung, Steckbrief, Seiten, Art — und dass das Neu-Einlesen nichts verliert."""
from __future__ import annotations

import json
import pathlib
import re

from datetime import date, timedelta

from council import document_types, motions, unterlagen_seiten as us
from council.scraper import AgendaItem, CouncilSession
from council.store import CouncilStore

URL = "https://buergerinfo.oldenburg.de/getfile.php?id={}&type=do"


def _sitzung(anlagen):
    tag = (date.today() + timedelta(days=5)).isoformat()
    punkt = AgendaItem(item_number="Ö 13.2", title="Beratende Mitglieder", template_number="26/0796",
                       kvonr=None, is_public=True, anlagen=anlagen)
    return CouncilSession(ksinr=4709, committee="Rat", session_date=tag, session_time="18:00",
                          location="PFL", agenda_items=[punkt])


def test_sitzung_zweimal_einlesen_verliert_weder_kennung_noch_text_noch_steckbrief(tmp_path):
    store = CouncilStore(tmp_path / "council.sqlite")
    try:
        anlagen = [{"label": "Vorlage", "url": URL.format(315090)},
                   {"label": "2026-10-31 Reduzierung Anzahl beratende Mitglieder", "url": URL.format(315835)}]
        store.save_session(_sitzung(anlagen))
        store.set_punkt_anlagentext(URL.format(315835), "Fraktion Bündnis 90/Die Grünen\nÄnderungsantrag zu TOP 13.2")
        store.save_document_profile(315835, "amendment", applicants=["Grüne"], n_pages=2)
        store.save_session(_sitzung(anlagen))   # der nächste Abgleich
        r = store._conn.execute(
            "SELECT document_id, raw_text FROM council_agenda_attachments WHERE url = ?",
            (URL.format(315835),)).fetchone()
        assert r["document_id"] == 315835
        assert "Änderungsantrag" in r["raw_text"]
        docs = store.item_documents(4709, "Ö 13.2")
        assert [(d["document_id"], d["doc_type"]) for d in docs] == [(315835, "amendment")]
        assert docs[0]["applicants"] == ["Grüne"]
    finally:
        store.close()


def test_an_amendment_written_after_a_session_is_not_counted_there(tmp_path):
    """The stations of a template share their documents. The committee met on
    the 14th, the council on the 21st, and every paper hangs at the council
    only — also what the committee had voted on."""
    letters = {
        1: ("Änderungsantrag FDP", "Datum: 21.12.2026\nÄnderungsantrag für die Sitzung des Rates am 21. Dezember 2026"),
        2: ("Änderungsantrag SPD", "Oldenburg, den 11.12.2026\nSitzungen am 14.12.2026 und am 21.12.2026"),
        3: ("Änderungsantrag CDU", "15. Dezember 2026\nÄnderungsantrag für die Ratssitzung"),   # voted on in the committee
        4: ("Änderungsantrag Volt", "Oldenburg, 16.12.2026\nwie unser Änderungsantrag zum Ausschuss am 14.12.2026"),
        5: ("Änderungsantrag BSW", "Änderungsantrag für die Sitzung des Rates am\n21.12.2026\nsowie danach"),
        6: ("Änderungsantrag Grüne", "Oldenburg, den 2026-12-17\nder in der Sitzung des AFB am 14.12.26 ergänzt wurde"),
        7: ("Änderungsantrag Linke", "Oldenburg, 18.12.2026\nÄnderungsantrag")}   # the committee had a paper of that name
    store = CouncilStore(tmp_path / "council.sqlite")
    try:
        for ksinr, day, papers in ((1, "2026-12-14", {17: "Änderungsantrag Linke"}),
                                   (2, "2026-12-21", {n: label for n, (label, _) in letters.items()})):
            session = _sitzung([{"label": label, "url": URL.format(n)} for n, label in papers.items()])
            session.ksinr, session.session_date = ksinr, day
            store.save_session(session)
        for n, (_, text) in letters.items():
            store.set_punkt_anlagentext(URL.format(n), text)
        with store._conn:
            store._conn.execute("INSERT INTO council_decisions (ksinr, position, kind, parent_item, title, factions, outcome) "
                                "VALUES (1, 1, 'subvote', '13.2', 'Änderungsantrag der CDU-Fraktion', '[\"CDU\"]', 'rejected')")
        listed = {k: sorted(a["label"].split()[1] for a in store.item_amendments(k, "Ö 13.2")) for k in (1, 2)}
        assert listed == {1: ["BSW", "CDU", "Linke", "SPD", "Volt"], 2: ["BSW", "CDU", "FDP", "Grüne", "Linke", "SPD", "Volt"]}
        assert [store.amendment_summary(k, "Ö 13.2")[0] for k in (1, 2)] == [5, 7]
        # A day it cannot read is no day at all — not the next one in the text.
        assert motions.written_on("Oldenburg, 12. Dez. 26\nSitzung des Rates\n21.12.2026") is None
        # A vote that names a member but no party can have been about it.
        vote = {"title": "Änderungsantrag von Ratsherr Muster: Förderung", "factions": []}
        day = ("Oldenburg, 18.12.2026", ["SPD"], "2026-12-14", "2026-12-21")
        assert [motions.came_later(*day, votes) for votes in ([], [vote])] == [True, False]
    finally:
        store.close()


def test_questions_of_residents_show_the_subject_never_the_name(tmp_path):
    """The city sometimes puts the surname into the file label, and a question
    that quotes a motion was stored as one — with a council group as its sender."""
    store = CouncilStore(tmp_path / "council.sqlite")
    try:
        files = [{"label": "Einwohnerfrage 2 Mustermann", "url": URL.format(2)},
                 {"label": "Einwohnerfrage 1", "url": URL.format(1)}]
        session = _sitzung([])
        session.agenda_items = [AgendaItem(item_number="Ö 5", title="Einwohnerfragestunde", template_number=None,
                                           kvonr=None, is_public=True, anlagen=files)]
        store.save_session(session)
        store.set_punkt_anlagentext(URL.format(1), "Name: Einwohnerfrage 1\nBetreff der Frage: Stadionneubau\n\n"
                                    "1. Frage: Was hieße der Beschlussantrag der Gruppe „Zukunft Oldenburg“?")
        store.save_document_profile(1, "motion")
        expected = ["Einwohnerfrage 1: Stadionneubau", "Einwohnerfrage 2"]
        docs = store.item_documents(4709, "Ö 5")
        assert [(d["label"], d["doc_type"], d["applicants"]) for d in docs] == [(x, "other", []) for x in expected]
        assert [a["label"] for a in store.agenda_items(4709)[0]["anlagen"]] == expected
    finally:
        store.close()


def test_file_names_of_question_times_never_reach_the_database(tmp_path):
    """Scraper for the new ones, a one-time migration for the stock — so the
    change mail, the MCP server and „Frag den Rat" cannot show a surname."""
    from bs4 import BeautifulSoup

    from council.scraper import CouncilScraper

    html = ("<table><tr class='smc-t-r-l'><td class='tofnum'>Ö 5</td><td class='tobetreff'><a href='#'>{}</a></td>"
            "<td><a href='getfile.php?id=9&type=do' title='x'>EWF Mustermann (003) geschwärzt</a></td></tr></table>")
    def files(title):
        items = CouncilScraper(delay=0)._parse_agenda(BeautifulSoup(html.format(title), "html.parser"))
        return [f["label"] for i in items for f in i.anlagen]
    assert files("Einwohnerfragestunde") == ["Einwohnerfrage"]
    assert files("Ablauf Einwohnerfragestunde (CDU-Fraktion) - Beschlussantrag") == ["EWF Mustermann (003) geschwärzt"]

    db = tmp_path / "council.sqlite"
    store = CouncilStore(db)
    session = _sitzung([])
    session.agenda_items = [AgendaItem(item_number="Ö 5", title="Einwohnerfragestunde", template_number="",
                                       anlagen=[{"label": "EWF Mustermann", "url": URL.format(9)}])]
    store.save_session(session)
    raw = json.dumps([{"title": "Einwohnerfragestunde", "anlagen": [{"label": "EWF Mustermann", "url": URL.format(9)}]}])
    with store._conn:
        store._conn.execute("DELETE FROM council_migration_marks WHERE marke = 'question_files_neutral'")
        store._conn.execute("INSERT INTO agenda_snapshots (ksinr, agenda_hash, items_json, created_at) "
                            "VALUES (4709, 'h', ?, '2026-12-01')", (raw,))
    store.close()
    store = CouncilStore(db)
    try:
        assert store.top_anlagen(4709)[0]["label"] == "Einwohnerfrage"
        kept = store._conn.execute("SELECT agenda_hash, items_json FROM agenda_snapshots").fetchone()
        assert kept["agenda_hash"] == "h" and "Mustermann" not in kept["items_json"]
    finally:
        store.close()


def test_subject_of_a_question_carries_no_person():
    from council.citizen_questions import subject

    assert subject("Betreff der Frage:\nLärmschutz\nam Schlossplatz\n\n1. Frage: Wann?") == "Lärmschutz am Schlossplatz"
    assert subject("Betreff: Bezahlkarte 1. Frage: Wann?") == "Bezahlkarte"
    assert subject("Betreff der Frage:\n\nGeschlechtsspezifische Gewalt\n\n1. Frage: Wann?") == "Geschlechtsspezifische Gewalt"
    assert subject("Betreff der Frage:\nName: Erika Mustermann\nAnschrift: Musterweg 1") is None
    assert subject("Betreff der Frage:\nStraße, Hausnummer: Musterweg 1") is None
    assert subject("Name: Erika Mustermann\nBetreff der Frage:\nErika Mustermann") is None
    assert subject("Name:\n\nErika Mustermann\nBetreff der Frage:\n\nEingabe MUSTERMANN zur Bezahlkarte\n") is None
    assert subject("Betreff: Lärm vor dem Haus Musterweg 1") is None
    assert subject("Betreff: Beschwerde von Frau Mustermann") is None
    assert subject("Betreff: Rückfrage an erika@example.org") is None


def test_text_of_a_question_is_kept_without_its_sender(tmp_path):
    """The form's head carries the name; „Frag den Rat" and the MCP server hand
    the text on. New texts and the stock lose it, a motion's text stays whole."""
    from council.citizen_questions import without_sender

    form = ("Einwohnerfrage für den Rat\n\nName:\n\nErika Mustermann\nStraße, Hausnummer: Musterweg 1\n"
            "Betreff der Frage:\n\nBezahlkarte\n\n1. Frage:\nWann kommt sie?\n2. Frage:\nWas kostet sie?\n\n"
            "Mit freundlichen Grüßen\nErika Mustermann")
    kept = "Betreff: Bezahlkarte\n1. Frage:\nWann kommt sie?\n2. Frage:\nWas kostet sie?"
    for closing in ("Mit freundlichem Gruß\nErika Mustermann", "Viele\nGrüße Erika Mustermann", "MfG\nMustermann"):
        assert without_sender(form.split("Mit freundlichen")[0] + closing) == kept
    for signed in ("Ich, Erika Mustermann, warte.", "MUSTERMANNS Frage", "Erika M."):
        assert without_sender(form.split("Mit freundlichen")[0] + signed) == ""
    short = "Name: Bo von der Höhe\nBetreff: Bäume\n1. Frage: Wann blühen die Bäume an der Höhle von der Bahn?\n"
    assert without_sender(short).startswith("Betreff: Bäume\n1. Frage")
    assert without_sender(short + "Bo Hoehe") == without_sender(short + "Bo") == ""
    for name, subject in (("Ayşe Yıldız", "Lärm bei Yıldız"), ("Ayşe Yıldız", "Lärm bei Yildiz"), ("Bo Groß", "Eingabe Bo"),
                          ("Bo Müller", "Muellers Hecke")):
        assert without_sender(f"Name: {name}\nBetreff: {subject}\n1. Frage: Wann?") in ("", "1. Frage: Wann?")
    db = tmp_path / "council.sqlite"
    store = CouncilStore(db)
    session = _sitzung([])
    session.agenda_items = [
        AgendaItem(item_number="Ö 5", title="Einwohnerfragestunde", template_number="",
                   anlagen=[{"label": f"Einwohnerfrage {n}", "url": URL.format(n)} for n in (1, 2, 3)]),
        AgendaItem(item_number="Ö 6", title="Antrag", template_number="", anlagen=[{"label": "Antrag", "url": URL.format(4)}])]
    store.save_session(session)
    assert store.set_punkt_anlagentext(URL.format(1), form) == kept
    assert store.set_punkt_anlagentext(URL.format(2), "Sehr geehrte Damen und Herren, ich, Erika Mustermann, frage") == ""
    assert store.set_punkt_anlagentext(URL.format(4), form) == form
    with store._conn:
        store._conn.execute("UPDATE council_agenda_attachments SET raw_text = ? WHERE url = ?", (form, URL.format(3)))
        store._conn.execute("DELETE FROM council_migration_marks WHERE marke = 'question_texts_without_sender'")
    store.close()
    store = CouncilStore(db)
    try:
        assert [a["raw_text"] for a in store.top_anlagen(4709)] == [kept, "", kept, form]
        assert store.item_documents(4709, "Ö 5")[0]["label"] == "Einwohnerfrage 1: Bezahlkarte"
    finally:
        store.close()


def test_questions_keep_the_number_of_the_city():
    from council.citizen_questions import neutral

    assert [f["label"] for f in neutral([{"label": "Einwohnerfrage 4"}, {"label": "Einwohnerfrage 3 Mustermann"}])] \
        == ["Einwohnerfrage 3", "Einwohnerfrage 4"]
    assert [f["label"] for f in neutral([{"label": "EWF Mustermann"}, {"label": "Einwohnerfrage 2"}])] \
        == ["Einwohnerfrage 1", "Einwohnerfrage 2"]


def test_art_aus_label_und_kopf():
    assert document_types.classify("Änderungsantrag CDU Geschäftsordnung") == "amendment"
    assert document_types.classify("Berichtsantrag FDP") == "report_request"
    assert document_types.classify("Dringlichkeitsantrag CDU Hauptsatzung") == "motion"
    assert document_types.classify("Synopse alt/neu") == "synopsis"
    assert document_types.classify("Satzung über die Erhebung von Gebühren") == "statute"
    assert document_types.classify("Planzeichnung") == "plan"
    assert document_types.classify("Vorlage") == "template"
    # Ö 13.2: Das Label sagt nichts, der Kopf alles.
    label = "2026-10-31 Reduzierung Anzahl beratende Mitglieder"
    assert document_types.classify(label) == "other"
    assert document_types.classify(label, "Fraktion Bündnis 90/Die Grünen\nÄnderungsantrag zu TOP 13.2") == "amendment"
    # Rangfolge: Anträge vor Satzungen, ein Änderungsantrag zur Satzung ist ein Antrag.
    assert document_types.classify("Änderungsantrag zur Satzung") == "amendment"
    assert document_types.rank("amendment") < document_types.rank("statute") < document_types.rank("other")
    # Die Antwort der Verwaltung auf einen Antrag ist kein Antrag (stand als „Antrag dazu").
    assert document_types.classify("Stellungnahme der Verwaltung zum Antrag der CDU-Fraktion") == "statement"
    assert document_types.classify("Beantwortung der Anfrage der SPD-Fraktion") == "statement"
    assert document_types.classify("2. Fraktionsschreiben zur Anfrage zum Rattenmonitoring") == "statement"
    assert not document_types.is_reply("Antrag der FDP auf Stellungnahme der Verwaltung")
    assert document_types.classify("Ursprungsantrag Unterbrechung Stadion") == "motion"


def test_lesestoff_steht_vor_dem_belegmaterial():
    """Die Nummern der Gegenlese-Liste laufen ohne Sprung durch den offenen Teil:
    Erst alles, was das Web als Lesestoff zeigt (``web/frontend/lib/unterlagen.ts``
    — ein Bericht gehört seit 11/2026 dazu), dann das Belegmaterial."""
    lesestoff = ("template", "amendment", "motion", "report_request", "synopsis", "statute", "statement", "report")
    beleg = ("objection_table", "audit_report", "plan", "presentation", "other")
    assert max(document_types.rank(a) for a in lesestoff) < min(document_types.rank(a) for a in beleg)
    ts = (pathlib.Path(__file__).resolve().parents[1] / "web/frontend/lib/unterlagen.ts").read_text()
    menge = re.search(r"const LESESTOFF = new Set\(\[([^\]]*)\]", ts).group(1)
    assert set(re.findall(r'"(\w+)"', menge)) == set(lesestoff), (
        "Lesestoff im Web und Reihenfolge im Backend laufen auseinander — "
        "council/document_types.py::ORDER und web/frontend/lib/unterlagen.ts::LESESTOFF gemeinsam ändern")


def test_vorlagenseiten_aus_dem_druckkopf():
    t = ("Beschlussvorschlag:\nText eins\n\nAusdruck vom: 22.10.2026\nSeite: 2/3\nText zwei\n"
         "Ausdruck vom: 22.10.2026\nSeite: 3/3\nText drei\n")
    off = us.template_page_offsets(t)
    assert off is not None and len(off) == 3 and off[0] == 0
    assert t[off[1]:].startswith("Ausdruck vom")
    assert us.page_of(off, t.index("Text zwei")) == 2
    assert us.page_of(off, t.index("Text drei")) == 3
    # Lückenhaft (Seite 2 fehlt) heißt: lieber kein Seitensprung als ein falscher.
    assert us.template_page_offsets("a\nSeite: 3/3\nb") is None


def test_seitenanker_ueberleben_die_bereinigung():
    seiten = ["Antrag der Fraktion\nWir bean-\ntragen folgende Änderung am Paragraphen", "",
              "Begründung: Die bisherige Regelung hat sich nicht bewährt und wird ersetzt."]
    gespeichert = ("Antrag der Fraktion Wir beantragen folgende Änderung am Paragraphen\n"
                   "Begründung: Die bisherige Regelung hat sich nicht bewährt und wird ersetzt.")
    off = us.anchor_offsets(seiten, gespeichert)
    assert off is not None and len(off) == 3
    assert gespeichert[off[2]:].startswith("Begründung")
    assert off[1] == off[2]   # die leere Seite erbt den Anfang der nächsten
    assert us.page_of(off, gespeichert.index("bewährt")) == 3
    assert us.anchor_offsets(seiten, "ein ganz anderer Text ohne jede Übereinstimmung mit den Seiten") is None


# --- Eine Stelle in einer Unterlage (Notiz-Verweis → „Im Chat fragen“) ------

SEITEN = ["Seite eins: Anlass", "Seite zwei: Kosten 4 Mio. €", "Seite drei: Zeitplan"]
TEXT = "\n".join(SEITEN)
OFFSETS = [0, len(SEITEN[0]) + 1, len(SEITEN[0]) + len(SEITEN[1]) + 2]


def test_eine_stelle_in_einer_anlage_ist_genau_ihre_seite(tmp_path):
    store = CouncilStore(tmp_path / "council.sqlite")
    try:
        store.save_anlagen(30078, [{"document_id": 312295, "label": "Anlage 1 Tarife", "url": URL.format(312295),
                                    "raw_text": TEXT, "status": "ok"}])
        store.save_document_profile(312295, "other", n_pages=3, page_offsets=OFFSETS)
        s = store.document_page(312295, 2)
        assert (s["kind"], s["label"], s["page"], s["n_pages"]) == ("attachment", "Anlage 1 Tarife", 2, 3)
        assert s["text"] == "Seite zwei: Kosten 4 Mio. €" and not s["whole"]
        # Eine Seite, die es nicht gibt, hat keinen Text — kein Raten.
        assert store.document_page(312295, 9)["text"] is None
        # Ohne Seite: der Anfang der ganzen Unterlage.
        ganz = store.document_page(312295, None)
        assert ganz["whole"] and "Zeitplan" in ganz["text"]
        # Eine Kennung, die keine Unterlage ist.
        assert store.document_page(999, 1) is None
    finally:
        store.close()


def test_ohne_seitengrenzen_oder_ohne_text_sagt_die_stelle_das(tmp_path):
    store = CouncilStore(tmp_path / "council.sqlite")
    try:
        store.save_anlagen(30078, [
            {"document_id": 1, "label": "ohne Steckbrief", "url": URL.format(1), "raw_text": TEXT, "status": "ok"},
            {"document_id": 2, "label": "Scan", "url": URL.format(2), "status": "listed"}])
        ohne = store.document_page(1, 2)
        assert ohne["whole"] and ohne["text"].startswith("Seite eins")
        scan = store.document_page(2, 1)
        assert scan["label"] == "Scan" and scan["text"] is None
    finally:
        store.close()


def test_vorlage_und_protokoll_sind_auch_unterlagen(tmp_path):
    store = CouncilStore(tmp_path / "council.sqlite")
    try:
        store.save_vorlage({"kvonr": 30078, "template_number": "26/0622", "title": "VBN-Tarifanpassung",
                            "document_id": 312296, "document_url": URL.format(312296), "raw_text": TEXT})
        store.save_document_profile(312296, "template", n_pages=3, page_offsets=OFFSETS)
        v = store.document_page(312296, 3)
        assert (v["kind"], v["label"], v["text"]) == ("template", "Vorlage 26/0622", "Seite drei: Zeitplan")
        store._conn.execute(
            "INSERT INTO council_protocols (ksinr, document_id, document_url, protocol_nr, raw_text, "
            "page_offsets, extracted_at) VALUES (4702, 314487, ?, '12/2026', ?, ?, '2026-09-01')",
            (URL.format(314487), TEXT, json.dumps(OFFSETS)))
        p = store.document_page(314487, 1)
        assert (p["kind"], p["label"], p["text"]) == ("protocol", "Protokoll 12/2026", "Seite eins: Anlass")
    finally:
        store.close()


def test_die_adresse_einer_unterlage_kommt_aus_der_eigenen_datenbank(tmp_path):
    store = CouncilStore(tmp_path / "council.sqlite")
    try:
        store.save_anlagen(30078, [{"document_id": 312295, "label": "Anlage 1", "url": URL.format(312295)}])
        store.save_document_profile(312295, "other", n_pages=4)
        assert store.document_source(312295) == {"document_id": 312295, "url": URL.format(312295), "n_pages": 4}
        assert store.document_source(999) is None
    finally:
        store.close()
