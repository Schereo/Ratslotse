"""Ein Beschluss muss in seinem Protokoll vorkommen (council/protocols.py).

Anlass (29.11.2026): An der Sitzung des Kulturausschusses vom 18.11.2025 hingen
25 Beschlüsse, die das Extraktionsmodell erfunden hat — eine
„Schulentwicklungsplanung 2025 – 2035", abgelehnte Anträge echter Fraktionen.
Drei Monate standen sie öffentlich auf der Seite. Die Titel unten sind die
echten aus dem Bestand; der Protokolltext ist auf die Kopfzeilen gekürzt.
"""
from __future__ import annotations

import sys
from pathlib import Path
from types import SimpleNamespace

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "scripts"))

from council import protocols  # noqa: E402
from council.store import CouncilStore  # noqa: E402

PROTOKOLL = """Protokoll über die öffentliche Sitzung des Kulturausschusses
Sitzungsdatum: Dienstag, den 18.11.2025
zu 5 Haushalt 2026 - Verwaltungsentwurf - Teilhaushalt Kultur, Museen, Sport
Vorlage: 25/0677
Der Bericht wird zur Kenntnis genommen.
zu 6 Neufestsetzung der Satzung der Stadt Oldenburg über die Nutzung von Räu-
men in städtischen Kultureinrichtungen
Der als Anlage beigefügte Entwurf der Satzung der Stadt Oldenburg (Oldb) zur Änderung der
Satzung über die Nutzung von Räumen wird beschlossen. Einstimmig angenommen.
zu 10 Kulturförderung in 2026
Der Bericht wird zur Kenntnis genommen.
zu 11 Nachtkultur in Oldenburg - Sachstand
"""

ECHT = [
    {"item_number": "5", "title": "Haushalt 2026 - Verwaltungsentwurf - Teilhaushalt Kultur, Museen, Sport",
     "official_text": "Der Bericht wird zur Kenntnis genommen."},
    # Silbentrennung am Zeilenende („Räu-\nmen") darf den Beleg nicht kosten.
    {"item_number": "6", "title": "Neufestsetzung der Satzung der Stadt Oldenburg über die Nutzung von Räumen in städtischen Kultureinrichtungen",
     "official_text": "Der als Anlage beigefügte Entwurf der Satzung wird beschlossen."},
    {"item_number": "10", "title": "Kulturförderung in 2026", "official_text": None},
    {"item_number": "11", "title": "Nachtkultur in Oldenburg - Sachstand", "official_text": None},
]
ERFUNDEN = [
    {"item_number": "9.2", "title": "Schulentwicklungsplanung 2025 - 2035; hier: Grundschulen",
     "official_text": "Der Schulausschuss empfiehlt dem Verwaltungsausschuss einstimmig, dem Rat der Stadt "
                      "Oldenburg die als Anlage 2 beigefügte Schulentwicklungsplanung zur Kenntnis zu geben."},
    {"item_number": "10", "title": "Antrag der Fraktion DIE LINKE.: Kostenfreies Mittagessen an Oldenburger Schulen",
     "official_text": "Der Schulausschuss lehnt den Antrag ab."},
    {"item_number": "18", "title": "Antrag der Fraktion BSW: Einführung eines Schulfachs „Glück und Lebensfreude“",
     "official_text": "Der Schulausschuss lehnt den Antrag der Fraktion BSW ab.",
     "sub_votes": [{"description": "Abstimmung über den Antrag", "outcome": "abgelehnt"}]},
]


@pytest.mark.parametrize("d", ECHT, ids=lambda d: d["item_number"])
def test_echte_punkte_sind_belegt(d):
    assert protocols.decision_supported(d, protocols._norm_support(PROTOKOLL))


@pytest.mark.parametrize("d", ERFUNDEN, ids=lambda d: d["item_number"])
def test_erfundene_punkte_sind_es_nicht(d):
    assert not protocols.decision_supported(d, protocols._norm_support(PROTOKOLL))


def test_umformulierter_titel_haelt_ueber_den_wortlaut():
    """Den Titel hat das Modell umgeschrieben, der Beschlusstext steht aber
    wörtlich im Protokoll — das ist ein echter Punkt."""
    d = {"title": "Raumnutzung der Kultureinrichtungen neu geregelt",
         "official_text": "Der als Anlage beigefügte Entwurf der Satzung der Stadt Oldenburg (Oldb) "
                          "zur Änderung der Satzung über die Nutzung von Räumen wird beschlossen."}
    assert protocols.decision_supported(d, protocols._norm_support(PROTOKOLL))


def test_kurzer_titel_laesst_sich_nicht_pruefen_und_bleibt():
    assert protocols.decision_supported({"title": "Verschiedenes"}, "")


def test_einzelne_unbelegte_bleiben_stehen():
    """Sechs einzelne unbelegte Titel im Bestand sind umformulierte echte
    Punkte — erst ein Block gilt als erfunden."""
    behalten, verworfen = protocols.split_unsupported(ECHT + ERFUNDEN[:2], PROTOKOLL)
    assert verworfen == [] and len(behalten) == len(ECHT) + 2


def test_ein_block_wird_verworfen_die_echten_bleiben():
    behalten, verworfen = protocols.split_unsupported(ECHT + ERFUNDEN, PROTOKOLL)
    assert [d["item_number"] for d in behalten] == ["5", "6", "10", "11"]
    assert len(verworfen) == protocols.UNSUPPORTED_BLOCK == 3
    # Teilabstimmungen hängen am Beschluss und gehen mit ihm.
    assert verworfen[-1]["sub_votes"]


def test_extract_protocol_gibt_den_block_nicht_weiter(monkeypatch):
    monkeypatch.setattr(protocols, "_extract_one", lambda text, model=None: (
        {"protocol_nr": "KulturA 07/25", "decisions": ECHT + ERFUNDEN, "attendance": []},
        SimpleNamespace(prompt_tokens=1, completion_tokens=1)))
    data, _usage = protocols.extract_protocol(PROTOKOLL)
    assert len(data["decisions"]) == len(ECHT)
    assert [d["item_number"] for d in data["unsupported_dropped"]] == ["9.2", "10", "18"]


def test_ein_scan_ohne_text_geht_nicht_ans_modell(monkeypatch):
    """Elf Zeichen (ein Seitenumbruch je Seite) ergaben am 01.06.2015 einen
    „Antrag der BSW-Fraktion“ samt acht Anwesenden — unter dem Block-Wächter."""
    def darf_nicht(*a, **k):
        raise AssertionError("das Modell wurde gerufen")

    monkeypatch.setattr(protocols, "_extract_one", darf_nicht)
    data, usage = protocols.extract_protocol("\f" * 11)
    assert data["decisions"] == [] and data["attendance"] == [] and data["empty_text"] is True
    assert usage.prompt_tokens == 0


def test_protokoll_einer_anderen_sitzung_wird_erkannt():
    kopf = "Nr. BahnA 04/13\nProtokoll über die öffentliche Sitzung\nSitzungsdatum: Mittwoch, den 27.11.2013\n"
    assert protocols.foreign_session_date(kopf, "2013-10-30") == "2013-11-27"
    assert protocols.foreign_session_date(kopf, "2013-11-27") is None
    assert protocols.foreign_session_date("Protokoll ohne Datumszeile", "2013-10-30") is None


def test_je_punktnummer_ein_beschluss_mit_dem_ergebnis_der_abstimmung():
    """Rat 19.03.2012, TOP 10.1: erst „angenommen“ aus der Übersicht, dann
    „abgelehnt“ aus der Abstimmung — das Ratsinfo sagt abgelehnt. Und
    Verkehrsausschuss 16.04.2012, TOP 10.2: derselbe Punkt mit kürzerem Titel."""
    doppelt = [
        {"item_number": "10.1", "title": "Abgeordnetenwatch", "outcome": "accepted", "vote": "majority"},
        {"item_number": "10.2", "title": "Verkehrssituation in Krusenbusch (SPD-Fraktion vom 20.03.2012)",
         "outcome": "noted"},
        {"item_number": "10.1", "title": "Abgeordnetenwatch", "outcome": "rejected", "vote": "majority",
         "sub_votes": [{"description": "Änderungsantrag"}]},
        {"item_number": "10.2", "title": "Verkehrssituation in Krusenbusch", "outcome": "accepted",
         "vote": "unanimous", "official_text": "Die Verwaltung wird beauftragt …"},
        {"item_number": "10.3", "title": "Bericht aus einer Anlage", "outcome": "noted"},
        {"item_number": "10.3", "title": "Derselbe Punkt, nur aus der Anlage", "outcome": None},
        {"item_number": None, "title": "Ohne Nummer", "outcome": "noted"},
    ]
    aus = protocols.drop_repeated_items(doppelt)
    assert [(d["item_number"], d["title"], d["outcome"]) for d in aus] == [
        ("10.1", "Abgeordnetenwatch", "rejected"),
        ("10.2", "Verkehrssituation in Krusenbusch (SPD-Fraktion vom 20.03.2012)", "accepted"),
        ("10.3", "Bericht aus einer Anlage", "noted"),
        (None, "Ohne Nummer", "noted"),
    ]
    assert aus[0]["sub_votes"] == [{"description": "Änderungsantrag"}]
    assert aus[1]["vote"] == "unanimous"


def test_ein_erfundener_eintrag_verdraengt_den_echten_punkt_gleicher_nummer_nicht():
    echt = {"item_number": "10", "title": "Kulturförderung in 2026", "official_text": None, "outcome": "noted"}
    erfunden = {"item_number": "10", "title": "Antrag der Fraktion DIE LINKE.: Kostenfreies Mittagessen",
                "official_text": "Der Schulausschuss lehnt den Antrag ab.", "outcome": "rejected", "vote": "majority"}
    aus = protocols.drop_repeated_items([echt, erfunden], PROTOKOLL)
    assert [(d["title"], d["outcome"]) for d in aus] == [("Kulturförderung in 2026", "noted")]


def test_extract_protocol_ohne_befund_meldet_leer(monkeypatch):
    monkeypatch.setattr(protocols, "_extract_one", lambda text, model=None: (
        {"decisions": list(ECHT), "attendance": []},
        SimpleNamespace(prompt_tokens=1, completion_tokens=1)))
    data, _usage = protocols.extract_protocol(PROTOKOLL)
    assert data["unsupported_dropped"] == [] and len(data["decisions"]) == len(ECHT)


# ---- Das Aufräum-Skript ------------------------------------------------------

def _bestand(tmp_path) -> Path:
    db = tmp_path / "council.sqlite"
    store = CouncilStore(db)
    with store._conn:
        store._conn.execute(
            "INSERT INTO council_sessions (ksinr, committee, session_date, session_time, "
            " location, fetched_at) VALUES (4397, 'Kulturausschuss', '2025-11-18', "
            "'17:00', 'Alte Fleiwa', '2026-11-29')")
    store.save_protocol(4397, {"document_id": 304264, "url": "https://example.org/p.pdf"},
                        {"protocol_nr": "KulturA 07/25"}, PROTOKOLL + "x" * 600, 16, "test",
                        ECHT + ERFUNDEN, [])
    ids = [r[0] for r in store._conn.execute(
        "SELECT id FROM council_decisions WHERE ksinr = 4397 ORDER BY position")]
    with store._conn:
        # Ähnlichkeiten in BEIDE Richtungen: vom erfundenen weg und auf ihn zu.
        store._conn.execute(
            "INSERT INTO council_similar (decision_id, neighbor_id, rank, score) "
            "VALUES (?, ?, 1, 0.9)", (ids[-1], ids[0]))
        store._conn.execute(
            "INSERT INTO council_similar (decision_id, neighbor_id, rank, score) "
            "VALUES (?, ?, 1, 0.9)", (ids[0], ids[-1]))
        store._conn.execute(
            "INSERT INTO council_similar (decision_id, neighbor_id, rank, score) "
            "VALUES (?, ?, 2, 0.8)", (ids[0], ids[1]))
    store.close()
    return db


def test_skript_berichtet_ohne_zu_loeschen(tmp_path, monkeypatch, capsys):
    import fix_unsupported_decisions as fix

    db = _bestand(tmp_path)
    monkeypatch.setattr(sys, "argv", ["x", "--db", str(db), "--konten-db", str(tmp_path / "keine.sqlite")])
    assert fix.main() == 0
    aus = capsys.readouterr().out
    assert "3 von 7 Beschlüssen ohne Beleg" in aus and "Nur Bericht" in aus
    store = CouncilStore(db)
    assert store._conn.execute("SELECT COUNT(*) FROM council_decisions").fetchone()[0] == 8
    store.close()


def test_skript_loescht_block_samt_teilabstimmung_und_verweisen(tmp_path, monkeypatch, capsys):
    import fix_unsupported_decisions as fix

    db = _bestand(tmp_path)
    argv = ["x", "--db", str(db), "--konten-db", str(tmp_path / "keine.sqlite"), "--ausfuehren"]
    monkeypatch.setattr(sys, "argv", argv)
    assert fix.main() == 0
    store = CouncilStore(db)
    titel = [r[0] for r in store._conn.execute(
        "SELECT title FROM council_decisions WHERE ksinr = 4397 ORDER BY position")]
    assert titel == [d["title"] for d in ECHT]          # vier echte, keine Teilabstimmung mehr
    # Nur die Ähnlichkeit zwischen zwei echten Beschlüssen überlebt.
    assert store._conn.execute("SELECT COUNT(*) FROM council_similar").fetchone()[0] == 1
    store.close()
    capsys.readouterr()
    # Ein zweiter Lauf findet nichts mehr.
    monkeypatch.setattr(sys, "argv", argv)
    assert fix.main() == 0
    assert "Kein Block" in capsys.readouterr().out
