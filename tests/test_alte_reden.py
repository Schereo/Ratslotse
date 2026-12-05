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


def test_alte_reden_kommen_nach_hinten_und_gedeckelt():
    from council.qa import ALTE_REDEN_MAX, alte_reden_hinten

    alt = [{"id": i, "session_date": "2012-03-08"} for i in range(10)]
    neu = [{"id": 100, "session_date": "2025-06-01"}]
    aus = alte_reden_hinten(alt + neu, "2018-12-05")
    assert [d["id"] for d in aus] == [100, *range(ALTE_REDEN_MAX)]
    assert len(alte_reden_hinten(alt, "2018-12-05")) == 2 * ALTE_REDEN_MAX  # nichts Neueres zum Thema
    assert alte_reden_hinten(alt + neu, None) == alt + neu                   # Rückblick: unverändert
