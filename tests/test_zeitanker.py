"""Zeitanker der KI-Frage (``qa.zeitfenster``): Nennt die Frage einen Monat oder
ein Jahr, kommen Beschlüsse dieses Zeitraums in den Rerank-Pool. Anlass: die
Gutschein-Resolution vom 27.02.2012 fehlte unter 40 Kandidaten (04.12.2026)."""
from council.qa import zeitfenster


def test_monat_und_jahr_werden_fenster():
    assert zeitfenster("Was hat der Rat im Februar 2012 zum Gutscheinsystem beschlossen?") == [
        ("2012-02-01", "2012-02-31")]
    assert zeitfenster("Was wurde 2012 zum Gutscheinsystem beschlossen?") == [("2012-01-01", "2012-12-31")]


def test_offene_angaben_viele_jahre_und_vorlagennummern_sind_kein_fenster():
    assert zeitfenster("Was ist seit 2018 zum Radverkehr passiert?") == []
    assert zeitfenster("Was beschloss der Rat im März 2015, im Mai 2016 und 2017?") == []
    assert zeitfenster("Was steht in Vorlage 12/0042/1?") == []
