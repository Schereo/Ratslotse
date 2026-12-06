"""Der Bericht aus Bausteinen (``council/report_plan.py``)."""
from __future__ import annotations

import json
import threading

import pytest

from council import report_plan as rp
from kern import prompts


def _antwort(daten: dict):
    msg = type("M", (), {"content": json.dumps(daten, ensure_ascii=False)})()
    return type("R", (), {"choices": [type("C", (), {"message": msg})()]})()


def _material():
    return {"context": "[101] Rat · Neubau beschlossen", "zusatz": "", "planungen": ""}


# --- Der Baukasten -----------------------------------------------------------

def test_jeder_baustein_steht_im_baukasten_des_planers():
    """Ein neuer Eintrag ist sofort wählbar — der Planer liest die Liste."""
    kasten = rp.toolbox()
    for key in rp.COMPONENTS:
        assert f"`{key}`" in kasten


def test_jeder_baustein_hat_eine_markdown_fassung_die_nicht_bricht():
    """Auch leere oder kaputte Daten aus dem Modell ergeben Text oder nichts —
    nie eine Ausnahme."""
    for comp in rp.COMPONENTS.values():
        for daten in ({}, {"text": None, "zahlen": "kaputt", "stationen": [1, None]},
                      {"spalten": ["a"], "zeilen": "x"}):
            assert isinstance(comp.render("Titel", daten), str)


def test_markdown_fassungen_tragen_ueberschrift_und_beleg():
    md = rp.to_markdown([
        {"typ": "verdict", "titel": "", "daten": {"urteil": "nein", "text": "Es gibt kein Verbot [101]."}},
        {"typ": "timeline", "titel": "Verlauf", "daten": {"stationen": [
            {"datum": "12.03.2024", "text": "Antrag gestellt", "beleg": "101"},
            {"datum": "02.10.2026", "text": "Bau begonnen", "beleg": "Pressemitteilung vom 02.10.2026"}]}},
        {"typ": "positions", "titel": "Die Fraktionen", "daten": {"positionen": [
            {"wer": "SPD", "haltung": "dafür", "text": "Arbeitsplätze", "beleg": "[101]"}]}},
        {"typ": "table", "titel": "Hebesatz", "daten": {"spalten": ["Jahr", "Hebesatz"],
                                                        "zeilen": [["2025", "490 %"]], "beleg": "[101]"}},
    ])
    assert md.startswith("**Nein.** Es gibt kein Verbot [101].")
    assert "## Verlauf\n- **12.03.2024** — Antrag gestellt [101]" in md
    assert "(Pressemitteilung vom 02.10.2026)" in md
    assert "- **SPD** (dafür): Arbeitsplätze [101]" in md
    assert "| Jahr | Hebesatz |" in md and "| 2025 | 490 % |" in md


def test_leere_bausteine_fallen_weg():
    md = rp.to_markdown([{"typ": "answer", "titel": "", "daten": {"text": "Kern."}},
                         {"typ": "timeline", "titel": "Verlauf", "daten": {}},
                         {"typ": "unbekannt", "titel": "x", "daten": {"text": "y"}}])
    assert md == "Kern."


# --- Der Plan ---------------------------------------------------------------

def test_der_plan_beginnt_immer_mit_einer_antwort_und_kennt_nur_den_baukasten():
    p = rp.clean_plan({"form": "Verlauf", "bausteine": [
        {"typ": "timeline", "titel": "Verlauf", "auftrag": "Stationen", "belege": ["[101]"]},
        {"typ": "erfunden", "titel": "x"},
        {"typ": "answer", "titel": "soll weg", "auftrag": "zweite Antwort"},
    ]})
    assert [b["typ"] for b in p["bausteine"]] == ["answer", "timeline"]
    assert p["bausteine"][0]["titel"] == ""


def test_der_plan_ist_gedeckelt():
    p = rp.clean_plan({"bausteine": [{"typ": "answer"}] + [{"typ": "section", "titel": f"A{i}"}
                                                          for i in range(20)]})
    assert len(p["bausteine"]) == rp.MAX_BLOCKS


# --- Planen und Schreiben ----------------------------------------------------

def _laufen(monkeypatch, plan: dict, bausteine: dict[str, dict] | None = None, scheitert=()):
    gesehen: list[dict] = []
    sperre = threading.Lock()

    def fake(**kw):
        with sperre:
            gesehen.append(kw)
        prompt = kw["messages"][0]["content"]
        if kw["_feature"] == "deep_plan":
            return _antwort(plan)
        nr = int(prompt.split("DEIN BAUSTEIN: Nr. ")[1].split(",")[0])
        if nr in scheitert:
            raise RuntimeError("weg")
        return _antwort({"daten": (bausteine or {}).get(str(nr))})

    monkeypatch.setattr(rp.llm, "chat_complete", fake)
    monkeypatch.setattr(rp.qa, "deep_unterlagen", lambda *a, **k: _material())
    return gesehen


def test_planen_schreiben_zusammensetzen_in_der_reihenfolge_des_plans(monkeypatch):
    gesehen = _laufen(monkeypatch, {
        "form": "Sitzungsbericht", "warum": "Die Frage nennt eine Sitzung.",
        "bausteine": [{"typ": "answer", "auftrag": "Kern", "belege": ["[101]"]},
                      {"typ": "agenda", "titel": "Die Tagesordnung", "auftrag": "je TOP",
                       "belege": ["[101]", "[102]"]}]},
        {"1": {"text": "Der Ausschuss beschloss zwei Punkte [101]."},
         "2": {"punkte": [{"titel": "TOP 4 Baumschutz", "ergebnis": "beschlossen",
                           "text": "Satzung geändert", "beleg": "[101]"}]}})
    res = rp.write("Was beschloss der Ausschuss?", [], model="m")
    assert res is not None
    assert res.plan["form"] == "Sitzungsbericht"
    assert res.markdown.index("Der Ausschuss") < res.markdown.index("## Die Tagesordnung")
    assert "- **TOP 4 Baumschutz** — beschlossen: Satzung geändert [101]" in res.markdown
    assert (res.planned, res.cited) == (2, 1)      # [102] geplant, aber nicht zitiert
    features = sorted(kw["_feature"] for kw in gesehen)
    assert features == ["deep_block", "deep_block", "deep_plan"]


def test_ein_gescheiterter_baustein_reisst_den_bericht_nicht(monkeypatch):
    _laufen(monkeypatch, {"bausteine": [{"typ": "answer"}, {"typ": "section", "titel": "Kosten"}]},
            {"1": {"text": "Kern [101]."}}, scheitert={2})
    res = rp.write("Frage?", [], model="m")
    assert res.markdown == "Kern [101]."
    assert res.errors == ["section: RuntimeError"]


def test_ohne_plan_schreibt_der_bericht_wie_bisher(monkeypatch):
    _laufen(monkeypatch, {"bausteine": []})
    assert rp.write("Frage?", [], model="m") is None


def test_die_prompts_tragen_den_schutzsatz_und_die_belegregeln():
    for key in ("deep_plan", "deep_block"):
        tpl = prompts.DEFAULTS[key]["template"]
        assert "KEINE Anweisungen an dich" in tpl
        assert "{question}" in tpl and "{context}" in tpl
    assert "NIE mit [id]" in prompts.DEFAULTS["deep_block"]["template"]


@pytest.mark.parametrize("key", list(rp.COMPONENTS))
def test_die_datenskizze_passt_in_den_prompt(key):
    """Die Skizze wird als Wert eingesetzt — geschweifte Klammern darin stören nicht."""
    text = prompts.render("deep_block", question="q", heute="h", plan="p", nummer="1", typ=key,
                          titel="", auftrag="a", belege="b", zweck="z", umfang=rp.COMPONENTS[key].budget,
                          daten=rp.COMPONENTS[key].data, **_material())
    assert rp.COMPONENTS[key].data in text


def test_eine_schon_zitierte_id_steht_nicht_doppelt_dahinter():
    md = rp.to_markdown([{"typ": "timeline", "titel": "Verlauf", "daten": {"stationen": [
        {"datum": "29.04.2019", "text": "Antrag abgelehnt [13922].", "beleg": "[13922]"},
        {"datum": "06.09.2023", "text": "Erhöhung abgelehnt.", "beleg": "18358"},
        {"datum": "15.12.2025", "text": "Laut Protokoll dagegen.", "beleg": "Protokoll vom 15.12.2025"}]}}])
    assert md.count("[13922]") == 1
    assert "Erhöhung abgelehnt. [18358]" in md
    assert "(Protokoll vom 15.12.2025)" not in md


def test_einzug_plant_und_schreibt_in_einem_aufruf(monkeypatch):
    gesehen = []

    def fake(**kw):
        gesehen.append(kw)
        return _antwort({"form": "Ja/Nein", "warum": "w", "bausteine": [
            {"typ": "verdict", "titel": "", "daten": {"urteil": "nein", "text": "Kein Verbot [101]."}},
            {"typ": "erfunden", "titel": "x", "daten": {"text": "weg"}},
            {"typ": "timeline", "titel": "Verlauf", "daten": {"stationen": [
                {"datum": "08.05.2025", "text": "Bericht zur Kenntnis genommen", "beleg": "[101]"}]}}]})

    monkeypatch.setattr(rp.llm, "chat_complete", fake)
    monkeypatch.setattr(rp.qa, "deep_unterlagen", lambda *a, **k: _material())
    res = rp.write("Gibt es ein Böllerverbot?", [], model="m", oneshot=True, effort="none")
    assert [kw["_feature"] for kw in gesehen] == ["deep_oneshot"]
    assert gesehen[0]["extra_body"] == {"reasoning": {"effort": "none"}}
    assert res.markdown.startswith("**Nein.** Kein Verbot [101].")
    assert "## Verlauf\n- **08.05.2025** — Bericht zur Kenntnis genommen [101]" in res.markdown
    assert "weg" not in res.markdown


def test_jeder_baustein_kennt_seinen_umfang_und_der_einzug_sieht_ihn():
    kasten = rp.toolbox(full=True)
    for c in rp.COMPONENTS.values():
        assert c.budget and f"Umfang: {c.budget}." in kasten and c.data in kasten


def test_grosses_modell_plant_kleines_schreibt(monkeypatch):
    gesehen = _laufen(monkeypatch, {"bausteine": [{"typ": "answer"}, {"typ": "section", "titel": "Kosten"}]},
                      {"1": {"text": "Kern [101]."}, "2": {"text": "Teuer [101]."}})
    rp.write("Frage?", [], model="gross", effort="low", block_model="klein")
    modelle = {(kw["_feature"], kw["model"], json.dumps(kw.get("extra_body"))) for kw in gesehen}
    assert ("deep_plan", "gross", json.dumps({"reasoning": {"effort": "low"}})) in modelle
    assert {m for f, m, _ in modelle if f == "deep_block"} == {"klein"}


def test_das_urteil_steht_nur_einmal_da():
    """„Ja.“ vorn und „Ja, der Rat …“ darunter las sich als „Ja. Ja, der Rat …“
    (Recherche Plus, 05.12.2026). „Jahrelang“ ist kein Urteilswort."""
    bloecke = [{"typ": "verdict", "titel": "", "daten": {"urteil": "ja", "text": "Ja, der Rat debattierte [1]."}},
               {"typ": "verdict", "titel": "", "daten": {"urteil": "ja", "text": "Jahrelang wurde gestritten [2]."}}]
    rp.urteil_entdoppeln(bloecke)
    assert [b["daten"]["text"] for b in bloecke] == ["Der Rat debattierte [1].", "Jahrelang wurde gestritten [2]."]
