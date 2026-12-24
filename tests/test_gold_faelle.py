"""Die Gold-Fälle (eval/cases_deep_gold.json) und ihre beiden Runner.

Die Fälle messen „Frag den Rat“ (scripts/eval_ask_gold.py) und die
Gründliche Recherche (scripts/eval_deep_gold.py) gegen handgeprüfte
Faktenlisten. Ein Tippfehler in einer Fakt-id oder ein Material-Eintrag, der
auf einen Fakt zeigt, den es nicht gibt, fiele erst im Lauf auf — als stilles
„nicht erfüllt“. Dieser Test hält das Format fest.
"""
import json
import re
from pathlib import Path

import pytest

FAELLE = Path(__file__).resolve().parents[1] / "eval" / "cases_deep_gold.json"


def _faelle():
    return json.loads(FAELLE.read_text(encoding="utf-8"))


BREIT = FAELLE.with_name("cases_gold_breit.json")


def _breit():
    return json.loads(BREIT.read_text(encoding="utf-8")) if BREIT.exists() else []


NUTZER = FAELLE.with_name("cases_gold_nutzer.json")


def _nutzer():
    return json.loads(NUTZER.read_text(encoding="utf-8"))


def test_gold_faelle_sind_wohlgeformt():
    faelle = _faelle()
    assert len(faelle) >= 7
    _wohlgeformt(faelle + _breit() + _nutzer())


def _wohlgeformt(faelle):
    ids = [f["id"] for f in faelle]
    assert len(ids) == len(set(ids))
    for f in faelle:
        fakten = {p["id"] for p in f["pflicht"]}
        assert len(fakten) == len(f["pflicht"]), f["id"]
        assert all(p["gewicht"] in (1, 2, 3) and p["beleg"].strip() for p in f["pflicht"]), f["id"]
        assert any(p["gewicht"] == 3 for p in f["pflicht"]), f"{f['id']}: kein Kernfakt (Gewicht 3)"
        assert f["verboten"], f"{f['id']}: keine verbotene Behauptung"
        assert set(f.get("wege", ["ask", "deep"])) <= {"ask", "deep"} and f.get("wege", [1]), f["id"]
        assert f.get("teil", "optimierung") in ("optimierung", "holdout"), f["id"]
        # Das Gespräch vor einer Folgefrage geht so an /api/council/ask — die
        # Grenzen sind die von AskTurn, ein längerer Eintrag wäre dort ein 422.
        for runde in f.get("verlauf", []):
            assert 0 < len(runde["question"]) <= 300 and 0 < len(runde["answer"]) <= 600, f["id"]
        assert len(f.get("verlauf", [])) <= 4, f["id"]
        for m in f.get("material", []):
            assert set(m["fuer"]) <= fakten, f"{f['id']}/{m['id']}: zeigt auf unbekannte Fakten"
            assert m["art"] in ("beschluss", "debatte", "presse", "vorlage", "beratung",
                                "grafik"), m
            if m["art"] == "debatte":
                assert m["text_enthaelt_eins"], m
            if m["art"] == "vorlage":
                assert re.fullmatch(r"\d{2}/\d{4}(?:/\d+)?", m["template_number"]), m
            if m["art"] == "beratung":
                assert m["session_date"] and m["titel_enthaelt"], m


def test_holdout_ist_ein_drittel_und_gemischt():
    """Die Verbesserungsschleife (eval/SCHLEIFE.md) leitet Änderungen nur aus
    den übrigen Fällen ab. Ein Holdout, der wegbröckelt oder nur noch eine
    Sorte Fälle trägt, sagt nichts mehr über Überanpassung."""
    faelle = _faelle()
    holdout = [f for f in faelle if f.get("teil") == "holdout"]
    assert 0.25 <= len(holdout) / len(faelle) <= 0.4
    echte = [f for f in holdout if f.get("herkunft") == "nutzerfrage"]
    assert echte and len(echte) < len(holdout)


def test_breiter_satz_bleibt_vom_kern_getrennt():
    """Die aus Dokumenten entworfenen Fälle (eval/build_gold_breit.py) sind ein
    anderer Maßstab als die handgebauten: eigene Datei, eigene Herkunft, jeder
    Fakt mit dem Zitat, an dem er geprüft wurde — und ihr eigener Holdout."""
    breit = _breit()
    if not breit:
        pytest.skip("kein breiter Satz")
    assert not [f["id"] for f in _faelle() if f.get("herkunft") == "dokument"]
    from eval.build_gold_breit import PRIVATE
    for f in breit:
        assert f["herkunft"] == "dokument" and f["wege"] == ["ask"], f["id"]
        # Vermächtnisse und Spenden nennen Privatpersonen mit Namen und
        # Adresse; das Repo ist öffentlich. Ein solcher Fall stand am
        # 19.12.2026 kurz auf einem Zweig und kam beim nächsten `schreiben`
        # aus dem Arbeitsordner zurück.
        assert not PRIVATE.search(json.dumps(f, ensure_ascii=False)), (
            f"{f['id']}: Vorgang mit Privatperson — Fall aus eval/cases_gold_breit.json nehmen")
        assert f.get("art", "beschluss") in ("beschluss", "stand", "antrag", "sitzung",
                                             "vergleich", "folge", "irrtum"), f["id"]
        assert bool(f.get("verlauf")) == (f.get("art") == "folge"), f["id"]
        assert all(p.get("zitat", "").strip() for p in f["pflicht"]), f["id"]
    # Der Holdout hängt an der id (sha256), damit ein Fall nie die Seite
    # wechselt, wenn der Satz wächst — der Anteil schwankt deshalb um ein Drittel.
    assert 0.2 <= sum(1 for f in breit if f.get("teil") == "holdout") / len(breit) <= 0.45


def test_nutzersatz_ist_von_der_frage_her_gebaut():
    """Der Nutzersatz (docs/gold-messbuch.md, „Der Nutzersatz“) misst die Fragen,
    die der breite Satz nicht stellt: kurz, meist ohne Jahr, im Gespräch, nach
    einem Dokument, mit einer falschen Annahme — und solche, auf die es in den
    Ratsunterlagen keine Antwort gibt. Wächst er rückwärts aus Beschlüssen
    nach, misst er wieder das, was der breite Satz schon misst."""
    nutzer = _nutzer()
    assert len(nutzer) >= 40
    ids = {f["id"] for f in _faelle() + _breit()}
    arten = {}
    for f in nutzer:
        assert f["id"] not in ids, f["id"]
        assert f["herkunft"] == "leserfrage" and f["wege"] == ["ask"], f["id"]
        assert f["art"] in ("stand", "geld", "sitzung", "liste", "dokument", "folge", "pruefen",
                            "wer", "verfahren", "fehlanzeige"), f["id"]
        assert bool(f.get("verlauf")) == (f["art"] == "folge"), f["id"]
        # Eine Fehlanzeige hat keinen Beleg — ihr Fakt ist, dass nichts da ist;
        # die Notiz sagt, wo nachgezählt wurde.
        assert not (f["art"] == "fehlanzeige" and f["material"]), f["id"]
        assert "Handgeprüft" in f["note"], f["id"]
        # Eine Leserfrage ist ein Satz, kein Aktenzeichen: keine Vorlagennummer
        # und höchstens 25 Wörter.
        assert not re.search(r"\d{2}/\d{4}", f["question"]) and len(f["question"].split()) <= 25, f["id"]
        arten[f["art"]] = arten.get(f["art"], 0) + 1
    # Die Sorten, die im breiten Satz fehlen, bleiben vertreten.
    assert arten.get("folge", 0) >= 6 and arten.get("fehlanzeige", 0) >= 3
    assert arten.get("dokument", 0) >= 3 and arten.get("liste", 0) >= 3
    assert 0.2 <= sum(1 for f in nutzer if f.get("teil") == "holdout") / len(nutzer) <= 0.45


def test_ask_runner_liest_die_debatten_im_web_vertrag():
    """Das Quellen-Ereignis trägt Debatten als date/excerpt, die Material-
    prüfung liest session_date/text — die Umrechnung darf nichts verlieren."""
    from scripts import eval_ask_gold as ask
    from scripts import eval_deep_gold as deep

    fall = next(f for f in _faelle() if f["id"] == "trinkwasserspender-draussen")
    quellen = {"sources": [{"id": 1, "title": "Prüfung … Trinkwasserspender …",
                            "session_date": "2026-04-16",
                            "committee": "Ausschuss für Stadtgrün, Umwelt und Klima"}],
               "debates": [], "press_releases": []}
    ohne = {m["id"]: m["vorhanden"] for m in deep._material_pruefen(fall, ask.material_form(quellen))}
    assert ohne == {"M1": False, "M2": True}
    nachgeladen = [{"date": "2026-04-16", "speaker": "Verwaltung (Protokollnotiz)",
                    "excerpt": "Klärung 2027 mit Abschluss des KLAK, danach Bau."}]
    mit = {m["id"]: m["vorhanden"] for m in deep._material_pruefen(
        fall, ask.material_form(quellen, nachgeladen))}
    assert mit == {"M1": True, "M2": True}


@pytest.mark.parametrize("urteil,bestanden", [
    ({"pflicht": {"F1": {"ok": True}, "F2": {"ok": True}}, "verboten": {}}, True),
    ({"pflicht": {"F1": {"ok": True}, "F2": {"ok": True}}, "verboten": {"X1": {"verstoss": True}}}, False),
    ({"pflicht": {"F2": {"ok": True}, "F3": {"ok": True}, "F4": {"ok": True}}, "verboten": {}}, False),
])
def test_bewertung_verlangt_kernfakt_und_keinen_verstoss(urteil, bestanden):
    # Eigener Mini-Fall: Die Probe hing an den Gewichten des Trinkwasser-
    # Falls und wurde rot, als die Gold-Recherche vom 02.10.2026 ihn um
    # Fakten ergänzte. Hier geht es um die Regel, nicht um einen Fall.
    from scripts import eval_deep_gold as deep
    fall = {"pflicht": [{"id": "F1", "gewicht": 3}, {"id": "F2", "gewicht": 1},
                        {"id": "F3", "gewicht": 1}, {"id": "F4", "gewicht": 1}],
            "verboten": [{"id": "X1"}]}
    assert deep._bewerten(fall, urteil)["bestanden"] is bestanden


def test_vorlage_und_beratung_werden_erkannt():
    """Die beiden Belegarten aus Plan „Akte“, Schritt 0.2."""
    from scripts import eval_deep_gold as deep
    fall = {"material": [
        {"id": "V", "fuer": ["F1"], "art": "vorlage", "template_number": "26/0261"},
        {"id": "B", "fuer": ["F1"], "art": "beratung", "session_date": "2026-09-28",
         "committee": "Rat", "titel_enthaelt": "Liquiditätskredit"}]}
    leer = {m["id"]: m["vorhanden"] for m in deep._material_pruefen(fall, {})}
    assert leer == {"V": False, "B": False}
    voll = {"attachments": [{"template_number": "26/0261/1"}],
            "agenda": [{"session_date": "2026-09-28", "committee": "Rat",
                        "title": "Verlängerung des Liquiditätskreditvertrages"}]}
    assert {m["id"]: m["vorhanden"] for m in deep._material_pruefen(fall, voll)} == {"V": True, "B": True}


def test_grafik_wird_erkannt():
    """Die Kontenebene (10/2026) belegt sich über die Grafik unter der Antwort."""
    from scripts import eval_ask_gold as ask
    from scripts import eval_deep_gold as deep
    fall = {"material": [{"id": "G", "fuer": ["F1"], "art": "grafik", "titel_enthaelt": "Parkgebühren"}]}
    ohne = ask.material_form({"chart": {"title": "Steuereinnahmen insgesamt"}})
    mit = ask.material_form({"chart": {"title": "Parkgebühren — Einnahmen (Ist)"}})
    assert [m["vorhanden"] for m in deep._material_pruefen(fall, ohne)] == [False]
    assert [m["vorhanden"] for m in deep._material_pruefen(fall, mit)] == [True]
    assert [m["vorhanden"] for m in deep._material_pruefen(fall, ask.material_form({}))] == [False]


def test_wahlfaelle_laufen_nur_bei_frag_den_rat():
    """Die Recherche bekommt den Wahl-Baustein nicht — ihre Messung bliebe rot,
    ohne dass sich an ihr etwas ändern ließe."""
    nur_ask = {f["id"] for f in _faelle() if f.get("wege") == ["ask"]}
    assert {"ratswahl-2026-sitzverteilung", "ob-stichwahl-2026"} <= nur_ask


def test_auswahl_bricht_bei_unbekannter_id_ab():
    """Ein Tippfehler in `--nur` liefe sonst als Lauf über null Fälle durch."""
    from scripts import eval_deep_gold as deep
    alle = _faelle()
    with pytest.raises(SystemExit, match="Unbekannte Fall-ids: gibts-nicht"):
        deep.faelle_waehlen(alle, "ask", "brokhausen-stand,gibts-nicht")
    assert [c["id"] for c in deep.faelle_waehlen(alle, "ask", "brokhausen-stand")] == ["brokhausen-stand"]
    # Ein vorhandener Fall, der nur für „ask“ gilt, ist für „deep“ kein Fehler.
    assert deep.faelle_waehlen(alle, "deep", "ratswahl-2026-sitzverteilung") == []
    assert len(deep.faelle_waehlen(alle, "ask", None)) > len(deep.faelle_waehlen(alle, "deep", None))
