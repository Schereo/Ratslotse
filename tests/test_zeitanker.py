"""Zeit- und Titelanker der KI-Frage: Nennt die Frage einen Monat oder ein Jahr
(``qa.zeitfenster``) oder ein seltenes Wort, das als Wortteil in einem Titel
steht (``qa.titel_anker_ids``), kommen diese Beschlüsse in den Rerank-Pool.
Anlass: die Gutschein-Resolution vom 27.02.2012 fehlte unter 40 Kandidaten,
mit und ohne Jahreszahl in der Frage (04./05.12.2026)."""
from council.qa import titel_anker_ids, zeitfenster
from council.scraper import CouncilSession
from council.store import CouncilStore


def test_monat_und_jahr_werden_fenster():
    assert zeitfenster("Was hat der Rat im Februar 2012 zum Gutscheinsystem beschlossen?") == [
        ("2012-02-01", "2012-02-31")]
    assert zeitfenster("Was wurde 2012 zum Gutscheinsystem beschlossen?") == [("2012-01-01", "2012-12-31")]


def test_offene_angaben_viele_jahre_und_vorlagennummern_sind_kein_fenster():
    assert zeitfenster("Was ist seit 2018 zum Radverkehr passiert?") == []
    assert zeitfenster("Was beschloss der Rat im März 2015, im Mai 2016 und 2017?") == []
    assert zeitfenster("Was steht in Vorlage 12/0042/1?") == []


def test_seltenes_fragewort_trifft_als_wortteil_im_titel(tmp_path):
    store = CouncilStore(tmp_path / "council.sqlite")
    store.save_session(CouncilSession(1, "Rat", "2012-02-27", "17:00", "PFL"))
    titel = ["Ratsresolution zur Abschaffung des Gutscheinsystems nach Asylbewerberleistungsgesetz",
             *[f"Unterbringung von Flüchtlingen {n}" for n in range(40)]]
    with store._conn:
        for pos, t in enumerate(titel):
            store._insert_decision(1, pos, "decision", None, f"Ö {pos}", t, None,
                                   "accepted", None, None, None, [], None, None, None)
    resolution = store._conn.execute("SELECT id FROM council_decisions WHERE position = 0").fetchone()[0]
    # „Gutscheinsystem“ steht in einem Titel (selten), „Flüchtlinge“ in 40 (zu häufig).
    assert titel_anker_ids(store, "Wurde im Rat jemals über das Gutscheinsystem für Flüchtlinge gesprochen?") == [
        resolution]
