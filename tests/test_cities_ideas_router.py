"""Die Ideen-Seite: was andere Städte haben und Oldenburg fehlt.

Der wichtigste Fall ist wieder der **leere**: Ohne Städte-Datenbank — auf
einem frischen Checkout, in der CI, bei den Browsertests — muss der Endpunkt
mit 200 und leeren Listen antworten, sonst zeigt die Seite einen Fehler statt
„noch nichts geprüft".

Der zweitwichtigste ist die **Sortierung**. Sie beantwortet „was soll ich
lesen" und entsteht im SQL, nicht im Frontend; ein Test hält sie fest, weil
ein umsortiertes CASE sonst niemandem auffiele.
"""
from __future__ import annotations

import pytest
from fastapi.testclient import TestClient

from council.cities.index import EMBED_MODEL
from council.cities.model import Batch, Body, Paper
from council.cities.store import CitiesStore

#: Die Fassung, aus der die Ideen-Seite liest. Als Konstante und nicht
#: als Literal: Am 09.09.2026 stand die Oberfläche noch auf Fassung 1,
#: während 9.484 Urteile in Fassung 3 danebenlagen — sechs Testzeilen
#: hielten die alte Zahl fest, ohne dass jemand sie suchte.
FIT_FASSUNG = CitiesStore.IDEEN_FIT
from council.store import CouncilStore
from web.backend.app.deps import get_cities_store, get_council_store
from web.backend.app.main import app


def _urteil(status: str, confidence: str = "high",
            evidence: list[str] | None = None) -> dict:
    return {"status": status, "confidence": confidence,
            "evidence": evidence or [], "reason": "Begründung.",
            }


@pytest.fixture()
def rats_db(tmp_path):
    """Ein Oldenburger Beschluss, auf den ein Beleg zeigen kann."""
    store = CouncilStore(tmp_path / "council.sqlite")
    with store._conn:
        store._conn.execute(
            "INSERT INTO council_sessions (ksinr, committee, session_date, session_time, "
            "location, fetched_at) VALUES (7, 'Rat', '2025-11-20', '16:00', 'PFL', '2025-11-21')")
        store._conn.execute(
            "INSERT INTO council_decisions (id, ksinr, position, kind, item_number, title, "
            "  outcome, kvonr) VALUES (1, 7, 1, 'decision', '4', 'Kommunale Wärmeplanung', "
            "  'accepted', 4711)")
        store._conn.execute(
            "INSERT INTO council_templates (kvonr, template_number, title, fetched_at, "
            "  status, attachments_scanned) VALUES (4711, '25/0001', 'Wärmeplanung', "
            "  '2025-11-21', 'ok', 0)")
    yield store
    store.close()


@pytest.fixture()
def cities_db(tmp_path):
    s = CitiesStore(tmp_path / "cities.sqlite")
    s.upsert_body(Body("osnabrueck", "Stadt Osnabrück", "NI", "allris4"))
    s.upsert_batch(Batch(papers=[
        Paper("oldenburg:paper:4711", "oldenburg", "Kommunale Wärmeplanung"),
        # Absteigend nach dem, was die Sortierung vorn haben will.
        Paper("os:p:1", "osnabrueck", "Hitzeaktionsplan aufstellen", date="2026-05-01",
              kind="motion", web="https://example.org/vo/1"),
        Paper("os:p:2", "osnabrueck", "Wärmenetz erweitern", date="2026-04-01",
              kind="proposal"),
        Paper("os:p:3", "osnabrueck", "Wärmeplan beschließen", date="2026-03-01",
              kind="proposal"),
        Paper("os:p:9", "osnabrueck", "Ganz andere Sache", date="2026-02-01"),
    ]))
    for pid, feld, transfer in (("os:p:1", "klima_umwelt", "adaptable"),
                                ("os:p:2", "klima_umwelt", "direct"),
                                ("os:p:3", "klima_umwelt", "direct"),
                                ("os:p:9", "verkehr", "adaptable")):
        s.put_annotation("paper", pid, "classify", "2",
                         {"field": feld, "transfer": transfer, "competence": "council",
                          "instrument": "Instrument", "summary": "Zusammenfassung.",
                          "originator": "SPD-Fraktion"}, "h" + pid)
    s.put_annotation("paper", "os:p:1", *FIT_FASSUNG, _urteil("missing"), "f1")
    s.put_annotation("paper", "os:p:2", *FIT_FASSUNG, _urteil("partial"), "f2")
    s.put_annotation("paper", "os:p:3", *FIT_FASSUNG,
                     _urteil("present", evidence=["oldenburg:paper:4711"]), "f3")
    s.put_annotation("paper", "os:p:9", *FIT_FASSUNG, _urteil("missing"), "f9")
    # Der Volltextindex entsteht sonst erst im Cron; die Suche braucht ihn.
    for pid, titel in (("os:p:1", "Hitzeaktionsplan aufstellen"),
                       ("os:p:2", "Wärmenetz erweitern"),
                       ("os:p:3", "Wärmeplan beschließen"),
                       ("os:p:9", "Ganz andere Sache")):
        s.fts_upsert(pid, "osnabrueck", titel, None, titel, None)
    yield s
    s.close()


@pytest.fixture()
def client(rats_db, cities_db):
    app.dependency_overrides[get_council_store] = lambda: rats_db
    app.dependency_overrides[get_cities_store] = lambda: cities_db
    yield TestClient(app)
    app.dependency_overrides.clear()


# ------------------------------------------------------------- Übersicht

def test_die_uebersicht_zaehlt_je_themenfeld(client):
    felder = {f["field"]: f for f in client.get(
        "/api/council/cities/ideas/fields").json()["fields"]}
    assert felder["klima_umwelt"]["total"] == 3
    assert felder["klima_umwelt"]["missing"] == 1
    assert felder["klima_umwelt"]["partial"] == 1
    assert felder["klima_umwelt"]["present"] == 1
    assert "multi_city" in felder["klima_umwelt"], (
        "die Übersicht zählt Tatsachen, nicht ein Werturteil")
    # `os:p:9` is no proposal: the list of the field is empty, so it gets no tile.
    assert "verkehr" not in felder


def test_die_uebersicht_zaehlt_was_die_liste_zeigt(client, cities_db):
    """Up to 12/2026 the overview counted every judged paper, the list one per
    city and idea: "2034 fehlen" opened a list of 1228."""
    for f in client.get("/api/council/cities/ideas/fields").json()["fields"]:
        listed = client.get("/api/council/cities/ideas", params={"field": f["field"]}).json()["total"]
        assert f["missing"] + f["partial"] == listed


def test_die_uebersicht_stellt_das_ergiebigste_feld_nach_vorn(client):
    """Sie soll sagen, wo etwas liegt — nicht alphabetisch sortieren."""
    felder = [f["field"] for f in client.get(
        "/api/council/cities/ideas/fields").json()["fields"]]
    assert felder[0] == "klima_umwelt"


# -------------------------------------------------------------- Ein Feld

def test_die_reihenfolge_beantwortet_was_soll_ich_lesen(client):
    """Erst was sich lohnt, dann was fehlt, dann das Neueste. Ohne Filter
    kommt auch das Vorhandene mit — aber zuletzt."""
    daten = client.get("/api/council/cities/ideas?field=klima_umwelt&status=").json()
    assert [i["paper_id"] for i in daten["items"]] == ["os:p:1", "os:p:2", "os:p:3"]


def test_die_vorgabe_zeigt_nur_was_fehlt_und_sich_lohnt(client):
    daten = client.get("/api/council/cities/ideas?field=klima_umwelt").json()
    assert [i["paper_id"] for i in daten["items"]] == ["os:p:1", "os:p:2"]
    assert daten["total"] == 2
    # Die Zähler gehören zur Antwort, nicht ins Frontend — sonst müsste es
    # durch alles blättern, um eine Zahl zu zeigen.
    assert daten["counts"] == {"missing": 1, "partial": 1}


def test_ein_feld_ist_pflicht(client):
    """Eine Liste über alle zwölf Felder wäre ein Fließband ohne Anfang."""
    assert client.get("/api/council/cities/ideas").status_code == 422


def test_der_anzeigename_kommt_aus_der_registry(client):
    """Die Osnabrücker Schnittstelle nennt sich selbst „Stadt Osnabrück"."""
    daten = client.get("/api/council/cities/ideas?field=klima_umwelt").json()
    assert daten["items"][0]["body_name"] == "Osnabrück"


def test_das_urteil_kommt_mit_allem_was_die_karte_braucht(client):
    (erste, _) = client.get("/api/council/cities/ideas?field=klima_umwelt").json()["items"]
    assert erste["status"] == "missing"
    assert erste["reason"]
    assert "worth" not in erste, (
        "seit Fassung 3 fällt das Modell kein Werturteil mehr")
    assert erste["confidence"] == "high"
    assert erste["originator"] == "SPD-Fraktion"
    assert erste["web"] == "https://example.org/vo/1"


def test_belege_werden_auf_beschluesse_aufgeloest(client):
    """Das Urteil nennt `oldenburg:paper:4711`; die Karte soll auf die
    Beschluss-Seite führen. Die Übersetzung braucht die Rats-Datenbank."""
    daten = client.get(
        "/api/council/cities/ideas?field=klima_umwelt&status=present").json()
    (eintrag,) = daten["items"]
    (beleg,) = eintrag["evidence"]
    assert beleg["decision_id"] == 1
    assert beleg["kvonr"] == 4711
    assert beleg["title"] == "Kommunale Wärmeplanung"
    assert beleg["outcome"] == "accepted"


def test_ein_beleg_ohne_beschluss_faellt_weg(client, cities_db):
    """Anträge aus Anlagen und der Themenfeld-Rückblick tragen keine
    Vorlagen-Id. Auf der Karte stünde sonst eine Zeile ohne Ziel."""
    cities_db.put_annotation(
        "paper", "os:p:2", *FIT_FASSUNG,
        _urteil("partial", evidence=["recap:klima_umwelt",
                                            "oldenburg:paper:att:99"]), "f2b")
    daten = client.get("/api/council/cities/ideas?field=klima_umwelt").json()
    zweite = next(i for i in daten["items"] if i["paper_id"] == "os:p:2")
    assert zweite["evidence"] == []


def test_nach_stadt_filtern(client):
    leer = client.get(
        "/api/council/cities/ideas?field=klima_umwelt&body=muenster").json()
    assert leer["items"] == [] and leer["total"] == 0


def test_blaettern_bleibt_stabil(client):
    erste = client.get(
        "/api/council/cities/ideas?field=klima_umwelt&status=&per_page=2").json()
    zweite = client.get(
        "/api/council/cities/ideas?field=klima_umwelt&status=&per_page=2&page=2").json()
    assert len(erste["items"]) == 2 and len(zweite["items"]) == 1
    assert erste["total"] == zweite["total"] == 3
    assert not ({i["paper_id"] for i in erste["items"]}
                & {i["paper_id"] for i in zweite["items"]})


# ------------------------------------------------------------------ Leer

def test_ohne_staedte_datenbank_antwortet_er_trotzdem(rats_db, tmp_path):
    """Der Normalzustand vor dem ersten Cron-Lauf — und in jeder CI."""
    leer = CitiesStore(tmp_path / "leer.sqlite")
    app.dependency_overrides[get_council_store] = lambda: rats_db
    app.dependency_overrides[get_cities_store] = lambda: leer
    try:
        c = TestClient(app)
        # `bodies` steht auch dann in der Antwort, wenn sie leer ist: Das
        # Frontend schreibt daraus den Satz „Was Räte in … beschlossen haben"
        # und braucht eine Liste, keine fehlende Angabe.
        assert c.get("/api/council/cities/ideas/fields").json() == {
            "fields": [], "bodies": [],
            # Ohne Abgleich auch kein „Stand" — kein erfundenes Datum.
            "data_status": {"as_of": None, "lagging": [], "blocked": []}}
        daten = c.get("/api/council/cities/ideas?field=verkehr").json()
        assert daten["items"] == [] and daten["total"] == 0
    finally:
        app.dependency_overrides.clear()
        leer.close()


def test_die_endpunkte_sind_oeffentlich(client):
    """Wie die Beschluss-Seiten: Es stehen nur Ratsdokumente anderer Städte
    darin und ein Urteil darüber, ob Oldenburg dasselbe schon hat."""
    assert client.get("/api/council/cities/ideas/fields").status_code == 200
    assert client.get("/api/council/cities/ideas?field=verkehr").status_code == 200


def test_oldenburg_taucht_nicht_als_idee_auf(client, cities_db):
    """Es ist die Stadt, gegen die verglichen wird — nicht eine unter ihnen."""
    cities_db.put_annotation("paper", "oldenburg:paper:4711", "classify", "2",
                             {"field": "klima_umwelt", "transfer": "direct"}, "hol")
    cities_db.put_annotation("paper", "oldenburg:paper:4711", *FIT_FASSUNG,
                             _urteil("missing"), "fol")
    daten = client.get(
        "/api/council/cities/ideas?field=klima_umwelt&status=").json()
    assert all(not i["paper_id"].startswith("oldenburg:") for i in daten["items"])


# --------------------------------------------------------------- Freie Suche

def test_die_suche_findet_ueber_den_titel(client):
    daten = client.get("/api/council/cities/search?q=Hitzeaktionsplan").json()
    assert daten["query"] == "Hitzeaktionsplan"
    assert [i["paper_id"] for i in daten["items"]][:1] == ["os:p:1"]


def test_die_suche_liefert_dieselbe_form_wie_die_liste(client):
    """Beide Endpunkte bauen ihre Ideen über denselben Helfer — sonst fehlte
    ein neues Feld in einem von beiden, und niemand merkte es."""
    (aus_suche,) = [i for i in client.get(
        "/api/council/cities/search?q=Hitzeaktionsplan").json()["items"]
        if i["paper_id"] == "os:p:1"]
    (aus_liste,) = [i for i in client.get(
        "/api/council/cities/ideas?field=klima_umwelt").json()["items"]
        if i["paper_id"] == "os:p:1"]
    assert set(aus_suche) == set(aus_liste)
    assert aus_suche["status"] == aus_liste["status"]
    assert aus_suche["body_name"] == "Osnabrück"


def test_die_suche_zieht_die_nachbarn_der_besten_treffer_dazu(client, cities_db):
    """Die Hälfte, die reine Stichwortsuche nicht kann: Wer „Hitzeschutz"
    tippt, findet über den Text nur, was so heißt — über die Nachbarschaft
    aber auch den Hitzeaktionsplan."""
    cities_db.replace_neighbors(EMBED_MODEL, "paper", "os:p:1",
                                [("paper", "os:p:2", 0.83)])
    ids = [i["paper_id"] for i in client.get(
        "/api/council/cities/search?q=Hitzeaktionsplan").json()["items"]]
    assert "os:p:1" in ids and "os:p:2" in ids
    # Der Volltexttreffer steht trotzdem vorn.
    assert ids[0] == "os:p:1"


def test_ein_papier_zaehlt_im_nachbar_arm_nur_einmal(client, cities_db):
    """Addierte man die Beiträge über mehrere Ausgangstreffer, sammelte ein
    Nachbar mehr Punkte als ein echter Volltexttreffer. Gemessen: So stand
    unter „Hitzeaktionsplan" eine Vorlage auf Platz eins, die das Wort gar
    nicht enthält."""
    cities_db.upsert_batch(Batch(papers=[
        Paper("os:p:5", "osnabrueck", "Hitzeaktionsplan zweiter Teil",
              date="2026-01-01", kind="motion")]))
    cities_db.fts_upsert("os:p:5", "osnabrueck", "Hitzeaktionsplan zweiter Teil",
                         None, "Hitzeaktionsplan zweiter Teil", None)
    # os:p:2 ist Nachbar BEIDER Volltexttreffer.
    for quelle in ("os:p:1", "os:p:5"):
        cities_db.replace_neighbors(EMBED_MODEL, "paper", quelle,
                                    [("paper", "os:p:2", 0.85)])
    ids = [i["paper_id"] for i in client.get(
        "/api/council/cities/search?q=Hitzeaktionsplan").json()["items"]]
    assert set(ids[:2]) == {"os:p:1", "os:p:5"}, "beide Volltexttreffer vor dem Nachbarn"
    assert ids.index("os:p:2") == 2


def test_oldenburg_ist_kein_suchtreffer(client, cities_db):
    """Es ist die Stadt, gegen die verglichen wird."""
    cities_db.fts_upsert("oldenburg:paper:4711", "oldenburg",
                         "Hitzeaktionsplan Oldenburg", None, "Hitze", None)
    ids = [i["paper_id"] for i in client.get(
        "/api/council/cities/search?q=Hitzeaktionsplan").json()["items"]]
    assert all(not i.startswith("oldenburg:") for i in ids)


def test_kaputte_suchsyntax_ist_kein_serverfehler(client):
    """Ein roher Satz mit Klammern ist für FTS5 Syntax und wirft."""
    for frage in ["(unvollständig", 'AND OR "', "***", ""]:
        antwort = client.get(f"/api/council/cities/search?q={frage}")
        assert antwort.status_code == 200
        assert antwort.json()["items"] == []


def test_kurze_grossgeschriebene_woerter_zaehlen(client, cities_db):
    """„Grundsteuer C" ist etwas anderes als „Grundsteuer B" — gemessen: Ohne
    diese Ausnahme fand die Suche zuerst die Vorlage zur Grundsteuer B."""
    from council.cities.store import _such_stufen
    assert _such_stufen("Grundsteuer C")[0] == '"Grundsteuer" AND "C"'
    assert _such_stufen("Tempo 30")[0] == '"Tempo" AND "30"'
    # Kleine Füllwörter bleiben draußen.
    assert '"in"' not in _such_stufen("Tempo 30 in der Stadt")[0]


# ------------------------------------------------------------ Rückmeldung

@pytest.fixture()
def angemeldet():
    from web.backend.app.deps import get_current_user
    app.dependency_overrides[get_current_user] = lambda: {"id": 7, "status": "active"}
    yield
    app.dependency_overrides.pop(get_current_user, None)


def test_rueckmeldung_zur_idee(client, cities_db, angemeldet):
    r = client.post("/api/council/cities/ideas/os:p:1/feedback?verdict=wrong")
    assert r.status_code == 200 and r.json() == {"paper_id": "os:p:1", "verdict": "wrong"}
    assert client.post("/api/council/cities/ideas/os:p:404/feedback?verdict=wrong").status_code == 404


def test_rueckmeldung_im_koerper_und_keine_notiz_in_der_url(client, cities_db, angemeldet):
    """Seit 10/2026 kommen Urteil und Notiz im Körper. Eine Notiz in der Query
    (Freitext in jedem Zugriffsprotokoll) wird nicht mehr gelesen; die
    ausgelieferten Clients schickten dort ohnehin nur das Urteil."""
    r = client.post("/api/council/cities/ideas/os:p:1/feedback",
                    json={"verdict": "wrong", "note": "  Haben wir schon seit 2024  "})
    assert r.status_code == 200 and r.json()["verdict"] == "wrong"
    notiz = cities_db._conn.execute("SELECT note FROM feedback").fetchone()[0]
    assert notiz == "Haben wir schon seit 2024"

    r = client.post("/api/council/cities/ideas/os:p:1/feedback?verdict=right&note=geheim")
    assert r.status_code == 200
    assert cities_db._conn.execute("SELECT note FROM feedback").fetchone()[0] is None
    assert client.post("/api/council/cities/ideas/os:p:1/feedback", json={}).status_code == 400
    assert client.post("/api/council/cities/ideas/os:p:1/feedback",
                       json={"verdict": "right", "note": "x" * 501}).status_code == 422


def test_rueckmeldung_mit_adresse_als_kennung(client, cities_db, angemeldet):
    """Die OParl-Kennungen SIND Adressen. Die ausgelieferte App setzte sie roh
    in den Pfad, und aus ``https://`` wurde unterwegs ``https:/`` — jede
    Rückmeldung endete mit 404 „unbekannte Vorlage" (Review 3.0.0)."""
    from urllib.parse import quote

    kennung = "https://ratsinfo.example.org/allris/vo020.asp?VOLFDNR=6464"
    cities_db.upsert_batch(Batch(papers=[Paper(kennung, "osnabrueck", "Mit Adresse")]))
    # Der neue Build kodiert vollständig (auch „/", „:" und „?").
    voll = quote(kennung, safe="")
    r = client.post(f"/api/council/cities/ideas/{voll}/feedback?verdict=right")
    assert r.status_code == 200, r.text
    assert r.json()["paper_id"] == kennung
    # Der ausgelieferte: Doppel-Schrägstrich verloren, „?" von Foundation kodiert.
    alt = "https:/ratsinfo.example.org/allris/vo020.asp%3FVOLFDNR=6464"
    r = client.post(f"/api/council/cities/ideas/{alt}/feedback?verdict=wrong")
    assert r.status_code == 200, r.text
    assert r.json()["paper_id"] == kennung
    assert cities_db.feedback_for(kennung, *CitiesStore.IDEEN_FIT, 7) == "wrong"


def test_rueckmeldung_nur_von_aktiven_konten(client, cities_db):
    from web.backend.app.deps import get_current_user
    assert client.post("/api/council/cities/ideas/os:p:1/feedback?verdict=wrong").status_code == 401
    app.dependency_overrides[get_current_user] = lambda: {"id": 7, "status": "pending"}
    try:
        assert client.post(
            "/api/council/cities/ideas/os:p:1/feedback?verdict=wrong").status_code == 403
    finally:
        app.dependency_overrides.pop(get_current_user, None)


def test_rueckmeldungen_sind_je_konto_gebremst(client, cities_db, angemeldet, monkeypatch):
    from web.backend.app.ratelimit import cities_feedback_limiter
    monkeypatch.delenv("DISABLE_RATE_LIMIT", raising=False)
    monkeypatch.setattr(cities_feedback_limiter, "max_calls", 2)
    monkeypatch.setattr(cities_feedback_limiter, "_calls", __import__("collections").defaultdict(list))
    codes = [client.post("/api/council/cities/ideas/os:p:1/feedback?verdict=right").status_code
             for _ in range(3)]
    assert codes == [200, 200, 429]


# -------------------------------------------------------------- Datenstand

def test_der_datenstand_nennt_den_aeltesten_abgleich_und_wer_hinterherhinkt(client, cities_db):
    """„Stand: …" über der Seite: der älteste Abgleich (nur bis dahin ist
    ALLES drin), und Städte, deren Bestand weit davor endet (Wolfsburg
    25.06. gegen 14.09.2026)."""
    cities_db.upsert_body(Body("wolfsburg", "Wolfsburg", "NI", "allris4_html"))
    cities_db.upsert_batch(Batch(papers=[
        Paper("wob:p:1", "wolfsburg", "Altes Papier", date="2026-06-25"),
        # Nach dem Abgleich datiert (Sitzungsdatum) — zählt nicht als frisch.
        Paper("os:p:zukunft", "osnabrueck", "Kommt noch", date="2026-12-01"),
    ]))
    cities_db.put_annotation("paper", "wob:p:1", *FIT_FASSUNG, _urteil("missing"), "fw")
    with cities_db._conn:
        cities_db._conn.execute(
            "UPDATE bodies SET last_fetched='2026-09-14T09:15:21' WHERE id='wolfsburg'")
        cities_db._conn.execute(
            "UPDATE bodies SET last_fetched='2026-05-10T18:00:00' WHERE id='osnabrueck'")
    stand = client.get("/api/council/cities/ideas/fields").json()["data_status"]
    assert stand["as_of"] == "2026-05-10"
    assert stand["lagging"] == [
        {"body_id": "wolfsburg", "city": "Wolfsburg", "latest_paper": "2026-06-25"}]

    assert stand["blocked"] == []


def test_gesperrte_staedte_stehen_mit_grund_statt_als_nachzuegler(client, cities_db):
    """Wolfsburg gab am 09.11.2026 gar nichts mehr heraus, Braunschweig nur
    die Dokumente nicht. Beide bleiben mit ihrem Bestand auf der Seite; die
    Zeile sagt, warum nichts Neues kommt — und Wolfsburg steht nicht ein
    zweites Mal als „liegt nur bis … vor" da."""
    cities_db.upsert_body(Body("wolfsburg", "Wolfsburg", "NI", "allris4_html"))
    cities_db.upsert_body(Body("braunschweig", "Braunschweig", "NI", "allris4"))
    cities_db.upsert_batch(Batch(papers=[
        Paper("wob:p:1", "wolfsburg", "Altes Papier", date="2026-06-25"),
        Paper("bs:p:1", "braunschweig", "Neues Papier", date="2026-11-02"),
    ]))
    for pid in ("wob:p:1", "bs:p:1"):
        cities_db.put_annotation("paper", pid, *FIT_FASSUNG, _urteil("missing"), "fw")
    cities_db.set_access("wolfsburg", "blocked", "nichts geerntet")
    cities_db.set_access("braunschweig", "documents_blocked", "Zugangsprüfung (ALTCHA)")
    cities_db.set_access("osnabrueck", "ok")
    with cities_db._conn:
        cities_db._conn.execute(
            "UPDATE bodies SET last_fetched='2026-11-09T18:51:49' WHERE id='wolfsburg'")
    stand = client.get("/api/council/cities/ideas/fields").json()["data_status"]
    assert "wolfsburg" not in {h["body_id"] for h in stand["lagging"]}
    heute = __import__("datetime").datetime.utcnow().date().isoformat()
    assert stand["blocked"] == [
        {"body_id": "braunschweig", "city": "Braunschweig", "status": "documents_blocked",
         "since": heute, "latest_paper": "2026-11-02"},
        {"body_id": "wolfsburg", "city": "Wolfsburg", "status": "blocked",
         "since": heute, "latest_paper": "2026-06-25"},
    ]


def test_eine_stadt_die_der_lauf_nicht_holt_haelt_den_stand_nicht_fest(client, cities_db):
    """Hildesheim steht seit dem 13.09.2026 hinter einer ALTCHA-Prüfung und
    ist in der Registry aus. Auf Prod stand deshalb „Stand: 13.09.2026" über
    einer Seite, deren übrige Städte am 09.11. abgeglichen waren — und über
    Hildesheim selbst kein Wort."""
    from council.cities.registry import BODIES

    assert not BODIES["hildesheim"].active and BODIES["hildesheim"].access_blocked
    cities_db.upsert_body(Body("hildesheim", "Hildesheim", "NI", "allris_classic"))
    cities_db.upsert_batch(Batch(papers=[
        Paper("hi:p:1", "hildesheim", "Altes Papier", date="2026-09-07")]))
    cities_db.put_annotation("paper", "hi:p:1", *FIT_FASSUNG, _urteil("missing"), "fw")
    with cities_db._conn:
        cities_db._conn.execute(
            "UPDATE bodies SET last_fetched='2026-09-13T08:00:00' WHERE id='hildesheim'")
        cities_db._conn.execute(
            "UPDATE bodies SET last_fetched='2026-11-09T18:36:00' WHERE id='osnabrueck'")
    stand = client.get("/api/council/cities/ideas/fields").json()["data_status"]
    assert stand["as_of"] == "2026-11-09"
    assert {"body_id": "hildesheim", "city": "Hildesheim", "status": "blocked",
            "since": "2026-09-13", "latest_paper": "2026-09-07"} in stand["blocked"]
    assert "hildesheim" not in {h["body_id"] for h in stand["lagging"]}
