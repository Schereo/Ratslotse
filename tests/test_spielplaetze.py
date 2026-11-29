"""Spielplatz-Bewertungen der Stadt (Anhang 14.1 der Spielleitplanung 2026).

Die Datei ``council/spielplaetze.json`` ist eingecheckt; hier wird gehalten, dass sie die vier Proben
besteht (ohne PDF, ohne Netz), dass der Leser die Sonderfälle der Tabelle so liest, wie sie dastehen
(Zeilen im Wortlaut des Textauszugs), und dass KI-Frage, Lotti und MCP daraus belegt antworten.
"""
from __future__ import annotations

import copy
import json
from collections import Counter

from council import lotti_werkzeuge as lw
from council import mcp_tools, plan_state, spielplaetze
from scripts import spielplaetze as erzeuger


def _row(line: str, page: int = 3) -> dict:
    code, ub, rest = erzeuger.ROW.match(line).groups()
    row = erzeuger.parse_row(code, int(ub), rest)
    assert isinstance(row, dict), row
    return row


def by_code(code: str) -> dict:
    return next(r for r in spielplaetze.data()["playgrounds"] if r["code"] == code)


# ── der Leser, an echten Zeilen ─────────────────────────────────────────────

def test_ein_spielplatz_im_wortlaut():
    r = _row("A01 15 Margaretenstraße 5.545 2 9 2 15 3 3 0 10 Quartiersspielplatz")
    assert (r["name"], r["subdistrict"], r["area_m2"], r["devices"], r["experiences"]) == ("Margaretenstraße", 15, 5545, 9, 15)
    assert (r["area_points"], r["device_points"], r["experience_points"], r["age_points"], r["inclusion_points"]) == (2, 2, 3, 3, 0)
    assert r["score"] == 10 and r["school_score"] is None and r["type"] == "Quartiersspielplatz"
    assert erzeuger.probe_row(r) == []


def test_ein_schulhof_hat_zwei_punktzahlen():
    """„8 6“: links die Summe der Kriterien (Spalte „Punktzahl Schulen“), rechts der Wert für den Typ."""
    r = _row("A02 16 GS Wallschule 2.500 1 14 3 15 3 1 0 8 6 Nachbarschaftsspielplatz")
    assert r["school_score"] == 8 and r["score"] == 6 and r["name"] == "GS Wallschule"
    assert erzeuger.probe_row(r) == []
    # Zwölf Punkte als Schulhof ergeben zehn und damit einen Quartiers-, keinen Stadtviertelspielplatz.
    zwoelf = _row("A12 42 GS Drielake 7.600 3 15 4 14 3 1 1 12 10 Quartiersspielplatz")
    assert (zwoelf["school_score"], zwoelf["score"], zwoelf["type"]) == (12, 10, "Quartiersspielplatz")
    assert erzeuger.probe_row(zwoelf) == []


def test_unbewertete_typen_tragen_nur_was_in_der_zeile_steht():
    spielpunkt = _row("A04 11 Waffenplatz Spielpunkt")
    assert spielpunkt["scored"] is False and spielpunkt["area_m2"] is None and spielpunkt["score"] is None
    fitness = _row("A13 44 Drielaker See 3.300 Outdoorfitness")
    assert fitness["area_m2"] == 3300 and fitness["area_points"] is None
    ball = _row("B08 34 Donarstraße 2.345 1 Ballspielfläche")
    assert (ball["area_m2"], ball["area_points"], ball["type"]) == (2345, 1, "Ballspielfläche")


def test_verrutschte_spalten_einzelne_null_ist_kriterium_groesse():
    """Eine einzelne 0 steht im Layout der Seite unter „Kriterien Größe“ — der Trimmpfad hat keine Fläche."""
    trimm = _row("D13 67 Trimmpfad Gr. Bürgerbusch 0 Outdoorfitness")
    assert trimm["area_m2"] is None and trimm["area_points"] == 0 and trimm["name"] == "Trimmpfad Gr. Bürgerbusch"
    assert _row("F04 92 Outdoorfitness Utkiek 210 0 Outdoorfitness")["area_m2"] == 210
    assert _row("E32 55 Outdoorfitness TuS Eversten Outdoorfitness")["area_m2"] is None


def test_ein_nullwert_und_ein_name_mit_komma():
    r = _row("C16 72 Maria-von-Jever-Straße 10.120 4 0 0 2 1 1 0 6 Nachbarschaftsspielplatz")
    assert r["devices"] == 0 and r["device_points"] == 0 and r["score"] == 6
    d17 = _row("D17 63 Schinkelstraße, Alexanderhaus  4.630 2 10 3 17 3 4 0 12 Stadtviertelspielplatz")
    assert d17["name"] == "Schinkelstraße, Alexanderhaus" and d17["area_m2"] == 4630


def test_unlesbare_zeilen_werden_abgewiesen_nicht_geraten():
    assert isinstance(erzeuger.parse_row("A99", 11, "Irgendwo 1.000 2 3 Quartiersspielplatz"), str)
    assert isinstance(erzeuger.parse_row("A99", 11, "Irgendwo 5 Spielpunkt"), str)
    assert isinstance(erzeuger.parse_row("A99", 11, "Irgendwo 1.000 2 3"), str)


def test_die_proben_schlagen_an():
    r = _row("A01 15 Margaretenstraße 5.545 2 9 2 15 3 3 0 10 Quartiersspielplatz")
    assert any("Summe" in p for p in erzeuger.probe_row({**r, "score": 11, "type": "Quartiersspielplatz"}))
    assert any("ergibt" in p for p in erzeuger.probe_row({**r, "type": "Stadtteilspielplatz"}))
    assert any("Größe" in p for p in erzeuger.probe_row({**r, "area_m2": 12_000}))
    assert any("0,8" in p for p in erzeuger.probe_row({**r, "school_score": 10, "score": 10}))
    # Die Grenzen: 500 m² zählen schon als eins, 15 Geräte als vier.
    assert (erzeuger.points_for_area(499), erzeuger.points_for_area(500)) == (0, 1)
    assert (erzeuger.points_for_devices(14), erzeuger.points_for_devices(15)) == (3, 4)
    assert [erzeuger.type_for_score(n) for n in (8, 9, 11, 12, 14, 15, 18)] == [
        "Nachbarschaftsspielplatz", "Quartiersspielplatz", "Quartiersspielplatz", "Stadtviertelspielplatz",
        "Stadtviertelspielplatz", "Stadtteilspielplatz", "Stadtteilspielplatz"]


def test_die_gegenprobe_gegen_die_flaechenanalyse():
    ref = {16: {"letter": "A", "count": 1, "area_m2": 2500}}
    rows = [_row("A02 16 GS Wallschule 2.500 1 14 3 15 3 1 0 8 6 Nachbarschaftsspielplatz")]
    assert erzeuger.probe_subdistricts(rows, ref, {16}) == []
    rows[0]["area_m2"] = 2501
    assert "Unterbezirk 16" in erzeuger.probe_subdistricts(rows, ref, {16})[0]
    assert "gibt es nicht" in erzeuger.probe_subdistricts(rows, {}, set())[0]


# ── die eingecheckte Datei ──────────────────────────────────────────────────

def test_die_datei_besteht_die_proben():
    data = spielplaetze.data()
    assert erzeuger.check(data) == [], "python scripts/spielplaetze.py --pruefen"
    assert data["rejected"] == []


def test_zahlen_der_tabelle():
    """166 Zeilen; 145 davon zählt die Flächenanalyse (Anhang 14.4): 559.105 m² in 55 Unterbezirken."""
    rows = spielplaetze.data()["playgrounds"]
    assert len(rows) == 166
    assert Counter(r["type"] for r in rows) == {
        "Nachbarschaftsspielplatz": 92, "Quartiersspielplatz": 37, "Stadtteilspielplatz": 6,
        "Stadtviertelspielplatz": 5, "Outdoorfitness": 16, "Ballspielfläche": 5, "Spielpunkt": 5}
    gezaehlt = [r for r in rows if r["type"] not in ("Spielpunkt", "Outdoorfitness")]
    assert len(gezaehlt) == 145 and sum(r["area_m2"] for r in gezaehlt) == 559_105
    assert sum(1 for r in rows if r["school_score"] is not None) == 44
    assert max(r["score"] for r in rows if r["scored"]) == 17


def test_stichproben_gegen_die_quelle():
    kamp = by_code("A16")
    assert (kamp["name"], kamp["area_m2"], kamp["score"], kamp["inclusion_points"], kamp["type"]) == (
        "Kampstraße", 12510, 17, 1, "Stadtteilspielplatz")
    # Dieselbe Zeile zitiert die Vorlage 26/0255 selbst (Abschnitt „Zahlen“ ihres Dossiers).
    marg = by_code("A01")
    assert (marg["area_m2"], marg["type"]) == (5545, "Quartiersspielplatz")
    assert by_code("F38")["name"] == "Stadtteilspielpatz Krusenbusch"  # Schreibweise der Quelle


def test_die_quelle_heisst_entwurf():
    data = spielplaetze.data()
    assert data["document"]["label"].startswith("Entwurf") and data["document"]["document_id"] == 306889
    assert data["document"]["template"] == "26/0255" and data["document"]["decision_id"] == 20962
    assert data["rules_document"]["document_id"] == 306888


def test_unterbezirke_tragen_gemessene_anteile():
    sub = spielplaetze.data()["subdistricts"]
    # 55 Unterbezirke hat die Stadt; in 49 davon steht mindestens eine Zeile der Tabelle.
    assert len(sub) == 49 and sub["93"]["places"]["kreyenbrueck"] >= 0.95
    # Die Planung nennt keine Ortsnamen: ein Unterbezirk, der auf zwei Orte fällt, trägt beide Anteile.
    assert set(sub["92"]["places"]) == {"osternburg", "kreyenbrueck"}


def test_der_plan_listen_mechanismus_bleibt_unberuehrt():
    """Die Plan-Seite zeigt jede Datei in ``plan_lists/`` als Tabelle — die Spielplätze stehen bewusst daneben."""
    assert plan_state.list_keys() == ["laermaktionsplan", "waermeplan"]


# ── Abfrage ─────────────────────────────────────────────────────────────────

def test_name_ort_typ_inklusion():
    assert [e["code"] for e in spielplaetze.search(name="Wie groß ist der Spielplatz Kampstraße?")["matches"]] == ["A16"]
    res = spielplaetze.search(place="Kreyenbrück", min_inclusion=1)
    codes = [e["code"] for e in res["matches"]]
    assert {"F06", "F15", "F16"} <= set(codes) and all(by_code(c)["inclusion_points"] >= 1 for c in codes)
    assert all(e["place_share"] >= spielplaetze.SHARE_MIN for e in res["matches"])
    stadtteil = spielplaetze.search(type="Stadtteilspielplatz")
    assert stadtteil["total"] == 6
    assert spielplaetze.search(place="Atlantis")["matches"] == []
    # Ohne Angabe nur die Zählung — 166 Zeilen gehören in keinen Kontext.
    assert spielplaetze.search()["matches"] == [] and sum(spielplaetze.search()["counts"].values()) == 166


def test_ein_ortsname_im_platznamen_ist_kein_treffer_auf_den_namen():
    """„IGS Kreyenbrück“ heißt nach dem Ort; wer nach Kreyenbrück fragt, fragt nicht nach diesem Platz."""
    assert spielplaetze.find_by_name("Welcher Spielplatz in Kreyenbrück hat Inklusionspunkte?") == []
    assert [e["code"] for e in spielplaetze.find_by_name("der Schulhof der Wallschule")] == ["A02"]


def test_der_baustein_der_ki_frage():
    block = spielplaetze.prompt_block("Wie groß ist der Spielplatz Kampstraße?", "Größe Spielplatz Kampstraße")
    assert "12.510 m²" in block and "Punktzahl 17 von 18" in block
    assert "Entwurf" in block and "306889" in block and "Keine Rangliste" in block
    assert block.count("\n- ") == 1  # eine Zeile, nicht die ganze Tabelle

    ort = spielplaetze.prompt_block("Welcher Spielplatz in Kreyenbrück hat Inklusionspunkte?")
    assert "Unterbezirk" in ort and "F06" in ort and "kein Wort der Stadt" in ort
    assert "A16" not in ort

    zaehlung = spielplaetze.prompt_block("Wie viele Spielplätze gibt es in Oldenburg?")
    assert "166 Zeilen" in zaehlung and "\n- " not in zaehlung

    assert spielplaetze.prompt_block("Wie hoch ist die Grundsteuer?") == ""
    assert spielplaetze.prompt_block("Was kostet der Bolzplatz am Hafen?") != ""


def test_die_punktzahl_steht_ohne_urteil_im_baustein():
    block = spielplaetze.prompt_block("Spielplatz Kampstraße")
    for wort in ("beste", "schlechteste", "Ampel", "Note"):
        assert wort not in block.replace("Keine Rangliste daraus bilden", "")


def test_schulhof_zeile_nennt_beide_punktzahlen():
    zeile = spielplaetze.line(spielplaetze.entry(by_code("A02")))
    assert "Punktzahl Schulen 8" in zeile and "Punktzahl gesamt 6" in zeile


# ── Lotti und MCP ───────────────────────────────────────────────────────────

def test_lotti_schlaegt_spielplaetze_nach():
    assert "spielplaetze" in {s["function"]["name"] for s in lw.schemas(frozenset())}
    e = lw.ausfuehren(None, "spielplaetze", json.dumps({"name": "Kampstraße"}), permissions=frozenset(), bekannt="")
    assert "12.510 m²" in e.text and e.belege[0]["url"].endswith("id=306889&type=do")


def test_mcp_werkzeug_liefert_json_mit_beleg():
    assert "playgrounds" in {t.name for t in mcp_tools.erlaubt(set())}
    antwort = json.loads(mcp_tools.ausfuehren(None, "playgrounds",
                                              {"place": "Kreyenbrück", "min_inclusion_points": 1}, "https://x.example"))
    assert antwort["total"] >= 3 and antwort["source"]["label"].startswith("Entwurf")
    ersten = antwort["playgrounds"][0]
    assert ersten["place_share"] >= 0.3 and ersten["source_url"].startswith("https://ratsinfo.oldenburg.de/")
    assert "note" in antwort and "Schulhöfen" in antwort["note"]
    leer = json.loads(mcp_tools.ausfuehren(None, "playgrounds", {"place": "Atlantis"}, "https://x.example"))
    assert leer["playgrounds"] == [] and "hint" in leer


def test_ein_kaputtes_json_faellt_der_pruefung_auf():
    kaputt = copy.deepcopy(spielplaetze.data())
    kaputt["playgrounds"][0]["score"] += 1
    kaputt["playgrounds"][3]["subdistrict"] = 99
    kaputt["playgrounds"].append(dict(kaputt["playgrounds"][5]))
    probleme = erzeuger.check(kaputt)
    assert any("A01" in p for p in probleme) and any("doppelte" in p for p in probleme)
    assert any("Unterbezirk 99" in p for p in probleme)
    kaputt["rejected"] = [{"code": "X01"}]
    assert any("abgewiesene" in p for p in erzeuger.check(kaputt))


def test_ein_schulhof_folgt_der_zweiten_punktzahl_nicht_der_ersten():
    """Mit der ersten Zahl (12) wäre die Grundschule Drielake ein Stadtviertelspielplatz; die Tabelle nennt ihn Quartiersspielplatz."""
    r = by_code("A12")
    assert erzeuger.type_for_score(r["school_score"]) == "Stadtviertelspielplatz"
    assert erzeuger.type_for_score(r["score"]) == r["type"] == "Quartiersspielplatz"
    schulhoefe = [r for r in spielplaetze.data()["playgrounds"] if r["school_score"] is not None]
    assert all(erzeuger.type_for_score(r["score"]) == r["type"] for r in schulhoefe)


def test_der_baustein_erreicht_den_prompt_auch_ohne_beschluss():
    """Beschlüsse kennen weder Größe noch Punkte: Ohne Kandidaten trägt der Baustein die Antwort."""
    from council import qa
    frage = "Wie groß ist der Spielplatz Kampstraße?"
    block = spielplaetze.prompt_block(frage)
    messages, _ = qa._answer_messages(frage, [], typ="topic", extra_block=block)
    assert "12.510 m²" in messages[0]["content"] and "SPIELPLATZ-BEWERTUNGEN" in messages[0]["content"]


def test_die_route_ruft_den_baustein():
    """Die KI-Frage baut ihn am Wortlaut und zählt ihn als Beleg (kein „nichts gefunden“)."""
    from pathlib import Path
    quelle = (Path(__file__).resolve().parents[1] / "web/backend/app/routers/council.py").read_text()
    assert "spielplaetze.prompt_block(q, q_suche)" in quelle
    assert "and not election_block and not spiel_block" in quelle and "extra_block += spiel_block" in quelle


# ── Plan-Seite ──────────────────────────────────────────────────────────────

def test_die_plan_seite_traegt_den_block(tmp_path):
    from council import plan_pages
    from council.store import CouncilStore
    store = CouncilStore(tmp_path / "council.sqlite")
    try:
        page = plan_pages.detail(store, "spielleitplanung")
        other = plan_pages.detail(store, "waermeplan")
    finally:
        store.close()
    block = page["playgrounds"]
    assert len(block["items"]) == 166 and block["max_score"] == 18
    assert [a["area"] for a in block["areas"]] == list("ABCDEF") and sum(a["count"] for a in block["areas"]) == 166
    assert sum(t["count"] for t in block["types"]) == 166
    assert ("playgrounds", "Spielplätze", 166) in [(s["key"], s["label"], s["count"]) for s in page["sections"]]
    kamp = next(i for i in block["items"] if i["code"] == "A16")
    assert kamp["score"] == 17 and kamp["source_url"].endswith("id=306889&type=do#page=3")
    assert other["playgrounds"] is None and all(s["key"] != "playgrounds" for s in other["sections"])
    # Keine Rangfolge: in der Reihenfolge der Stadt, nicht nach Punkten.
    assert [i["code"] for i in block["items"]] == sorted(i["code"] for i in block["items"])
