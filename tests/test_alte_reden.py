"""Alte Reden dämpfen (``qa.alte_reden_grenze``): Wer nach dem Heute fragt,
bekommt Reden von vor acht Jahren gedämpft; wer zurückblickt, nicht. Anlass:
Gold-Lauf 04.12.2026 nach dem Nachholen des Archivs 2006–2017 — 200 von 1.243
gelesenen Reden waren alt, 54 statt 42 Belege fehlten."""
from datetime import date

from council.qa import alte_reden_grenze

HEUTE = date(2026, 12, 5)


def test_frage_nach_dem_heute_daempft_reden_vor_acht_jahren():
    assert alte_reden_grenze("Wie hoch ist der Hebesatz der Grundsteuer B?", HEUTE) == "2018-12-05"
    assert alte_reden_grenze("Was wurde 2022 zum Radverkehr beschlossen?", HEUTE) == "2018-12-05"


def test_rueckblick_und_alter_zeitraum_daempfen_nicht():
    assert alte_reden_grenze("Wurde im Rat jemals über das Gutscheinsystem gesprochen?", HEUTE) is None
    assert alte_reden_grenze("Gab es früher eine Straßenbahn?", HEUTE) is None
    assert alte_reden_grenze("Was hat der Rat im Februar 2012 beschlossen?", HEUTE) is None
