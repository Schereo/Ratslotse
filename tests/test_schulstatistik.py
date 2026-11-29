"""Die Schulstatistik des Jahrbuchs (council/schulstatistik.py).

Die Fixtures unter ``tests/fixtures/schulstatistik/`` sind der **Layout-Text der
echten PDFs** der Ausgabe 2025 (Schuljahr 2025/26), abgerufen am 29.11.2026 von
oldenburg.de — nicht erfundene Zeilen. Das ist keine Äußerlichkeit: Der
Standardmodus von pypdf liest diese Blätter spaltenweise und trennt die Namen
von ihren Zahlen; erst der Layout-Modus hält eine Schule in einer Zeile.

Gemessen an diesen Texten: 57 Schulen in 7 Schulformen, 15 Schulform-Zeilen
(6 aus Tabelle 0501, 9 weitere Schuljahre der Grundschulen aus 0504), 17
Ganztagsgrundschulen, 62 von 62 Standorten zugeordnet.
"""
from __future__ import annotations

import importlib.util
import json
import re
import sys
from pathlib import Path

import pytest

from council import herkunft as h
from council import schulstatistik as ss
from council.store import CouncilStore

FIX = Path(__file__).resolve().parent / "fixtures" / "schulstatistik"
WURZEL = Path(__file__).resolve().parents[1]

BLAETTER = ["0501-0502", "0503", "0503-1", "0504-0505", "0507-1-0508",
            "0509-0510", "0511-0512"]


def _text(blatt: str) -> str:
    return (FIX / f"{blatt}-2025.txt").read_text()


def _ersetze(text: str, alt: str, neu: str) -> str:
    """Das erste ``alt`` durch ``neu`` ersetzen, ohne auf die Leerzeichen des
    Layouts zu bauen: Verglichen wird Wort für Wort, die Abstände der Vorlage
    bleiben erhalten (gleiche Wortzahl vorausgesetzt)."""
    a, n = alt.split(), neu.split()
    assert len(a) == len(n), (alt, neu)
    m = re.search(r"\s+".join(re.escape(w) for w in a), text)
    assert m, alt
    abstaende = re.findall(r"\s+", m.group(0)) + [""]
    neu_text = "".join(w + sp for w, sp in zip(n, abstaende))
    return text[:m.start()] + neu_text + text[m.end():]


def _ausgabe(ersetzen: dict[str, str] | None = None, jahr: int = 2025,
             schuljahr_neu: str | None = None) -> list[tuple[str, dict]]:
    """Alle Blätter einer Ausgabe, gelesen — optional mit Textersatz je Blatt
    (``{blatt: "alt→neu"}`` als Paar) und umgestelltem Schuljahr."""
    aus = []
    for b in BLAETTER:
        text = _text(b)
        for alt, neu in (ersetzen or {}).get(b, []):
            text = _ersetze(text, alt, neu)
        if schuljahr_neu:
            text = text.replace("2025/2026", schuljahr_neu)
        aus.append((f"{b}-{jahr}-az.pdf", ss.lies_blatt(text)))
    return aus


def _tab(blatt: str, nr: str, **kw) -> ss.Tabelle:
    return dict(_ausgabe(**kw))[f"{blatt}-2025-az.pdf"][nr]


# --- Lesen und Proben -------------------------------------------------------

def test_alle_tabellen_bestehen_ihre_proben():
    gelesen = dict(_ausgabe())
    for blatt, tabellen in gelesen.items():
        for nr, t in tabellen.items():
            assert not t.fehler, (blatt, nr, t.fehler)
            assert t.proben, (blatt, nr)
            assert t.year == 2025


def test_zeilen_je_schulform_gemessen():
    zahl = {"0503": 28, "0503-1": 17, "0505": 3, "0507-1": 4, "0508": 6,
            "0509": 4, "0510": 8, "0511": 4}
    gelesen = {nr: t for _, tabs in _ausgabe() for nr, t in tabs.items()}
    for nr, n in zahl.items():
        assert len(gelesen[nr].zeilen) == n, nr
    assert len(gelesen["0501"].zeilen) == 6
    assert len(gelesen["0504"].zeilen) == 10


def test_grundschultabelle_an_echtem_wortlaut():
    t = _tab("0503", "0503")
    nadorst = next(z for z in t.zeilen if z["slug"] == "gs-nadorst")
    assert (nadorst["pupils"], nadorst["classes"]) == (246, 12)
    assert (t.summe["pupils"], t.summe["classes"]) == (6059, 299)
    # „Bürgeresch²" trägt eine Hochzahl, „Eversten" ist die katholische Schule.
    assert next(z for z in t.zeilen if z["slug"] == "gs-buergeresch")["pupils"] == 199
    assert next(z for z in t.zeilen if z["slug"] == "gs-eversten")["pupils"] == 149


def test_umbenennungen_und_tippfehler_ueber_die_tabellen():
    # 0503 schreibt „Dietrichsfeld", 0503-1 „Drietrichsfeld".
    assert _tab("0503", "0503").zeilen and any(
        z["slug"] == "gs-dietrichsfeld" and z["printed"] == "Dietrichsfeld"
        for z in _tab("0503", "0503").zeilen)
    assert any(z["slug"] == "gs-dietrichsfeld" and z["printed"] == "Drietrichsfeld"
               for z in _tab("0503-1", "0503-1").zeilen)
    # „Harlingerstraße (katholische Grundschule)" in der Ganztagstabelle.
    assert any(z["slug"] == "gs-harlingerstrasse" for z in _tab("0503-1", "0503-1").zeilen)
    # „Helene-Lange-Schule2": die Ziffer ist eine Fußnote.
    assert any(z["slug"] == "igs-helene-lange" for z in _tab("0504-0505", "0505").zeilen)
    # Der Name der Berufsschule bricht im PDF um.
    assert any(z["slug"] == "bbs-bztg" and z["pupils"] == 3789
               for z in _tab("0511-0512", "0511").zeilen)


def test_gleicher_name_je_schulform_verschiedene_schule():
    assert ss.schule_zu_namen("primary", "Eversten") == "gs-eversten"
    assert ss.schule_zu_namen("lower_secondary", "Oberschule Eversten") == "obs-eversten"
    assert ss.schule_zu_namen("academic", "Gymnasium Eversten") == "gym-eversten"
    # Ohne Schulform kein Raten: dieselbe Zeichenkette in der falschen Tabelle.
    assert ss.schule_zu_namen("academic", "Eversten") is None
    assert ss.schule_zu_namen("vocational", "Berufsbildende Schulen 3") == "bbs-3"


def test_norm_streicht_nur_klebende_fussnotenziffern():
    assert ss.norm("Helene-Lange-Schule2") == "helene lange schule"
    assert ss.norm("Bürgeresch²") == "buergeresch"
    assert ss.norm("Berufsbildende Schulen 3") == "berufsbildende schulen 3"
    assert ss.norm(".und Gestaltung") == "und gestaltung"


def test_summenprobe_reisst_bei_einer_falschen_zahl():
    t = _tab("0503", "0503", ersetzen={"0503": [("Nadorst 246",
                                                  "Nadorst 247")]})
    assert t.fehler and "Summenprobe gerissen" in t.fehler[0]
    assert not t.proben


def test_zwischensumme_reisst_einzeln():
    # Die Summe aller 28 stimmt weiter, die „Zwischensumme 1 bis 25" nicht.
    t = _tab("0503", "0503", ersetzen={"0503": [("5.578", "5.579")]})
    assert any("Zwischensumme" in f for f in t.fehler)


def test_unbekannte_schule_verwirft_die_tabelle_und_nennt_sie():
    t = _tab("0507-1-0508", "0507-1",
             ersetzen={"0507-1-0508": [("Oberschule Osternburg", "Oberschule Neustadt")]})
    assert any("Oberschule Neustadt" in f for f in t.fehler)
    assert not t.proben


def test_voll_plus_teilzeit_probe_der_berufsbildenden_schulen():
    t = _tab("0511-0512", "0511", ersetzen={"0511-0512": [("725 37", "726 37")]})
    assert any("Voll- plus Teilzeit" in f for f in t.fehler)


def test_prozentprobe_der_ganztagstabelle():
    t = _tab("0503-1", "0503-1", ersetzen={"0503-1": [("80,4%", "81,4%")]})
    assert any("Prozentprobe" in f for f in t.fehler)


def test_reihe_der_grundschulen():
    t = _tab("0504-0505", "0504")
    assert [z["year"] for z in t.zeilen] == list(range(2016, 2026))
    assert (t.zeilen[0]["pupils"], t.zeilen[-1]["pupils"]) == (5518, 6059)
    # Eine Lücke in der Reihe oder eine Überschrift, die anderes sagt, verwirft sie.
    luecke = _tab("0504-0505", "0504", ersetzen={"0504-0505": [("2018/19", "2019/20")]})
    assert luecke.fehler
    spanne = _tab("0504-0505", "0504", ersetzen={"0504-0505": [("2016/2017 bis", "2015/2016 bis")]})
    assert spanne.fehler


def test_schuljahr_muss_ein_folgejahr_sein():
    t = _tab("0503", "0503", schuljahr_neu="2025/2027")
    assert t.year is None and t.fehler


# --- Zusammenlegen: die Proben über Tabellen und Ausgaben ---------------------

def test_bestand_aus_einer_ausgabe():
    b = ss.zusammenlegen(_ausgabe())
    assert not b.gerissen and not b.nicht_pruefbar
    assert len(b.schulen) == 57
    assert len(b.ganztag) == 17
    # 6 aus 0501 plus 9 weitere Schuljahre der Grundschulen aus 0504.
    assert len(b.formen) == 15
    je_form: dict[str, int] = {}
    for slug, _ in b.schulen:
        je_form[ss.SCHULE[slug].form] = je_form.get(ss.SCHULE[slug].form, 0) + 1
    assert je_form == {"primary": 28, "comprehensive": 3, "lower_secondary": 4,
                       "academic": 6, "special_needs": 4, "nonmunicipal": 8,
                       "vocational": 4}
    # Die führende Zeile für 2025 ist die aus 0501 (mit Ausländeranteil).
    assert b.formen[("primary", 2025)]["tabelle"] == "0501"
    assert b.formen[("primary", 2025)]["foreign"] == 1255
    assert b.formen[("primary", 2016)]["tabelle"] == "0504"
    # Jede gelesene Tabelle hat eine bestandene Probe — eine Herkunft ohne
    # Probe lässt sich nicht bauen.
    assert all(v["proben"] for v in b.proben.values())


def test_jede_schule_der_liste_steht_im_bestand():
    b = ss.zusammenlegen(_ausgabe())
    assert {slug for slug, _ in b.schulen} == {s.slug for s in ss.SCHULEN}


def test_schulform_gegen_uebersicht_reisst():
    # Die Übersicht 0501 nennt für die Gymnasien eine Zahl mehr — aber die
    # Summe ihrer eigenen Zeilen geht dabei ebenfalls nicht mehr auf (die
    # Ausländerzeile ist die Gegenprobe), also reißt schon 0501 selbst.
    b = ss.zusammenlegen(_ausgabe(ersetzen={"0501-0502": [("5.015", "5.016")]}))
    assert ("academic", 2025) not in b.formen
    assert any("0501" in g and "Summenprobe" in g for g in b.gerissen)


def test_schulform_gegen_uebersicht_reisst_bei_stimmiger_uebersicht():
    # Übersicht in sich stimmig (Gymnasien und Summe zugleich geändert), aber
    # nicht mehr gleich der Summe der sechs Schulen.
    b = ss.zusammenlegen(_ausgabe(ersetzen={"0501-0502": [
        ("5.015", "5.016"), ("19.819", "19.820")]}))
    assert ("academic", 2025) not in b.formen
    assert any("Gymnasien" in g and "Nicht gespeichert" in g for g in b.gerissen)
    assert ("primary", 2025) in b.formen


def test_schulform_ohne_einzeltabelle_ist_nicht_pruefbar():
    ohne = [(n, {nr: t for nr, t in tabs.items() if nr != "0508"}) for n, tabs in _ausgabe()]
    b = ss.zusammenlegen(ohne)
    assert ("academic", 2025) not in b.formen
    assert any("Gymnasien" in z for z in b.nicht_pruefbar)


def test_reihe_gegen_einzeltabelle_reisst():
    b = ss.zusammenlegen(_ausgabe(ersetzen={"0504-0505": [("6.059", "6.060")]}))
    assert ("primary", 2016) not in b.formen
    assert any("0504" in g for g in b.gerissen)


def test_ganztag_gegen_grundschultabelle():
    b = ss.zusammenlegen(_ausgabe(ersetzen={"0503-1": [("Nadorst 246",
                                                         "Nadorst 247")]}))
    # Die Ganztagstabelle selbst reißt (Summe) — und damit fehlen alle 17 Zeilen.
    assert not b.ganztag
    assert any("0503-1" in g for g in b.gerissen)


def _zweite_ausgabe(aenderung: dict | None = None, reihe_2024: str | None = None):
    """Eine erfundene Ausgabe 2026, aus den Texten 2025 gemacht: Schuljahr
    2026/27 mit denselben Zahlen, die Reihe 0504 um ein Jahr verlängert. Nur
    dafür gebaut, die Überlappungsprobe zu prüfen — die Zahlen sind künstlich."""
    aus = []
    for name, tabs in _ausgabe(jahr=2026, schuljahr_neu="2026/2027", ersetzen=aenderung):
        if name.startswith("0504-0505"):
            text = _text("0504-0505").replace("2025/2026", "2026/2027")
            zeilen = text.splitlines()
            i = next(k for k, z in enumerate(zeilen) if z.strip().startswith("2025/26"))
            zeilen.insert(i + 1, zeilen[i].replace("2025/26", "2026/27"))
            text = "\n".join(zeilen) + "\n"
            if reihe_2024:
                text = _ersetze(text, "6.054", reihe_2024)
            tabs = ss.lies_blatt(text)
        aus.append((name, tabs))
    return aus


def test_zwei_ausgaben_ergeben_eine_reihe_je_schule():
    b = ss.zusammenlegen(_ausgabe() + _zweite_ausgabe())
    assert not b.gerissen and not b.nicht_pruefbar
    assert ("gs-nadorst", 2025) in b.schulen and ("gs-nadorst", 2026) in b.schulen
    assert len(b.schulen) == 114
    # Die Reihe der Grundschulen reicht jetzt bis 2026 — und bestätigt 2016–2025.
    assert ("primary", 2026) in b.formen and ("primary", 2016) in b.formen


def test_ueberlappung_gleiche_zahlen_bestaetigen_sich():
    # Dieselbe Ausgabe zweimal (z. B. Archiv und Live): gleiche Zahlen.
    doppelt = _ausgabe() + [(n.replace("2025", "2025b"), t) for n, t in _ausgabe()]
    b = ss.zusammenlegen(doppelt)
    assert not b.gerissen and len(b.schulen) == 57
    assert len(b.schulen[("gs-nadorst", 2025)]["bestaetigt_durch"]) == 2


def test_ueberlappung_abweichung_wird_nicht_gespeichert_und_gemeldet():
    # Zwei Ausgaben nennen für 2025/26 verschiedene Zahlen für dieselbe Schule.
    # Die Summenzeilen ziehen mit — so besteht die zweite Fassung ihre eigene
    # Probe, und die Überlappungsprobe ist die einzige, die noch reißen kann.
    zweite = _ausgabe(ersetzen={"0507-1-0508": [
        ("Oberschule Eversten 477", "Oberschule Eversten 478"), ("1.918", "1.919")]})
    zweite = [(n.replace("2025", "2025b"), t) for n, t in zweite]
    b = ss.zusammenlegen(_ausgabe() + zweite)
    assert ("obs-eversten", 2025) not in b.schulen
    assert any("Überlappung gerissen" in g and "obs-eversten" in g for g in b.gerissen)
    # Die anderen Schulen sind davon nicht betroffen.
    assert ("gs-nadorst", 2025) in b.schulen and ("obs-osternburg", 2025) in b.schulen
    # Und die Schulform kann nicht mehr gegen die Übersicht geprüft werden.
    assert ("lower_secondary", 2025) not in b.formen
    assert any("Oberschulen" in z for z in b.nicht_pruefbar)


def test_reihe_0504_ueberlappt_zwischen_ausgaben():
    # Die Ausgabe 2026 nennt für 2024/25 eine andere Zahl als die Ausgabe 2025.
    b = ss.zusammenlegen(_ausgabe() + _zweite_ausgabe(reihe_2024="6.055"))
    assert ("primary", 2024) not in b.formen
    assert any("Überlappung gerissen" in g and "2024" in g for g in b.gerissen)
    assert ("primary", 2023) in b.formen and ("primary", 2026) in b.formen


# --- Standorte -------------------------------------------------------------

def _standorte() -> list[dict]:
    return json.loads((FIX / "standorte.json").read_text())["features"]


def test_alle_standorte_sind_zugeordnet():
    zeilen, offen = ss.ordne_standorte(_standorte())
    assert offen == []
    assert len(zeilen) == 62
    mit_standort = {z["slug"] for z in zeilen}
    # Jede Schule der Liste hat einen Standort — bis auf die Förderklassen
    # Sprache, die keine Schule sind.
    assert {s.slug for s in ss.SCHULEN} - mit_standort == {"foe-sprache-buergeresch"}
    nadorst = next(z for z in zeilen if z["slug"] == "gs-nadorst")
    assert nadorst["address"] == "Eßkamp 6-8, 26127 Oldenburg"
    assert 53.1 < nadorst["lat"] < 53.3 and 8.1 < nadorst["lon"] < 8.3
    # Schulen an zwei Orten behalten beide.
    assert len([z for z in zeilen if z["slug"] == "bbs-3"]) == 2


def test_standort_ohne_zuordnung_wird_nicht_uebernommen():
    f = _standorte() + [{"attributes": {"Name": "GS Neubauviertel", "Strasse": "X",
                                        "Hausnummer": "1", "Plz": 26121, "Ort": "Oldenburg"},
                         "geometry": {"x": 8.2, "y": 53.1}}]
    zeilen, offen = ss.ordne_standorte(f)
    assert offen == ["GS Neubauviertel"]
    assert len(zeilen) == 62


def test_standort_ohne_koordinate_wird_nicht_uebernommen():
    f = _standorte()
    f[0] = {**f[0], "geometry": {}}
    zeilen, offen = ss.ordne_standorte(f)
    assert len(zeilen) == 61 and len(offen) == 1


def test_keine_kontaktdaten_in_den_standorten():
    zeilen, _ = ss.ordne_standorte(_standorte())
    for z in zeilen:
        assert set(z) == {"slug", "site", "address", "lon", "lat", "info_url"}


def test_register_ist_in_sich_stimmig():
    assert len({s.slug for s in ss.SCHULEN}) == len(ss.SCHULEN)
    for s in ss.SCHULEN:
        assert s.form in ss.FORMEN and s.schluessel and s.namen, s.slug
    # Jeder Standortname gehört genau einer Schule.
    namen = [n for s in ss.SCHULEN for n in s.standorte]
    assert len(namen) == len(set(namen))


# --- Ingest, Ende zu Ende -----------------------------------------------------

def _skript():
    spec = importlib.util.spec_from_file_location(
        "ingest_schulstatistik", WURZEL / "scripts" / "ingest_schulstatistik.py")
    mod = importlib.util.module_from_spec(spec)
    sys.modules["ingest_schulstatistik"] = mod
    spec.loader.exec_module(mod)
    return mod


def _lauf(tmp_path, monkeypatch, *argv, texte=None):
    mod = _skript()
    texte = texte if texte is not None else [
        (f"{b}-2025-az.pdf", _text(b), None) for b in BLAETTER]
    monkeypatch.setattr(mod, "sammle", lambda args, sagen: texte)
    monkeypatch.setattr(sys, "argv", ["ingest", "--db", str(tmp_path / "c.sqlite"),
                                      "--standorte-datei", str(FIX / "standorte.json"), *argv])
    return mod.main()


def test_ingest_speichert_alles_mit_herkunft(tmp_path, monkeypatch, capsys):
    assert _lauf(tmp_path, monkeypatch) == 0
    store = CouncilStore(tmp_path / "c.sqlite")
    try:
        n = lambda t: store._conn.execute(f"SELECT COUNT(*) FROM {t}").fetchone()[0]  # noqa: E731
        assert n("council_school_stats") == 57
        assert n("council_school_ganztag") == 17
        assert n("council_school_forms") == 15
        assert n("council_school_locations") == 62
        assert not {t: c for t, c in store.herkunft_luecken().items()
                    if t.startswith("council_school_")}
        b = store._beleg(store._conn.execute(
            "SELECT herkunft_id FROM council_school_stats WHERE slug='gs-nadorst'").fetchone()[0])
        assert "Tabelle 0503" in b["label"] and "0503-2025-az.pdf" in b["label"]
        prov = store._conn.execute(
            "SELECT probe, probe_result, url FROM council_provenance "
            "WHERE label LIKE '%Tabelle 0503 %'").fetchone()
        assert "school_total_row" in prov["probe"]
        assert "28 Schulen = Summenzeile (6059" in prov["probe_result"]
        assert prov["url"].endswith("/Statistik/0503-2025-az.pdf")
        # Die Herkunft der Standorte nennt die Lizenz im Beleg.
        osm = store._conn.execute(
            "SELECT citation FROM council_provenance WHERE kind='opendata'").fetchone()
        assert "Namensnennung" in osm[0]
    finally:
        store.close()


def test_ingest_ist_idempotent(tmp_path, monkeypatch):
    assert _lauf(tmp_path, monkeypatch) == 0
    assert _lauf(tmp_path, monkeypatch) == 0
    store = CouncilStore(tmp_path / "c.sqlite")
    try:
        assert store._conn.execute("SELECT COUNT(*) FROM council_school_stats").fetchone()[0] == 57
        # Eine Herkunft je (Tabelle, Ausgabe) plus die der Standorte — nicht
        # je Lauf eine neue.
        assert store._conn.execute(
            "SELECT COUNT(*) FROM council_provenance").fetchone()[0] == 11
    finally:
        store.close()


def test_ingest_riss_speichert_den_rest_und_meldet_per_exit_code(tmp_path, monkeypatch, capsys):
    texte = [(f"{b}-2025-az.pdf",
              _text(b).replace("1.080", "1.081") if b == "0507-1-0508" else _text(b), None)
             for b in BLAETTER]
    assert _lauf(tmp_path, monkeypatch, texte=texte) == 2
    err = capsys.readouterr().err
    assert "GERISSEN" in err and "Tabelle 0508" in err
    store = CouncilStore(tmp_path / "c.sqlite")
    try:
        slugs = {r[0] for r in store._conn.execute("SELECT slug FROM council_school_stats")}
        assert "gym-herbart" not in slugs      # die gerissene Tabelle fehlt …
        assert "gs-nadorst" in slugs           # … die übrigen sind drin
        # Die Schulform Gymnasien ist ohne ihre Einzeltabelle nicht prüfbar.
        assert store._conn.execute(
            "SELECT COUNT(*) FROM council_school_forms WHERE form='academic'"
        ).fetchone()[0] == 0
    finally:
        store.close()


def test_ingest_trockenlauf_speichert_nichts(tmp_path, monkeypatch):
    assert _lauf(tmp_path, monkeypatch, "--trockenlauf") == 0
    assert not (tmp_path / "c.sqlite").exists()


def test_ingest_ohne_blaetter_bricht_ab(tmp_path, monkeypatch):
    assert _lauf(tmp_path, monkeypatch, texte=[]) == 1


def test_bestandsschutz_ersetzt_nichts_durch_viel_weniger(tmp_path, monkeypatch):
    assert _lauf(tmp_path, monkeypatch) == 0
    nur = [(f"{b}-2025-az.pdf", _text(b), None) for b in ["0503"]]
    assert _lauf(tmp_path, monkeypatch, texte=nur) == 1
    store = CouncilStore(tmp_path / "c.sqlite")
    try:
        assert store._conn.execute("SELECT COUNT(*) FROM council_school_stats").fetchone()[0] == 57
    finally:
        store.close()


def test_herkunft_ohne_probe_laesst_sich_nicht_bauen():
    mod = _skript()
    with pytest.raises(ValueError):
        mod.herkunft_der_tabelle("0503-2025-az.pdf", None, "0503", 2025, [], [])
    herk = mod.herkunft_der_tabelle("0503-2025-az.pdf", None, "0503", 2025,
                                    ["school_total_row"], ["x"])
    assert isinstance(herk, h.Herkunft)
