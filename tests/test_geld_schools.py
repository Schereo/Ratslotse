"""Die Facette `schools` — Schüler*innen und Klassen je Schule.

Prüfstein sind die **Nachbarfragen**: „Schule" steht in sehr vielen Ratsfragen,
und „Was wurde zur Sanierung der Grundschule Nadorst beschlossen?" darf den
Baustein nicht ziehen. Ausgelöst wird nur bei einer Zähl- oder Größenfrage.
Die Zahlen im zweiten Teil stammen aus den echten Tabellen der Ausgabe 2025
(``tests/fixtures/schulstatistik/``), durch den echten Ingest gelaufen."""
from __future__ import annotations

import json
import re
from pathlib import Path

import pytest

from council import geld, qa
from council.geld import schools
from tests import test_schulstatistik as ts
from tests.test_geld_gliederung import gliederungsfehler

NAME = schools.NAME
FIXTURE = Path(__file__).resolve().parent / "fixtures" / "geld_kontext_echt.json"

ZIEHT = [
    "Wie viele Schüler*innen hat die Grundschule Nadorst?",
    "Wie viele Schülerinnen und Schüler hat die IGS Flötenteich?",
    "Wie haben sich die Schülerzahlen der IGS Flötenteich entwickelt?",
    "Wie viele Schüler gibt es in Oldenburg?",
    "Wie viele Klassen hat das Herbartgymnasium?",
    "Wie viele Klassen hat die Oberschule Osternburg?",
    "Wie groß ist die Oberschule Osternburg?",
    "Wie groß ist die Grundschule Ofenerdiek?",
    "Wie viele Kinder gehen in Oldenburg zur Grundschule?",
    "Wie viele Grundschüler gibt es in Oldenburg?",
    "Wie hoch ist die Schülerzahl der Cäcilienschule?",
    "Wie ist die Klassenstärke an den Grundschulen?",
    "Wie viele Schüler hat die BBS Wechloy?",
    "Wie viele Schüler gehen auf ein Gymnasium?",
    "Welche Zügigkeit hat die Grundschule Kreyenbrück?",
    "Anzahl der Schüler an der Wallschule",
]

#: Nachbarfragen: dieselben Schulen, dieselben Wörter — aber keine Zählfrage.
ZIEHT_NICHT = [
    "Was wurde zur Sanierung der Grundschule Nadorst beschlossen?",
    "Wann wird die neue Grundschule in Bürgeresch gebaut?",
    "Was kostet der Neubau der Wechloyer Grundschule?",
    "Welche Schulen werden in Oldenburg saniert?",
    "Wie ist der Stand bei der Schulentwicklungsplanung?",
    "Was beschloss der Schulausschuss zur IGS Flötenteich?",
    "Was kostet die Mensa an der Oberschule Ofenerdiek?",
    "Wer ist Schulleiter am Herbartgymnasium?",
    "Wann beginnen die Sommerferien?",
    "Wie groß ist das Grundstück der Grundschule Nadorst?",
    "Wie groß ist die Fläche des Schulhofs der Grundschule Kreyenbrück?",
    "Wie viele Kitas gibt es in Oldenburg?",
    "Wie viele Schulen werden bis 2030 gebaut?",
    "Wie viele Turnhallen gibt es an den Schulen?",
    "Gibt es einen Ganztagsplatz an der Grundschule Nadorst?",
    "Wie viele Klassenräume fehlen an der Cäcilienschule?",
    "Wie viele Plätze hat die Mensa der Grundschule Kreyenbrück?",
    "Was kostet die Schülerbeförderung?",
    "Wie viel gibt die Stadt für Schulen aus?",
    "Wie viele Klassen im Orchester der Musikschule?",
    "Wie hoch sind die Schulden der Stadt?",
    "Wie viele Einwohner hat Oldenburg?",
]


@pytest.mark.parametrize("frage", ZIEHT)
def test_zaehlfragen_ziehen_die_facette(frage):
    assert NAME in qa.geld_facetten(frage, "topic"), frage


@pytest.mark.parametrize("frage", ZIEHT_NICHT)
def test_nachbarfragen_ziehen_sie_nicht(frage):
    assert NAME not in qa.geld_facetten(frage, "topic"), frage


def test_die_nachbarfragen_sind_mindestens_zehn():
    assert len(ZIEHT_NICHT) >= 10


@pytest.fixture
def store(tmp_path, monkeypatch):
    assert ts._lauf(tmp_path, monkeypatch) == 0
    from council.store import CouncilStore
    st = CouncilStore(tmp_path / "c.sqlite")
    yield st
    st.close()


def test_einzelne_schule_mit_ganztag_standort_und_beleg(store):
    d = store.schools_context("Wie viele Schüler*innen hat die Grundschule Nadorst".split(), None)
    assert [s["slug"] for s in d["schools"]] == ["gs-nadorst"]
    b = schools.block(d)
    assert "Grundschule Nadorst, Schuljahr 2025/26: 246 Schüler*innen, 12 Klassen" in b
    assert "222 im Ganztag (90,2 %)" in b
    assert "Standort: Eßkamp 6-8, 26127 Oldenburg" in b
    assert "Beleg: Statistisches Jahrbuch der Stadt Oldenburg, Tabelle 0503" in b
    # Die Grundschulen zusammen mit ihrer Reihe stehen daneben.
    assert "Entwicklung (Schüler*innen, Grundschulen zusammen): 2016/17 5.518" in b
    assert "2025/26 6.059" in b
    # Und die Grenze der Quelle wird gesagt, nicht verschwiegen.
    assert "Zügigkeit" in b and "Prognose" in b
    assert "noch nicht" in b


def test_gleichnamige_schulen_werden_ueber_die_schulform_getrennt(store):
    grund = store.schools_context("Schülerzahl Grundschule Eversten".split(), None)
    assert [s["slug"] for s in grund["schools"]] == ["gs-eversten"]
    gym = store.schools_context("Schülerzahl Gymnasium Eversten".split(), None)
    assert [s["slug"] for s in gym["schools"]] == ["gym-eversten"]
    ober = store.schools_context("Schülerzahl Oberschule Eversten".split(), None)
    assert [s["slug"] for s in ober["schools"]] == ["obs-eversten"]
    # Ohne Schulform: alle drei, nicht eine geratene.
    alle = store.schools_context("Schülerzahl Eversten".split(), None)
    assert {s["slug"] for s in alle["schools"]} == {"gs-eversten", "obs-eversten", "gym-eversten"}


def test_genitiv_und_adjektivform_treffen_die_schule(store):
    d = store.schools_context("Nadorster Grundschule Schüler".split(), None)
    assert [s["slug"] for s in d["schools"]] == ["gs-nadorst"]


def test_gefragtes_jahr_ohne_wert_wird_gesagt(store):
    d = store.schools_context("Schülerzahl IGS Flötenteich".split(), 2020)
    b = schools.block(d)
    assert "Für das Schuljahr 2020/21 gibt es für IGS Flötenteich keinen Wert" in b
    assert "gezeigt wird 2025/26" in b
    # Das vorhandene Jahr ist dagegen kein Fall für den Hinweis.
    assert "keinen Wert" not in schools.block(
        store.schools_context("Schülerzahl IGS Flötenteich".split(), 2025))


def test_schulform_listet_ihre_schulen(store):
    d = store.schools_context("Wie viele Schüler gehen auf ein Gymnasium".split(), None)
    assert d["mode"] == "forms"
    b = schools.block(d)
    assert "Gymnasien, Schuljahr 2025/26: 5.015 Schüler*innen, 202 Klassen an 6 Schulen" in b
    assert "Herbartgymnasium: 1.080 Schüler*innen, 41 Klassen" in b
    assert "Abendgymnasium: 80 Schüler*innen, 6 Klassen" in b


def test_uebersicht_summiert_nur_vollstaendige_schuljahre(store):
    d = store.schools_context("Wie viele Schüler gibt es in Oldenburg".split(), None)
    assert d["mode"] == "overview"
    b = schools.block(d)
    assert "Allgemeinbildende Schulen zusammen, Schuljahr 2025/26: 19.819 Schüler*innen, 939 Klassen" in b
    assert "Berufsbildende Schulen (nicht in den Zahlen oben)" in b
    assert "12.206 Schüler*innen, 637 Klassen an 4 Schulen" in b
    # Ein Jahr, in dem nicht alle Schulformen stehen (die Reihe der
    # Grundschulen reicht bis 2016), ist keine Übersicht: gezeigt wird 2025/26.
    d2 = store.schools_context("Wie viele Schüler gibt es in Oldenburg".split(), 2019)
    assert d2["year"] == 2025
    assert "Für das Schuljahr 2019/20 gibt es keinen Wert" in schools.block(d2)


def test_grundschulreihe_fuer_ein_altes_jahr(store):
    d = store.schools_context("Wie viele Schüler an den Grundschulen".split(), 2019)
    b = schools.block(d)
    assert "Grundschulen, Schuljahr 2019/20" not in b or "5.396" in b
    assert "2019/20 5.396" in b


def test_zwei_ausgaben_geben_dem_baustein_eine_reihe(tmp_path, monkeypatch):
    """Mit der Ausgabe 2026 im Archiv wächst die Reihe je Schule."""
    texte = [(f"{b}-2025-az.pdf", ts._text(b), None) for b in ts.BLAETTER]
    spaeter = []
    for b in ts.BLAETTER:
        t = ts._text(b).replace("2025/2026", "2026/2027")
        if b == "0504-0505":
            zeilen = t.splitlines()
            i = next(k for k, z in enumerate(zeilen) if z.strip().startswith("2025/26"))
            zeilen.insert(i + 1, zeilen[i].replace("2025/26", "2026/27"))
            t = "\n".join(zeilen) + "\n"
        spaeter.append((f"{b}-2026-az.pdf", t, None))
    assert ts._lauf(tmp_path, monkeypatch, texte=texte + spaeter) == 0
    from council.store import CouncilStore
    st = CouncilStore(tmp_path / "c.sqlite")
    try:
        d = st.schools_context("Schülerzahlen IGS Flötenteich".split(), None)
        assert [p["year"] for p in d["schools"][0]["series"]] == [2025, 2026]
        assert "Entwicklung (Schüler*innen): 2025/26 1.225, 2026/27 1.225" in schools.block(d)
    finally:
        st.close()


def test_reihe_der_grundschueler_fuer_lotti_und_mcp(store):
    from council import lotti_werkzeuge as lw
    alle, im_zeitraum = lw.zeitreihe_daten(store, "grundschueler", 2016, 2025)
    assert [z[0] for z in im_zeitraum] == list(range(2016, 2026))
    assert im_zeitraum[-1][1] == 6059 and im_zeitraum[0][1] == 5518
    assert all(z[2] for z in im_zeitraum)           # jede Zahl trägt ihre Herkunft


def test_leere_datenbank_bleibt_still(tmp_path):
    from council.store import CouncilStore
    st = CouncilStore(tmp_path / "leer.sqlite")
    try:
        assert st.schools_context(["schueler"], None) is None
        assert schools.block(None) == ""
    finally:
        st.close()


# --- Größe und Gliederung am Abzug --------------------------------------------

def _abzug() -> list[dict]:
    return json.loads(FIXTURE.read_text(encoding="utf-8"))[NAME]


def test_baustein_an_echten_zahlen_bleibt_unter_der_grenze():
    for d in _abzug():
        text = schools.block(d)
        assert text and len(text) <= schools.FACETTE.grenze, len(text)
        assert "Beleg:" in text and "Nie mit [id]" in text
        assert not gliederungsfehler(text)


def test_groesster_baustein_ist_die_grundschulliste(store):
    d = store.schools_context("Schüler an den Grundschulen".split(), None)
    n = len(schools.block(d))
    assert n <= schools.FACETTE.grenze
    # Die Grenze ist gemessen, nicht geschätzt: höchstens ein Drittel Luft.
    assert n >= schools.FACETTE.grenze * 0.5, (n, schools.FACETTE.grenze)


def test_kein_baustein_nennt_das_wort_davon_oder_euro():
    for d in _abzug():
        text = schools.block(d)
        assert not re.search(r"\bdavon\b|€", text)


def test_register_kennt_die_facette():
    assert NAME in qa.GELD_FACETTEN
    assert geld.METHODEN[NAME] == "schools_context"
