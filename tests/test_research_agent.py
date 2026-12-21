"""Das Nachfassen der Gründlichen Recherche (``council/research_agent.py``).

Was hier festgehalten wird:

- **Die Schleife endet immer** — nach ``finish``, nach den erlaubten Aufrufen
  oder wenn das Modell ausfällt — und nimmt die Recherche nie mit.
- **Was dazukommt, ist gedeckelt** und nie doppelt: Mehr Kontext heißt nicht
  mehr Bericht.
- **Jeder Aufruf ist ein Paar im Strom**: ``text`` (warum gesucht wird) und
  danach ``detail`` (was dabei herauskam). Darauf baut die Anzeige.
- **Das Modell ruft nur Werkzeuge**, keine anderen Methoden.
- **Ohne Notizen bleibt der Berichts-Prompt zeichengleich.**
"""
from __future__ import annotations

import json
from types import SimpleNamespace

import pytest

from council import qa
from council import research_agent as ra
from council.store import CouncilStore
from kern import llm


def _call(name: str, **args) -> SimpleNamespace:
    return SimpleNamespace(id=f"c-{name}-{len(args)}",
                           function=SimpleNamespace(name=name, arguments=json.dumps(args)))


def _resp(*calls: SimpleNamespace) -> SimpleNamespace:
    return SimpleNamespace(choices=[SimpleNamespace(
        message=SimpleNamespace(content=None, tool_calls=list(calls)))])


def _decision(i: int, **extra) -> dict:
    return {"id": i, "session_date": f"2025-01-{i:02d}", "committee": "Rat", "outcome": "accepted",
            "title": f"Beschluss {i}", "summary": f"Text {i}", "template_number": f"25/{i:04d}",
            "ksinr": 100 + i, **extra}


def _speech(i: int) -> dict:
    return {"id": i, "session_date": "2025-02-01", "committee": "ASUK", "speaker": f"Person {i}",
            "party": "SPD", "text": f"Beitrag {i}", "answer": ""}


class FakeStore:
    def get_decisions_by_ids(self, ids):
        return [_decision(i) for i in ids]

    def wortbeitraege_by_ids(self, ids):
        return [_speech(i) for i in ids]

    def wortbeitraege_zu_beschluessen(self, decisions, max_gesamt=6, max_je_top=4):
        return [_speech(900 + d["id"]) for d in decisions]

    def presse_by_ids(self, ids):
        return [{"id": i, "date": "2025-03-01", "title": f"Meldung {i}", "auszug": "…"} for i in ids]

    def vorlage_texts_for(self, nrs):
        return {n: "Sachverhalt: Die Sanierung kostet 2,4 Millionen Euro. Der Bau beginnt 2027." for n in nrs}

    def search_presse_fts(self, query, limit=20):
        return [(77, 3.0, ""), (78, 2.0, "")]

    def get_decisions(self, ksinr):
        return [_decision(ksinr - 100, item_number="7", title="7 Baumschutzsatzung")]

    def hauptbeschluesse(self, ids):
        return list(ids)

    _top_schluessel = staticmethod(CouncilStore._top_schluessel)


class FakeEmb:
    def __init__(self, decisions=(), speeches=(), press=()):
        self.decisions, self.speeches, self.press = list(decisions), list(speeches), list(press)
        self.asked: list[tuple] = []

    def hybrid_search(self, store, query, expanded, top_k=25, pool=45, **_):
        self.asked.append(("decisions", query, expanded))
        return [(i, 1.0) for i in self.decisions]

    def search_wortbeitraege(self, store, query, expanded, **_):
        self.asked.append(("speeches", query, expanded))
        return [(i, 1.0) for i in self.speeches]

    def search_presse(self, store, query, expanded, **_):
        return [(i, 1.0) for i in self.press]

    def search_wortbeitraege_von_person(self, store, query, nachname, top_k=10, name=""):
        self.asked.append(("person", nachname, name))
        return [{**_speech(31), "ksinr": 140, "top": "7 Baumschutzsatzung - Beschluss"}]


@pytest.fixture(autouse=True)
def _keine_nebenwege(monkeypatch: pytest.MonkeyPatch):
    """Die Helfer aus ``qa`` fassen den echten Store an — hier nicht nötig."""
    monkeypatch.setattr(qa, "parteien_aufloesen", lambda store, rows: None)
    monkeypatch.setattr(qa, "protokolle_verlinken", lambda store, rows: None)


def _laufen(monkeypatch, antworten, pool=None, emb=None, **kw):
    gesehen: list[dict] = []
    folge = iter(antworten)

    def fake(**kwargs):
        gesehen.append(kwargs)
        a = next(folge)
        if isinstance(a, Exception):
            raise a
        return a

    monkeypatch.setattr(llm, "chat_complete", fake)
    pool = pool or ra.Pool([_decision(1), _decision(2)], [], [])
    ereignisse: list[dict] = []
    result = ra.run(FakeStore(), "Wie ist der Stand?", [{"name": "Stand", "question": "Was gilt?"}],
                    pool, emit=ereignisse.append, emb=emb or FakeEmb(), **kw)
    return result, pool, ereignisse, gesehen


def test_sucht_nach_notiert_und_endet(monkeypatch):
    emb = FakeEmb(decisions=[2, 5, 6], speeches=[11, 12])
    result, pool, ereignisse, gesehen = _laufen(monkeypatch, [
        _resp(_call("search_decisions", why="Mir fehlt der Stand von 2026.", question="Stand 2026",
                    terms="Sachstand Umsetzung"),
              _call("search_speeches", why="Ich suche die Zusage der Verwaltung.", question="Zusage",
                    terms="Zusage Verwaltung")),
        _resp(_call("finish", findings=["Am 05.01.2025 beschloss der Rat X [5]."],
                    open=["Ein Termin für den Baubeginn steht nirgends."])),
    ], emb=emb)
    assert [c["id"] for c in pool.candidates] == [1, 2, 5, 6], "2 stand schon da und kommt nicht doppelt"
    assert [w["id"] for w in pool.debates] == [11, 12]
    assert result.calls == 2 and result.rounds == 2 and result.error is None
    assert result.findings and result.open
    # Die Reihenfolge im Strom: erster Blick, dann je Aufruf Text und Ergebnis, am Ende die Notizen.
    assert ereignisse[0] == {"text": "Das Gefundene gegen die Frage halten"}
    assert ereignisse[1] == {"detail": "da fehlt noch etwas — ich fasse nach"}
    # Ohne Schlusspunkt — die Liste hängt dem laufenden Schritt selbst „ …“ an.
    assert ereignisse[2] == {"text": "Mir fehlt der Stand von 2026"}
    assert ereignisse[3]["detail"].startswith("2 weitere Beschlüsse")
    assert ereignisse[4] == {"text": "Ich suche die Zusage der Verwaltung"}
    assert ereignisse[5]["detail"].startswith("2 weitere Wortbeiträge")
    assert ereignisse[6]["text"] == "Nachfassen abgeschlossen" and "offen" in ereignisse[6]["detail"]
    # Die erste Runde muss ein Werkzeug rufen; das Modell sieht die Kurzliste.
    assert gesehen[0]["tool_choice"] == "required" and gesehen[0]["_feature"] == "deep_agent"
    assert "[1] 01.01.2025 · Rat · angenommen · Beschluss 1" in gesehen[0]["messages"][1]["content"]
    # Das Ergebnis des Werkzeugs geht als tool-Nachricht zurück.
    assert any(m["role"] == "tool" and "NEU IN DER LISTE" in m["content"] for m in gesehen[1]["messages"])


def test_reicht_das_material_gibt_es_keinen_aufruf(monkeypatch):
    result, pool, ereignisse, _ = _laufen(monkeypatch, [_resp(_call("finish", findings=["x [1]"], open=[]))])
    assert result.calls == 0 and len(pool.candidates) == 2
    assert ereignisse == [{"text": "Das Gefundene gegen die Frage halten"},
                          {"detail": "nichts fehlt, das Material reicht"}]


def test_die_letzte_runde_erzwingt_finish(monkeypatch):
    emb = FakeEmb(decisions=[])
    suche = _resp(_call("search_decisions", why="w", question="q", terms="t"))
    result, _, _, gesehen = _laufen(monkeypatch, [suche] * (ra.MAX_ROUNDS - 1) + [
        _resp(_call("finish", findings=[], open=["nichts gefunden"]))], emb=emb)
    assert result.rounds == ra.MAX_ROUNDS
    assert gesehen[-1]["tool_choice"] == {"type": "function", "function": {"name": "finish"}}
    assert result.open == ["nichts gefunden"]


def test_mehr_als_die_erlaubten_aufrufe_werden_nicht_ausgefuehrt(monkeypatch):
    emb = FakeEmb(decisions=[])
    viele = _resp(*[_call("search_decisions", why=f"w{i}", question=f"q{i}", terms="t")
                    for i in range(ra.MAX_CALLS + 3)])
    result, _, _, gesehen = _laufen(monkeypatch, [viele, _resp(_call("finish", findings=[], open=[]))],
                                    emb=emb)
    assert result.calls == ra.MAX_CALLS and len(emb.asked) == ra.MAX_CALLS
    assert sum("aufgebraucht" in m["content"] for m in gesehen[1]["messages"] if m["role"] == "tool") == 3


def test_was_dazukommt_ist_gedeckelt(monkeypatch):
    emb = FakeEmb(decisions=range(10, 40))
    _, pool, _, _ = _laufen(monkeypatch, [
        _resp(_call("search_decisions", why="w", question="a", terms="t")),
        _resp(_call("search_decisions", why="w", question="b", terms="t")),
        _resp(_call("finish", findings=[], open=[]))], emb=emb)
    assert len(pool.candidates) == 2 + ra.ADD_DECISIONS and pool.room("decisions") == 0


def test_ein_ausfall_des_modells_beendet_nur_die_schleife(monkeypatch):
    result, pool, _, _ = _laufen(monkeypatch, [RuntimeError("503")])
    assert result.error and result.calls == 0 and len(pool.candidates) == 2


def test_das_modell_ruft_nur_werkzeuge(monkeypatch):
    """``_speeches`` ist eine Methode der Klasse, aber kein Werkzeug."""
    result, _, ereignisse, _ = _laufen(monkeypatch, [
        _resp(_call("_speeches", why="w"), _call("run", why="w")),
        _resp(_call("finish", findings=[], open=[]))])
    assert result.calls == 0
    assert not any("detail" in e and e.get("detail") == "das hat nicht geklappt" for e in ereignisse)


def test_stopp_wirkt_vor_dem_naechsten_aufruf(monkeypatch):
    result, _, _, gesehen = _laufen(monkeypatch, [], stop=lambda: True)
    assert result.rounds == 0 and not gesehen


def test_vorgang_aussprache_und_vorlage(monkeypatch):
    from council import akte_suche
    monkeypatch.setattr(akte_suche, "material", lambda store, frage, cands: {
        "decisions": [_decision(1), _decision(8)], "speeches": [_speech(21)], "press": []})
    result, pool, ereignisse, _ = _laufen(monkeypatch, [
        _resp(_call("follow_matter", why="Ich sehe mir den ganzen Vorgang an.", decision_id=1),
              _call("read_debate", why="Was wurde dazu gesagt?", decision_id=2),
              _call("read_template", why="Ich lese die Kosten nach.", decision_id=1, keywords="Sanierung kostet")),
        _resp(_call("finish", findings=["Die Sanierung kostet 2,4 Millionen Euro [1]."], open=[]))])
    assert [c["id"] for c in pool.candidates] == [1, 2, 8]
    assert {w["id"] for w in pool.debates} == {21, 902}
    assert "2,4 Millionen" in pool.passages[1]
    details = [e["detail"] for e in ereignisse if "detail" in e]
    assert "1 weitere Station · 1 Wortbeitrag" in details
    assert "1 Wortbeitrag gelesen · Person 902" in details
    assert "Stelle in der Vorlage 25/0001 gelesen" in details
    assert [z["tool"] for z in result.log] == ["follow_matter", "read_debate", "read_template"]


def test_der_satz_fuer_den_menschen_ist_gekappt_und_entschaerft(monkeypatch):
    lang = "Ich suche weiter. " * 30
    _, _, ereignisse, _ = _laufen(monkeypatch, [
        _resp(_call("search_press", why=lang, question="q")),
        _resp(_call("finish", findings=[], open=[]))])
    satz = ereignisse[2]["text"]
    assert len(satz) <= ra.WHY_MAX + 2 and "\n" not in satz


def test_presse_erst_listen_dann_auswaehlen(monkeypatch):
    """Zu großen Themen gibt es Dutzende Meldungen — ins Material kommt nur,
    was das Modell aus der Liste wählt."""
    emb = FakeEmb(press=[70])
    _, pool, ereignisse, gesehen = _laufen(monkeypatch, [
        _resp(_call("search_press", why="Ich sehe nach, was die Stadt gemeldet hat.", question="Stand",
                    terms="Stadion Vertrag")),
        _resp(_call("read_press", why="Ich lese die Meldung zum Vertrag.", press_ids=[77])),
        _resp(_call("finish", findings=[], open=[]))], emb=emb)
    liste = next(m["content"] for m in gesehen[1]["messages"] if m["role"] == "tool")
    assert "(P70)" in liste and "(P77)" in liste and "(P78)" in liste
    assert [p["id"] for p in pool.press] == [77], "die Liste allein nimmt nichts ins Material"
    assert "3 Meldungen zur Auswahl" in [e.get("detail") for e in ereignisse]


def test_sitzung_nachschlagen_holt_die_ganze_tagesordnung(monkeypatch):
    monkeypatch.setattr(qa, "finde_sitzungen", lambda store, text: [
        {"committee": "Umweltausschuss", "session_date": "2026-02-12", "decision_ids": list(range(40, 56))}])
    result, pool, ereignisse, gesehen = _laufen(monkeypatch, [
        _resp(_call("read_session", why="Ich schlage die Sitzung nach.", session="Umweltausschuss am 12.02.2026")),
        _resp(_call("finish", findings=[], open=[]))])
    assert len(pool.candidates) == 2 + 16, "eigener Topf: nicht an ADD_DECISIONS gedeckelt"
    assert pool.added["session"] == 16 and pool.added["decisions"] == 0
    antwort = next(m["content"] for m in gesehen[1]["messages"] if m["role"] == "tool")
    assert "read_debate" in antwort and "follow_matter" in antwort, "der Hinweis auf den nächsten Schritt"
    assert "Umweltausschuss am 12.02.2026: 16 Beschlüsse dazu" in [e.get("detail") for e in ereignisse]


def test_personenfrage_holt_ihre_beitraege_und_die_beschluesse_dazu(monkeypatch):
    monkeypatch.setattr(qa, "finde_person", lambda store, text: {"name": "Paula Muster", "nachname": "Muster"})
    emb = FakeEmb()
    _, pool, ereignisse, _ = _laufen(monkeypatch, [
        _resp(_call("search_speeches", why="Ich suche ihre Wortmeldungen.", question="Baumschutz",
                    terms="Baumschutz", speaker="Paula Muster")),
        _resp(_call("finish", findings=[], open=[]))], emb=emb)
    assert ("person", "Muster", "Paula Muster") in emb.asked
    assert [w["id"] for w in pool.debates] == [31]
    assert 40 in [c["id"] for c in pool.candidates], "der Beschluss derselben Sitzung und desselben Punkts"
    assert any("1 Beschluss dazu" in (e.get("detail") or "") for e in ereignisse)


def test_derselbe_aufruf_laeuft_nicht_zweimal(monkeypatch):
    emb = FakeEmb(decisions=[])
    gleich = _call("search_decisions", why="w", question="q", terms="t")
    result, _, ereignisse, gesehen = _laufen(monkeypatch, [
        _resp(gleich), _resp(_call("search_decisions", why="anders gesagt", question="q", terms="t")),
        _resp(_call("finish", findings=[], open=[]))], emb=emb)
    assert result.calls == 1 and len(emb.asked) == 1
    assert sum("Schon ausgeführt" in m["content"] for m in gesehen[2]["messages"] if m["role"] == "tool") == 1


def test_nachlesen_in_vorlagen_ist_gedeckelt(monkeypatch):
    pool = ra.Pool([_decision(i) for i in range(1, 7)], [], [])
    lesen = [_call("read_template", why="w", decision_id=i, keywords="Sanierung kostet") for i in range(1, 6)]
    result, pool, _, gesehen = _laufen(monkeypatch, [_resp(*lesen), _resp(_call("finish", findings=[], open=[]))],
                                       pool=pool)
    assert len(pool.passages) == ra.READ_TEMPLATE_MAX
    assert sum("genug in Vorlagen nachgelesen" in m["content"]
               for m in gesehen[1]["messages"] if m["role"] == "tool") == 5 - ra.READ_TEMPLATE_MAX


def test_der_stand_vor_der_schleife_bleibt_fuer_die_messung(monkeypatch):
    emb = FakeEmb(decisions=[5])
    result, pool, _, _ = _laufen(monkeypatch, [
        _resp(_call("search_decisions", why="w", question="q", terms="t")),
        _resp(_call("finish", findings=[], open=[]))], emb=emb)
    assert result.before["decisions"] == [1, 2] and [c["id"] for c in pool.candidates] == [1, 2, 5]


# ------------------------------------------------------------------ Notizen

def test_notizen_block_traegt_ab_werk_nur_das_offene():
    """Die Befunde sind eine Auswahl aus der Kurzliste — im Prompt richtet sich
    der Bericht an ihnen aus und lässt weg, was daneben im Material steht
    (gemessen 29.11.2026, Schlossplatz: 73 % → 50 %)."""
    r = ra.Result(findings=["Der Rat beschloss X [5]."], open=["Der Termin fehlt."])
    block = ra.notes_block(r)
    assert "Der Termin fehlt." in block and "Der Rat beschloss X" not in block
    assert "Maßgeblich bleibt der Wortlaut" in block and "statt eine Annahme zu treffen" in block
    assert "Der Rat beschloss X [5]." in ra.notes_block(r, with_findings=True)
    assert ra.notes_block(None) == "" and ra.notes_block(ra.Result()) == ""
    assert ra.notes_block(ra.Result(findings=["nur ein Befund"])) == ""


def test_ohne_notizen_bleibt_der_berichts_prompt_zeichengleich(monkeypatch):
    prompts_gesehen: list[str] = []

    def fake_stream(**kwargs):
        prompts_gesehen.append(kwargs["messages"][0]["content"])
        yield "ok"

    monkeypatch.setattr(llm, "chat_stream", fake_stream)
    cands = [_decision(1)]
    list(qa.deep_bericht_stream("Frage?", cands))
    list(qa.deep_bericht_stream("Frage?", cands, notizen=""))
    list(qa.deep_bericht_stream("Frage?", cands, notizen=ra.notes_block(
        ra.Result(findings=["Befund [1]"], open=["Der Termin fehlt."]))))
    assert prompts_gesehen[0] == prompts_gesehen[1]
    assert "NOTIZEN DER RECHERCHE" in prompts_gesehen[2]
    assert prompts_gesehen[2].index("NOTIZEN DER RECHERCHE") < prompts_gesehen[2].rindex("FRAGE:")


def test_jedes_werkzeug_im_schema_gibt_es_wirklich():
    namen = {t["function"]["name"] for t in ra.schemas(attachments=True)}
    assert namen - {"finish"} == {n for n in dir(ra.Tools) if not n.startswith("_")}
    # Without the attachment index (flag `anlagen-stellen` off) its tools are not offered.
    assert namen - {t["function"]["name"] for t in ra.schemas()} == set(ra._ATTACHMENT_TOOLS)
    for t in ra.schemas(attachments=True):
        if t["function"]["name"] != "finish":
            assert "why" in t["function"]["parameters"]["required"], t["function"]["name"]


# ------------------------------------------------------------------ Prüfrunde (Messvariante)

def test_pruefung_liest_die_liste_und_uebersteht_kaputtes_json(monkeypatch):
    antwort = {"fehlt": [{"fakt": "Am 05.06.2026 wurde der Vertrag unterzeichnet.", "quelle": "PM 05.06.2026"},
                         {"quelle": "ohne Fakt"}, "kein Objekt"],
               "falsch": [{"aussage": "Der Bau hat begonnen.", "richtig": "Baubeginn ist für 2027 vorgesehen."}]}
    monkeypatch.setattr(llm, "chat_complete", lambda **kw: SimpleNamespace(choices=[SimpleNamespace(
        message=SimpleNamespace(content="```json\n" + json.dumps(antwort) + "\n```"))]))
    p = qa.deep_pruefe("AUFTRAG", "ENTWURF")
    assert [f["fakt"] for f in p["fehlt"]] == ["Am 05.06.2026 wurde der Vertrag unterzeichnet."]
    assert p["falsch"][0]["richtig"].startswith("Baubeginn")
    monkeypatch.setattr(llm, "chat_complete", lambda **kw: SimpleNamespace(choices=[SimpleNamespace(
        message=SimpleNamespace(content="kein JSON"))]))
    assert qa.deep_pruefe("AUFTRAG", "ENTWURF") == {"fehlt": [], "falsch": []}


def test_ueberarbeitung_bekommt_auftrag_entwurf_und_befunde(monkeypatch):
    gesehen: list[dict] = []

    def fake_stream(**kwargs):
        gesehen.append(kwargs)
        yield "neu"

    monkeypatch.setattr(llm, "chat_stream", fake_stream)
    text = "".join(qa.deep_ueberarbeite_stream("AUFTRAG", "ENTWURF", {
        "fehlt": [{"fakt": "Der Vertrag wurde am 05.06.2026 unterzeichnet.", "quelle": "PM"}], "falsch": []}))
    assert text == "neu"
    rollen = [m["role"] for m in gesehen[0]["messages"]]
    assert rollen == ["user", "assistant", "user"] and gesehen[0]["_feature"] == "deep_revision"
    auftrag = gesehen[0]["messages"][2]["content"]
    assert "Der Vertrag wurde am 05.06.2026 unterzeichnet. (PM)" in auftrag
    assert "Steht er NICHT in den Unterlagen, lass ihn weg" in auftrag
