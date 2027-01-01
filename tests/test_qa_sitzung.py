"""Sitzungs-Fragetyp der KI-Frage (25.08.26): deterministische Erkennung von
Sitzungsdatum und Gremium, Auflösung über die Sitzungstabelle, Kontext-Block.

Anlass war eine echte Nutzerfrage vom 25.08.26: „Was hat der
Jugendhilfeausschuss am 17.06.2026 beschlossen?" — die Ähnlichkeitssuche fand
nur die drei Kita-TOPs und ließ die halbe Tagesordnung weg, darunter einen
echten Beschluss (Richtlinien Jugendarbeit, angenommen).
"""
import json
from datetime import date, timedelta

import pytest

from council import qa, session_periods
from council.store import CouncilStore


# ---- Datums-Erkennung -------------------------------------------------------

def test_datum_in_frage_formate():
    f = qa._datum_in_frage
    assert f("Was hat der JHA am 17.06.2026 beschlossen?") == ("2026-06-17", None)
    assert f("Was war am 17.6.26?") == ("2026-06-17", None)
    assert f("Was wurde am 17. Juni 2026 entschieden?") == ("2026-06-17", None)
    assert f("Was wurde am 3. März 2025 entschieden?") == ("2025-03-03", None)
    # Ohne Jahr: Monatstag zurück, Jahr löst finde_sitzungen am Bestand auf.
    assert f("Was war in der Sitzung am 17.06.?") == (None, "-06-17")
    assert f("Was war am 17. Juni?") == (None, "-06-17")


def test_datum_in_frage_relative_tage():
    """„Um was geht es im Bauausschuss MORGEN?" (echte Nutzerfrage 26.08.,
    am Vorabend einer echten Sitzung) blieb ohne diese Auflösung eine
    Themen-Frage — die Antwort strickte aus alten Beschlüssen verschiedener
    Jahre eine „voraussichtlich"-Prognose zusammen."""
    f = qa._datum_in_frage
    heute = date.today()
    tag = lambda d: (heute + timedelta(days=d)).isoformat()  # noqa: E731
    assert f("Um was geht es im Bauausschuss morgen?") == (tag(1), None)
    assert f("Was steht morgen früh im Rat an?") == (tag(1), None)
    assert f("Was hat der Rat gestern beschlossen?") == (tag(-1), None)
    assert f("Tagt heute ein Ausschuss?") == (tag(0), None)
    assert f("Was läuft übermorgen im Sozialausschuss?") == (tag(2), None)
    assert f("Und vorgestern im Schulausschuss?") == (tag(-2), None)
    # Gruß und Tageszeit sind kein Datum.
    assert f("Guten Morgen, was hat der Rat beschlossen?") == (None, None)
    assert f("Was wurde am Morgen entschieden?") == (None, None)
    # Ein explizites Datum schlägt das relative Wort.
    assert f("Was war am 17.06.2026, nicht heute?") == ("2026-06-17", None)
    # „bis heute"/„seit gestern" sind Zeitspannen, keine Sitzungstermine.
    assert f("Was hat der Rat bis heute zum Stadion beschlossen?") == (None, None)
    assert f("Was ist seit gestern passiert?") == (None, None)
    # Adjektiv-Formen: Die Frage-Analyse kondensiert „morgen" gern zu
    # „am morgigen Tag" — genau diese Fassung fiel beim zweiten Anlauf
    # durchs Raster (dev-Probe 26.08.).
    assert f("Themen des Bauausschusses am morgigen Tag") == (tag(1), None)
    assert f("Was stand in der gestrigen Ratssitzung an?") == (tag(-1), None)
    assert f("Die heutige Tagesordnung des Sozialausschusses?") == (tag(0), None)
    # „morgens" ist eine Tageszeit, kein Tag.
    assert f("Was passiert morgens im Rathaus?") == (None, None)


def test_datum_in_frage_zeitraum_und_muell():
    f = qa._datum_in_frage
    # Zeitspannen sind keine Sitzungstermine.
    assert f("Was wurde seit dem 01.01.2024 zum Stadion beschlossen?") == (None, None)
    assert f("Alle Beschlüsse bis zum 31.12.2025 bitte") == (None, None)
    # Beträge und Uhrzeiten sind keine Daten.
    assert f("Was kostet das, 3.5 Millionen?") == (None, None)
    assert f("Die Sitzung begann um 18 Uhr") == (None, None)
    assert f("Was wurde beschlossen?") == (None, None)
    # Unsinnige Tage/Monate fallen durch.
    assert f("am 45.13.2026") == (None, None)


# ---- Gremiums-Erkennung -----------------------------------------------------

def _store_mit_sitzungen(tmp_path):
    store = CouncilStore(tmp_path / "c.sqlite")
    with store._conn:
        for ksinr, committee, tag in (
                (1, "Jugendhilfeausschuss", "2026-06-17"),
                (2, "Sozialausschuss", "2026-06-17"),
                (3, "Ausschuss für Stadtplanung und Bauen", "2026-06-04"),
                (4, "Rat", "2026-06-29")):
            store._conn.execute(
                "INSERT INTO council_sessions (ksinr, committee, session_date, "
                "session_time, location, fetched_at) VALUES (?, ?, ?, '16:00', 'Rathaus', '')",
                (ksinr, committee, tag))
        for ksinr, pos, title in ((1, 0, "Krippengruppe"), (1, 1, "Kita-Bericht"),
                                  (1, 2, "Richtlinien Jugendarbeit"),
                                  (2, 0, "Sozialbericht"), (3, 0, "B-Plan"),
                                  (4, 0, "Stadionneubau")):
            store._conn.execute(
                "INSERT INTO council_decisions (ksinr, position, item_number, kind, title, outcome) "
                "VALUES (?, ?, ?, 'decision', ?, 'accepted')", (ksinr, pos, str(pos + 1), title))
        # Subvotes zählen nicht als eigene Tagesordnungspunkte.
        store._conn.execute(
            "INSERT INTO council_decisions (ksinr, position, kind, title) "
            "VALUES (1, 9, 'subvote', 'Änderungsantrag')")
    return store


def test_gremium_in_frage_vollname_alias_und_rat(tmp_path):
    store = _store_mit_sitzungen(tmp_path)
    g = qa._gremium_in_frage
    assert g(store, "Was hat der Jugendhilfeausschuss beschlossen?") == "jugendhilfeausschuss"
    # Kurzform aus der Alias-Tabelle → Fragment des amtlichen Namens.
    assert g(store, "Was hat der Bauausschuss entschieden?") == "stadtplanung und bauen"
    # Plenum nur als eigenes Wort — „Rathaus" oder „Beirat" zählen nicht.
    assert g(store, "Was hat der Rat am 29.06. beschlossen?") == "rat"
    assert g(store, "Wann ist die nächste Ratssitzung?") == "rat"
    assert g(store, "Was ist im Rathaus passiert?") is None
    assert g(store, "Was wurde zum Stadion beschlossen?") is None
    store.close()


# ---- Sitzungs-Auflösung -----------------------------------------------------

def test_finde_sitzungen_mit_datum_und_gremium(tmp_path):
    store = _store_mit_sitzungen(tmp_path)
    s = qa.finde_sitzungen(store, "Was hat der Jugendhilfeausschuss am 17.06.2026 beschlossen?")
    assert len(s) == 1 and s[0]["committee"] == "Jugendhilfeausschuss"
    # Beschluss-ids in Tagesordnungs-Reihenfolge, ohne den Subvote.
    rows = store.get_decisions_by_ids(s[0]["decision_ids"])
    assert [r["title"] for r in rows] == ["Krippengruppe", "Kita-Bericht",
                                         "Richtlinien Jugendarbeit"]
    # Datum ohne Gremium meint den TAG: beide Sitzungen des 17.06.
    s = qa.finde_sitzungen(store, "Was wurde am 17.06.2026 beschlossen?")
    assert {x["committee"] for x in s} == {"Jugendhilfeausschuss", "Sozialausschuss"}
    # Datum ohne Jahr: jüngste vergangene Sitzung an diesem Monatstag.
    s = qa.finde_sitzungen(store, "Was hat der Jugendhilfeausschuss am 17.06. beschlossen?")
    assert [x["session_date"] for x in s] == ["2026-06-17"]
    store.close()


def test_finde_sitzungen_braucht_einen_anlass(tmp_path):
    store = _store_mit_sitzungen(tmp_path)
    # Ein Datum allein macht keine Sitzungsfrage — der Brief vom 17.06. ist keine.
    assert qa.finde_sitzungen(store, "Der Brief vom 17.06.2026 nennt Zahlen, stimmen die?") == []
    # Ohne Datum und ohne Sitzungs-Phrase passiert nichts, auch mit Gremium.
    assert qa.finde_sitzungen(store, "Was macht der Jugendhilfeausschuss eigentlich?") == []
    # Zeitspanne bleibt Zeitspanne.
    assert qa.finde_sitzungen(store, "Was wurde seit dem 01.01.2026 beschlossen?") == []
    store.close()


def test_finde_sitzungen_letzte_sitzung_mit_protokoll_verzug(tmp_path):
    store = CouncilStore(tmp_path / "c.sqlite")
    heute = date.today()
    juengst = (heute - timedelta(days=7)).isoformat()
    aelter = (heute - timedelta(days=40)).isoformat()
    with store._conn:
        for ksinr, tag in ((1, aelter), (2, juengst)):
            store._conn.execute(
                "INSERT INTO council_sessions (ksinr, committee, session_date, "
                "session_time, location, fetched_at) VALUES (?, 'Sportausschuss', ?, '', '', '')",
                (ksinr, tag))
        # Nur die ÄLTERE Sitzung hat schon Beschlüsse (Protokoll-Verzug!).
        store._conn.execute(
            "INSERT INTO council_decisions (ksinr, position, kind, title) "
            "VALUES (1, 0, 'decision', 'Sportstättenkonzept')")
        store._conn.execute(
            "INSERT INTO council_agenda_items (ksinr, item_number, title) "
            "VALUES (2, '1', 'Bäderbericht')")
    s = qa.finde_sitzungen(store, "Was hat der Sportausschuss in seiner letzten Sitzung beschlossen?")
    # Jüngste zuerst (ehrlich: noch kein Protokoll, Tagesordnung liegt bei),
    # dazu die letzte MIT Beschlüssen.
    assert [x["session_date"] for x in s] == [juengst, aelter]
    assert s[0]["decision_ids"] == [] and s[0]["agenda"][0]["title"] == "Bäderbericht"
    assert len(s[1]["decision_ids"]) == 1
    store.close()


def test_finde_sitzungen_morgen(tmp_path):
    """Tims Frage vom 26.08. wortwörtlich: „morgen" + Gremium löst die
    Sitzung von morgen auf — mit Tagesordnung statt Prognose-Halluzination."""
    store = CouncilStore(tmp_path / "c.sqlite")
    morgen = (date.today() + timedelta(days=1)).isoformat()
    with store._conn:
        store._conn.execute(
            "INSERT INTO council_sessions (ksinr, committee, session_date, "
            "session_time, location, fetched_at) "
            "VALUES (11, 'Ausschuss für Stadtplanung und Bauen', ?, '17:00', '', '')",
            (morgen,))
        store._conn.execute(
            "INSERT INTO council_agenda_items (ksinr, item_number, title) "
            "VALUES (11, 'Ö 5', 'Bebauungsplan N-777')")
    s = qa.finde_sitzungen(store, "Um was geht es im Bauausschuss morgen?")
    assert len(s) == 1 and s[0]["session_date"] == morgen
    assert s[0]["kuenftig"] is True
    assert s[0]["agenda"][0]["title"] == "Bebauungsplan N-777"
    # Ohne Gremium und ohne Sitzungswort bleibt „morgen" folgenlos —
    # „Was kostet das morgen?" ist keine Sitzungsfrage.
    assert qa.finde_sitzungen(store, "Was kostet das morgen?") == []
    store.close()


def test_finde_sitzungen_naechste_sitzung(tmp_path):
    store = CouncilStore(tmp_path / "c.sqlite")
    bald = (date.today() + timedelta(days=5)).isoformat()
    with store._conn:
        store._conn.execute(
            "INSERT INTO council_sessions (ksinr, committee, session_date, "
            "session_time, location, fetched_at) VALUES (9, 'Verkehrsausschuss', ?, '17:00', '', '')",
            (bald,))
        store._conn.execute(
            "INSERT INTO council_agenda_items (ksinr, item_number, title) "
            "VALUES (9, '5', 'Radweg Alexanderstraße')")
    s = qa.finde_sitzungen(store, "Was steht auf der Tagesordnung der nächsten Sitzung des Verkehrsausschusses?")
    assert len(s) == 1 and s[0]["kuenftig"] is True
    assert s[0]["agenda"] == [{"item_number": "5", "title": "Radweg Alexanderstraße",
                               "template_number": None, "summary": None}]
    assert qa.finde_sitzungen(store, "Wann tagt der Verkehrsausschuss?")[0]["session_date"] == bald
    store.close()


# ---- Kontext-Block, Leer-Text, Prompt-Regeln --------------------------------

def test_sitzungen_block_rendert_beide_zustaende():
    block = qa._sitzungen_block([
        {"committee": "Jugendhilfeausschuss", "session_date": "2026-06-17",
         "session_time": "16:00", "location": "Rathaus",
         "decision_ids": [1, 2, 3], "kuenftig": False},
        {"committee": "Sportausschuss", "session_date": "2026-09-01",
         "kuenftig": True, "decision_ids": [],
         "agenda": [{"item_number": "5", "title": "Bäderbericht",
                     "summary": "Sanierung  der   Becken."}]},
    ])
    assert "Jugendhilfeausschuss am 17.06.2026 um 16:00 Uhr (Rathaus)" in block
    assert "Alle 3 Tagesordnungspunkte" in block
    assert "steht noch BEVOR" in block
    assert "TOP 5: Bäderbericht — Sanierung der Becken." in block
    assert "NIE mit [id]" in block
    assert qa._sitzungen_block([]) == "" and qa._sitzungen_block(None) == ""


def test_sitzungen_block_kein_protokoll():
    """Vergangene Sitzung ohne Protokoll: Der Verzug (Wochen bis 1–2 Monate)
    ist der Normalfall — die Antwort muss ihn ausdrücklich als solchen
    erklären, sonst liest sich das Fehlen wie ein Fehler von Ratslotse."""
    block = qa._sitzungen_block([
        {"committee": "Rat", "session_date": "2026-08-20", "kuenftig": False,
         "decision_ids": [], "agenda": []}])
    assert "noch kein ausgewertetes Protokoll" in block
    assert "Wochen" in block
    assert "normale Ablauf" in block and "kein Fehler" in block


def test_sitzungs_leer_text():
    kuenftig = qa.sitzungs_leer_text([
        {"committee": "Sportausschuss", "session_date": "2026-09-01", "kuenftig": True,
         "agenda": [{"title": "Feststellung der Beschlussfähigkeit"},
                    {"title": "Bäderbericht"}]}])
    assert "tagt erst am 01.09.2026" in kuenftig and "„Bäderbericht“" in kuenftig
    # Formalien füllen den Anriss nicht (Wochenvorschau-Filter).
    assert "Beschlussfähigkeit" not in kuenftig
    verzug = qa.sitzungs_leer_text([
        {"committee": "Rat", "session_date": "2026-08-20", "kuenftig": False}])
    assert "20.08.2026" in verzug and "Protokoll" in verzug
    # Der Verzug wird als Normalfall erklärt — nicht nur festgestellt.
    assert "Wochen" in verzug and "normale Ablauf" in verzug and "kein Fehler" in verzug
    assert "automatisch" in verzug


def test_analyse_sitzung_setzt_nur_der_router(monkeypatch):
    """Behauptet die LLM-Analyse den Typ „sitzung", fehlt die aufgelöste
    Sitzung — dann gilt „thema", wie bei „person"."""
    from types import SimpleNamespace
    payload = json.dumps({"terms": "Sitzung Juni", "kind": "session"})
    monkeypatch.setattr(qa.llm, "chat_complete", lambda **kw: SimpleNamespace(
        choices=[SimpleNamespace(message=SimpleNamespace(content=payload))], usage=None))
    qa._ANALYSE_CACHE.clear()
    assert qa.analyse_query("Was war in der Sitzung?")["kind"] == "topic"
    qa._ANALYSE_CACHE.clear()


def test_sitzung_regel_und_tokenbudget():
    assert qa._answer_tokens("session") == 1400
    assert qa._answer_tokens("session", gross=True) == 2200
    assert qa._answer_tokens("session", eng=True) == qa._answer_tokens("topic")
    messages, _ = qa._answer_messages(
        "Was hat der JHA am 17.06.2026 beschlossen?",
        [{"id": 1, "title": "T", "official_text": "B"}], typ="session",
        sitzungen=[{"committee": "Jugendhilfeausschuss", "session_date": "2026-06-17",
                    "decision_ids": [1], "kuenftig": False}])
    prompt = messages[0]["content"]
    assert "EINE KONKRETE SITZUNG" in prompt
    assert "ZUR GEFRAGTEN SITZUNG" in prompt
    # Ohne Sitzungs-Fund bleibt der Prompt frei von dem Block.
    messages, _ = qa._answer_messages("Frage?", [], typ="topic")
    assert "ZUR GEFRAGTEN SITZUNG" not in messages[0]["content"]


def test_store_decision_ids_der_sitzung_und_monatstag(tmp_path):
    store = _store_mit_sitzungen(tmp_path)
    assert len(store.decision_ids_der_sitzung(1)) == 3  # ohne Subvote
    assert store.decision_ids_der_sitzung(999) == []
    tage = store.sitzungen_am_monatstag("-06-17")
    assert {r["ksinr"] for r in tage} == {1, 2}
    store.close()


# ---- „zuletzt" mit Thema ist keine Sitzungsfrage ---------------------------

def test_zuletzt_mit_thema_ist_keine_sitzungsfrage(tmp_path):
    """Echte Nutzerfrage 10.09.2026 (das Konto, mit dem Apple die App prüft):
    „Was hat der Rat zuletzt zum Radverkehr beschlossen?" bekam die komplette
    letzte Ratssitzung — Jahresabschlüsse, Straßenbenennung, Wahlleitung —
    statt des Leitfadens Fahrradstraßen. Das nackte „zuletzt" neben „Rat"
    schaltete den Sitzungs-Fragetyp ein."""
    store = _store_mit_sitzungen(tmp_path)
    assert qa.finde_sitzungen(store, "Was hat der Rat zuletzt zum Radverkehr beschlossen?") == []
    assert qa.finde_sitzungen(
        store, "Was hat der Bauausschuss zuletzt zu Fahrradstraßen beschlossen?") == []
    # Die Themenfrage behält ihren Zeitbezug — das Datum ordnet dann die Treffer.
    assert qa.latest_intent("Was hat der Rat zuletzt zum Radverkehr beschlossen?")
    store.close()


def test_zuletzt_ohne_thema_bleibt_sitzungsfrage(tmp_path):
    """Ohne Gegenstand meint „zuletzt" die Sitzung — genau wie bisher."""
    store = _store_mit_sitzungen(tmp_path)
    for frage in ("Was hat der Rat zuletzt beschlossen?",
                  "Was hat der Bauausschuss zuletzt entschieden?",
                  "Was wurde im Rat zuletzt alles beraten?"):
        s = qa.finde_sitzungen(store, frage)
        assert s and s[0]["committee"] in ("Rat", "Ausschuss für Stadtplanung und Bauen"), frage
    store.close()


def test_letzte_sitzung_phrase_darf_ein_thema_mitfuehren(tmp_path):
    """„In der letzten Ratssitzung zum Radverkehr" meint die SITZUNG mit
    Themenfilter — die ausdrückliche Phrase bleibt eine Sitzungsfrage."""
    store = _store_mit_sitzungen(tmp_path)
    s = qa.finde_sitzungen(store, "Was wurde in der letzten Ratssitzung zum Radverkehr beschlossen?")
    assert s and s[0]["committee"] == "Rat"
    store.close()


def test_sitzungsfrage_ohne_thema_erkennt_gegenstand():
    f = qa.sitzungsfrage_ohne_thema
    assert f("Was hat der Rat zuletzt beschlossen?", "rat")
    assert f("Was wurde zuletzt im Jugendhilfeausschuss entschieden?", "jugendhilfeausschuss")
    assert f("Was hat der Bauausschuss zuletzt so gemacht?", "stadtplanung und bauen")
    assert not f("Was hat der Rat zuletzt zum Radverkehr beschlossen?", "rat")
    assert not f("Was hat der Rat zuletzt zur Cäcilienbrücke entschieden?", "rat")
    assert not f("Was hat der Sozialausschuss zuletzt zu Kita-Gebühren beschlossen?", "sozialausschuss")


# ---- Datum ohne Jahr: die gemeinte Sitzung ---------------------------------

def test_datum_ohne_jahr_nimmt_die_naechstliegende_sitzung():
    """Echte Probefrage 16.10.2026: „Was steht in der Ratssitzung am 26.
    Oktober auf der Tagesordnung?“ landete beim 26.10.2020, weil immer die
    jüngste VERGANGENE Sitzung galt — der Rat zehn Tage später nicht."""
    alle = [{"ksinr": 1, "session_date": "2026-10-26"},
            {"ksinr": 2, "session_date": "2025-10-26"},
            {"ksinr": 3, "session_date": "2020-10-26"}]
    heute = "2026-10-16"

    def wahl(frage: str) -> int:
        return qa._naechstliegende_sitzung(alle, heute, qa._falte(frage))[0]["ksinr"]

    assert wahl("Was steht in der Ratssitzung am 26. Oktober auf der Tagesordnung?") == 1
    # Vergangenheit bleibt Vergangenheit, auch wenn die kommende näher liegt.
    assert wahl("Was wurde in der Ratssitzung am 26. Oktober beschlossen?") == 2
    assert wahl("Was stand am 26.10. auf der Tagesordnung?") == 2
    # Ohne Zeitform: der geringste Abstand.
    assert wahl("Ratssitzung am 26.10.") == 1
    # Gibt es in der Richtung nichts, gilt der geringste Abstand überhaupt.
    nur_alt = [{"ksinr": 3, "session_date": "2020-10-26"}]
    assert qa._naechstliegende_sitzung(nur_alt, heute, qa._falte("Was steht am 26.10. an?"))[0]["ksinr"] == 3
    assert qa._naechstliegende_sitzung([], heute, "egal") == []


def test_datum_ohne_jahr_findet_die_terminierte_sitzung(tmp_path):
    """Kommende Sitzungen stehen oft nur im Terminkalender, ohne
    Sitzungsnummer. Der Monatstag-Weg las nur die Sitzungstabelle und fand
    deshalb zum 26. Oktober allein den Rat von 2020 (16.10.2026)."""
    from datetime import date, timedelta
    bald = date.today() + timedelta(days=10)
    frueher = bald.replace(year=bald.year - 6)
    store = CouncilStore(tmp_path / "c.sqlite")
    with store._conn:
        store._conn.execute(
            "INSERT INTO council_sessions (ksinr, committee, session_date, session_time, "
            "location, fetched_at) VALUES (9, 'Rat', ?, '18:00', 'Rathaus', '')",
            (frueher.isoformat(),))
        store._conn.execute(
            "INSERT INTO council_scheduled_sessions (committee, session_date, session_time, "
            "location, fetched_at) VALUES ('Rat', ?, '18:00', 'PFL', '')", (bald.isoformat(),))
    tag = f"{bald.day}.{bald.month}."
    kommend = qa.finde_sitzungen(store, f"Was steht in der Ratssitzung am {tag} auf der Tagesordnung?")
    assert [s["session_date"] for s in kommend] == [bald.isoformat()]
    assert kommend[0]["kuenftig"] is True
    gewesen = qa.finde_sitzungen(store, f"Was wurde im Rat am {tag} beschlossen?")
    assert [s["session_date"] for s in gewesen] == [frueher.isoformat()]
    # Mit Jahr: der Kalender-Eintrag, auch ohne Sitzungsnummer.
    mit_jahr = qa.finde_sitzungen(store, f"Was steht am {tag}{bald.year} im Rat an?")
    assert [s["session_date"] for s in mit_jahr] == [bald.isoformat()]
    store.close()


@pytest.mark.parametrize("frage, zeitform, erwartet", [
    ("Worum ging es im Verkehrsausschuss im Dezember 2026?", "past", ("2026-12-01", "2026-12-31")),
    ("Was hat der Rat Ende September beschlossen?", "past", ("2026-09-19", "2026-09-30")),
    # Ohne Jahr entscheidet die Zeitform, sonst der Abstand zu heute.
    ("Was steht im Januar im Schulausschuss an?", "future", ("2027-01-01", "2027-01-31")),
    ("Worum ging es im Januar im Schulausschuss?", "past", ("2026-01-01", "2026-01-31")),
    ("Was war letzten Monat im Bauausschuss los?", "", ("2026-11-01", "2026-11-30")),
    ("Was hat der Rat diese Woche beschlossen?", "", ("2026-12-21", "2026-12-27")),
    # Spannen, Tage und Vergleiche sind kein Sitzungsmonat.
    ("Was hat der Rat seit September 2026 beschlossen?", "past", None),
    ("Was hat der Rat von März bis Mai 2026 beschlossen?", "past", None),
    ("Was wurde am 21. Dezember 2026 beschlossen?", "past", None),
])
def test_zeitraum_einer_sitzungsfrage(frage, zeitform, erwartet):
    funde = session_periods.periods_in(frage, date(2026, 12, 24), zeitform)
    assert (funde[0] if funde else None) == erwartet


@pytest.mark.parametrize("frage, heute, erwartet", [
    ("Was hat der neue Rat in seiner ersten Sitzung nach der Wahl entschieden?", date(2026, 12, 24), "2026-11-01"),
    ("Was wurde in der konstituierenden Sitzung beschlossen?", date(2029, 5, 2), "2026-11-01"),
    # Nach der Wahl im September tagt der neue Rat erst ab November.
    ("Wann ist die erste Sitzung des neuen Rats?", date(2026, 10, 2), "2026-11-01"),
    ("Was hat der Rat in der ersten Sitzung nach der Wahl 2021 beschlossen?", date(2026, 12, 24), "2021-11-01"),
    ("Was war die erste Sitzung 2025?", date(2026, 12, 24), None),
    ("Was ändert sich nach der Wahl als Erstes?", date(2026, 12, 24), None),
])
def test_erste_sitzung_der_ratsperiode(frage, heute, erwartet):
    assert session_periods.first_session_since(frage, heute) == erwartet


@pytest.mark.parametrize("frage, erwartet", [
    ("Was hat der Rat dieses Jahr beschlossen?", 2027),
    ("was hat der stadtrat oldenburg im letzten jahr entschieden", 2026),
    ("Was waren die wichtigsten Beschlüsse des Rates im Jahr 2026?", 2026),
    ("Ratsbeschlüsse 2026", 2026),
    ("Was wurde 2026 alles beschlossen?", 2026),
    # Eine bestimmte Sache, die der Fragende im Kopf hat.
    ("Wurde das 2026 schon beschlossen?", None),
    ("Hat der Rat den Beschluss 2026 schon gefasst?", None),
    ("Was wurde im Beschluss 2026 entschieden?", None),
    ("Hat der Rat das dieses Jahr entschieden?", None),
    # Ein Gegenstand, ein anderes Gremium, eine Zahl, eine Spanne: nicht das Jahr insgesamt.
    ("Welche Bebauungspläne hat der Rat 2026 beschlossen?", None),
    ("Was hat der Verkehrsausschuss 2026 beschlossen?", None),
    ("Wie viele Beschlüsse hat der Rat 2026 gefasst?", None),
    ("Was hat der Rat seit 2026 beschlossen?", None),
    ("Was hat der Rat 2026 abgelehnt?", None),
    # Ältere Jahre behalten die Suche.
    ("Was hat der Rat 2019 beschlossen?", None),
])
def test_rueckblick_auf_ein_jahr_erkennt_die_frage(frage, erwartet):
    assert session_periods.year_in_review(frage, date(2027, 1, 1)) == erwartet


def test_rueckblick_kennt_den_stand_der_protokolle(tmp_path):
    """Am 01.01.2027 gab es 2027 noch keine Ratssitzung, und zur letzten von
    2026 kein Protokoll. Die Antwort nannte trotzdem keinen Stand."""
    store = CouncilStore(tmp_path / "c.sqlite")

    def sitzung(ksinr, committee, tag, *beschluesse):
        with store._conn:
            store._conn.execute(
                "INSERT OR IGNORE INTO council_sessions (ksinr, committee, session_date, session_time, location, "
                "fetched_at) VALUES (?, ?, ?, '', '', '')", (ksinr, committee, tag))
            for n, ergebnis in enumerate(beschluesse):
                store._conn.execute(
                    "INSERT INTO council_decisions (ksinr, position, kind, title, outcome) "
                    "VALUES (?, ?, 'decision', ?, ?)", (ksinr, n, f"Punkt {ksinr}.{n}", ergebnis))

    sitzung(1, "Rat", "2025-12-01", "accepted")
    sitzung(2, "Rat", "2026-11-30", "accepted", "rejected", "noted", "postponed")
    sitzung(3, "Schulausschuss", "2026-12-01", "accepted")
    sitzung(4, "Rat", "2026-12-21")

    def stand(frage, heute, resolved=""):
        r = qa.council_year(store, frage, resolved, heute)
        return r and (r["asked"], r["year"], r["last"], [s["session_date"] for s in r["open"]],
                      sorted(d["title"] for d in store.get_decisions_by_ids(r["ids"])))

    dieses, neujahr, februar = "Was hat der Rat dieses Jahr beschlossen?", date(2027, 1, 1), date(2027, 2, 20)
    von_2026 = ["Punkt 2.0", "Punkt 2.1"]  # nur der Rat, nur Entschiedenes
    assert stand(dieses, neujahr) == (2027, 2026, "2026-11-30", ["2026-12-21"], von_2026)
    sitzung(5, "Rat", "2027-02-08")
    assert stand(dieses, februar) == (2027, 2026, "2026-11-30", ["2026-12-21", "2027-02-08"], von_2026)
    # Das Februar-Protokoll kommt vor dem aus dem Dezember: 2026 bleibt unvollständig.
    sitzung(5, "Rat", "2027-02-08", "accepted")
    assert stand(dieses, februar) == (2027, 2027, "2027-02-08", [], ["Punkt 5.0"])
    assert stand("Was hat der Rat 2026 beschlossen?", februar) == (
        2026, 2026, "2026-11-30", ["2026-12-21"], von_2026)
    # Auf einer Seite meint „Was wurde … beschlossen?“ das, was dort steht.
    assert [bool(qa.council_year(store, f, "", februar, on_page=True))
            for f in ("Was wurde 2026 beschlossen?", "Was hat der Rat 2026 beschlossen?")] == [False, True]
    # Am Tag der ersten Sitzung „noch nicht getagt“ zu sagen, wäre falsch.
    for tag, satz in (("2027-02-07", "noch nicht getagt"), ("2027-02-08", "heute zum ersten Mal")):
        with store._conn:
            store._conn.execute("DELETE FROM council_decisions WHERE ksinr = 5")
        regel = qa.council_year_rule(qa.council_year(store, dieses, "", date.fromisoformat(tag)))
        assert satz in regel
    # Im Gespräch trägt erst die aufgelöste Frage den Gegenstand.
    assert stand(dieses, februar, "Was hat der Rat dieses Jahr zum Stadion beschlossen?") is None
    store.close()


def test_mitteilungen_zu_einer_sitzung(tmp_path):
    """Am 21.12.2026 senkte der Rat die vorgeschlagenen 80 auf 75 Cent. Die
    Tagesordnung kannte nur die 80, die Pressemitteilung vom Morgen danach die 75."""
    store = CouncilStore(tmp_path / "c.sqlite")
    with store._conn:
        store._conn.execute(
            "INSERT INTO council_sessions (ksinr, committee, session_date, session_time, location, fetched_at) "
            "VALUES (1, 'Verkehrsausschuss', '2026-12-14', '', '', ''), (2, 'Rat', '2026-12-21', '', '', '')")
    for n, (titel, text) in enumerate([
        ("Parkgebühren steigen moderater als vorgesehen",
         "Der Rat der Stadt hat in seiner Sitzung am Montag, 21. Dezember, einem Kompromiss zugestimmt."),
        # Nennt den Tag, aber nicht den Rat.
        ("Parkgebühren: Automaten in der Innenstadt gestört", "Am Montag, 21. Dezember, fielen sechs Geräte aus."),
        # Nennt den Rat, aber nichts von der Tagesordnung.
        ("Weihnachtsmarkt endet", "Wie der Rat am 21. Dezember beschloss, bleibt der Platz gesperrt."),
        # Kündigt nur an.
        ("Parkgebühren: Am 21. Dezember tagt der Rat", "Der Rat berät am 21. Dezember."),
    ]):
        store.save_presse(f"https://example.org/{n}", n, titel, "2026-12-22", text)
    agenda = [{"title": "Eröffnung der Sitzung"}, {"title": "Änderung der Verordnung über Parkgebühren"}]
    for tag in ("2026-12-14", "2026-12-21"):  # im Ausschuss beraten, im Rat eine Woche später geändert
        assert [p["title"] for p in qa.session_releases(store, tag, agenda)] == [
            "Parkgebühren steigen moderater als vorgesehen"]
    assert qa.session_releases(store, "2026-11-30", agenda) == []
    store.close()
