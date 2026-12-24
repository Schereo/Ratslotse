"""Jeder LLM-Text über einen Beschluss kennt dessen Ergebnis — auch die übrigen.

#1497 hat Kurzfassung und Einzeiler repariert (``council/outcome_note.py``,
``tests/test_ergebnis_zusammenfassung.py``). Dieser Wächter deckt die anderen
Textarten ab, die das Audit vom 23.09.2026 angesehen hat:

* **Themen-Beschreibungen** (``entities.describe``) bekamen das Ergebnis
  nicht und bauten auf den falschen Einzeilern auf: Von 20 Themen, deren
  Beschlüsse alle scheiterten, bestanden 8–9 die Eval — „TSH Konzept Berlin"
  hieß „… der Bau neuer Dreifeldsporthallen … beschlossen", beide abgelehnt.
  Repariert; ``scripts/fix_outcome_summaries.py --nur themen`` zieht nach.
* **Interesse, Tragweite, Ziele, Rückblicke, Viertel, Quiz, Fundstück**
  kannten es schon (0 Fehler in den Stichproben). Der Wächter hält fest,
  dass das so bleibt — ein Rückschritt dort fiele sonst niemandem auf.

Die echten Läufe gegen das Modell: ``eval/run_ergebnis_texte.py``.
"""
from __future__ import annotations

import importlib
import json
from types import SimpleNamespace

import pytest

from council import entities
from council.scraper import CouncilSession
from council.store import CouncilStore

LANG = "Die Verwaltung wird beauftragt, den Hebesatz der Grundsteuer B auf 490 v. H. anzuheben. " * 3

ABGELEHNT = {
    "id": 7, "title": "Hebesatzung 2024", "official_text": LANG, "summary": "Hebesatz steigt.",
    "committee": "Rat", "session_date": "2023-12-11", "outcome": "rejected",
    "raw_result": "- einstimmig abgelehnt -", "vote": "unanimous", "interest_reason": "",
}


class _Mitschnitt:
    """Attrappe für ``llm.chat_complete``: hält den Prompt fest, antwortet passend."""

    def __init__(self, antwort: dict | str):
        self.antwort = antwort
        self.prompt = ""

    def __call__(self, **kw):
        self.prompt = "\n".join(str(m.get("content")) for m in kw.get("messages") or [])
        inhalt = self.antwort if isinstance(self.antwort, str) else json.dumps(self.antwort)
        return SimpleNamespace(choices=[SimpleNamespace(message=SimpleNamespace(content=inhalt))],
                               usage=SimpleNamespace(prompt_tokens=1, completion_tokens=1))


def test_entity_description_prompt_carries_outcome(monkeypatch):
    fake = _Mitschnitt("Eine Steuer; die Erhöhung wurde abgelehnt.")
    monkeypatch.setattr(entities.llm, "chat_complete", fake)
    angenommen = {**ABGELEHNT, "title": "Radweg", "outcome": "accepted"}
    entities.describe("Grundsteuer", "project", [ABGELEHNT, angenommen, {**ABGELEHNT, "outcome": None}])
    assert "[ABGELEHNT]: Hebesatzung 2024" in fake.prompt
    assert "[angenommen]: Radweg" in fake.prompt
    assert "[Ergebnis unbekannt]" in fake.prompt
    assert "nie als Beschluss" in fake.prompt


def test_short_version_from_the_template_knows_the_outcome_and_is_checked(monkeypatch):
    """Without the wording the template is the only source, and it always reads
    like a decision. The text only counts once it held against its source."""
    from council import simple_summary

    asked: list[str] = []
    answers = [
        {"einfach": "Die Steuer steigt."},                               # outcome missing: thrown away
        {"einfach": "Abgelehnt wurde, die Steuer auf 940 zu heben."},    # wrong number …
        {"fehler": ["490, nicht 940"]},                                  # … the check finds it
        {"einfach": "Abgelehnt wurde, die Steuer auf 490 zu heben."},
        {"fehler": []},
    ]

    def fake(**kw):
        asked.append("\n".join(str(m["content"]) for m in kw["messages"]))
        return _Mitschnitt(answers[len(asked) - 1])(**kw)

    monkeypatch.setattr(simple_summary.llm, "chat_complete", fake)
    item = {**ABGELEHNT, "official_text": "Der Hebesatz steigt.", "template_text": "Begründung: " + LANG * 2}
    assert simple_summary.generate_one(item) == answers[3]["einfach"]
    assert "ABGELEHNT" in asked[0]
    assert "490, nicht 940" in asked[3]

    # A report is not a decision, and a cover sheet is no source.
    asked.clear()
    simple_summary.generate_one({**item, "outcome": "noted", "raw_result": None})
    assert "ZUR KENNTNIS GENOMMEN" in asked[0]
    asked.clear()
    assert simple_summary.generate_one({**item, "template_text": "Siehe Anlage."}) == "" and not asked


def test_every_outcome_has_a_line_label():
    """Ein Ergebnis ohne Etikett hieße im Prompt „unbekannt" — und ein
    abgelehntes stünde wieder ohne Ablehnung da."""
    from council import outcome_note

    for outcome in ("accepted", "noted", *outcome_note.NOT_ADOPTED):
        assert outcome in entities._ERGEBNIS_ZEILE


def test_daily_find_prompt_carries_outcome(monkeypatch):
    from council import fundstueck

    fake = _Mitschnitt({"story": "Der Rat lehnte ab."})
    monkeypatch.setattr(fundstueck.llm, "chat_complete", fake)
    fundstueck.write_story(ABGELEHNT)
    assert "rejected" in fake.prompt


@pytest.mark.parametrize("modul, funktion", [
    ("council.interest", "_batch_text"),
    ("council.impact", "_batch_text"),
    ("council.goals", "_render"),
    ("council.recaps", "_render_items"),
])
def test_rating_and_recap_prompts_carry_outcome(modul, funktion):
    baue = getattr(importlib.import_module(modul), funktion)
    assert "rejected" in baue([ABGELEHNT])


def test_district_prompt_carries_outcome():
    from council import viertel

    k = {**ABGELEHNT, "date": "2023-12-11", "kind": "decision", "locations": []}
    assert "Ergebnis: rejected" in viertel._candidate_text(k)


def test_quiz_context_carries_outcome():
    from council import quiz

    class _Store:
        def entity_detail(self, slug):
            return {"entity": {"name": "Grundsteuer"}, "decisions": [ABGELEHNT]}

    assert "[rejected]" in quiz.council_facts(_Store(), slug="grundsteuer")


# --------------------------------------------------------------------------- #
# Bestand: scripts/fix_outcome_summaries.py --nur themen
# --------------------------------------------------------------------------- #

def _store(tmp_path) -> CouncilStore:
    store = CouncilStore(tmp_path / "council.sqlite")
    store.save_session(CouncilSession(1, "Rat", "2023-12-11", "17:00", "PFL"))
    with store._conn:
        store._insert_decision(1, 0, "decision", None, "Ö 1", "Hebesatzung", LANG,
                               "rejected", None, None, None, [], None, None, "- abgelehnt -")
        store._insert_decision(1, 1, "decision", None, "Ö 2", "Radweg", LANG,
                               "accepted", None, None, None, [], None, None, "- einstimmig -")
    ids = {r["title"]: r["id"] for r in store._conn.execute("SELECT id, title FROM council_decisions")}
    store.save_entities([("grundsteuer", "Grundsteuer", "project", 1), ("radweg", "Radweg", "place", 1),
                         ("stadion", "Stadion", "project", 1)],
                        [("grundsteuer", ids["Hebesatzung"]), ("radweg", ids["Radweg"]),
                         ("stadion", ids["Hebesatzung"])])
    store.set_entity_descriptions([("grundsteuer", "Der Rat beschloss die Erhöhung."),
                                   ("radweg", "Ein Radweg."), ("stadion", "Ein Stadion.")])
    return store


def test_backfill_redescribes_entities_with_rejected_decisions(tmp_path, monkeypatch):
    import scripts.fix_outcome_summaries as fix

    store = _store(tmp_path)
    assert store.entity_decisions_brief("grundsteuer")[0]["outcome"] == "rejected"
    store.close()
    gesehen: list[str] = []

    def describe(name, kind, decisions):
        gesehen.append(name)
        assert decisions[0]["outcome"] == "rejected"
        # Scheitert einmal: dann geleert, damit der Wochenlauf neu beschreibt.
        return None if name == "Stadion" else f"{name}: Die Erhöhung wurde abgelehnt."

    monkeypatch.setattr(fix.entities, "describe", describe)

    bericht = fix.process(tmp_path / "council.sqlite", only="themen")
    assert bericht["themen_betroffen"] == 2 and gesehen == []   # Bericht ruft kein Modell

    stats = fix.process(tmp_path / "council.sqlite", write=True, only="themen")
    assert sorted(gesehen) == ["Grundsteuer", "Stadion"]          # der Radweg bleibt unberührt
    assert stats["themen_neu"] == 1 and stats["themen_geleert"] == 1
    store = CouncilStore(tmp_path / "council.sqlite")
    desc = dict(store._conn.execute("SELECT slug, description FROM council_entity_meta").fetchall())
    assert desc == {"grundsteuer": "Grundsteuer: Die Erhöhung wurde abgelehnt.",
                    "radweg": "Ein Radweg.", "stadion": None}
    assert [e["slug"] for e in store.entities_without_description()] == ["stadion"]
    store.close()


def test_backfill_picks_up_emptied_topic_sentences(tmp_path):
    """Ein geleerter Themen-Satz (Feld da, Satz nicht) kommt wieder mit —
    ihn füllt kein Wochenlauf. Am 01.10.2026 griff der erste Versuch ihn per
    SQL auf und warf ihn im Filter wieder hinaus (leerer Text „besteht“)."""
    import scripts.fix_outcome_summaries as fix

    store = _store(tmp_path)
    with store._conn:
        store._conn.execute("UPDATE council_decisions SET policy_field = 'finanzen', summary = NULL")
    betroffen = {r["title"] for r in fix._affected(store, "summary")}
    ohne_feld = {r["title"] for r in fix._affected(store, "simple_summary")}
    store.close()
    assert betroffen == {"Hebesatzung"}   # angenommener Radweg bleibt außen vor
    assert ohne_feld == set()             # „Einfach erklärt“ füllt der Wochenlauf


def test_item_arguments_prompt_carries_outcome(monkeypatch):
    """Argumente zum Tagesordnungspunkt (``council/arguments.py``): Bei einem
    abgelehnten Vorgang steht das Ergebnis im Kopf der Eingabe, und der Prompt
    verbietet, etwas als beschlossen darzustellen."""
    from council import arguments, outcome_note

    fake = _Mitschnitt({"issues": [], "further": {"pro": [], "contra": []}})
    monkeypatch.setattr(arguments.llm, "chat_complete", fake)
    beitrag = {"id": 1, "speaker": "A", "party": "SPD", "committee": "Rat", "date": "2023-12-11",
               "page": 1, "ksinr": 1, "text": "Zu hoch."}
    arguments.generate("Hebesatzung 2024", [beitrag, {**beitrag, "id": 2}], None,
                       outcome_note.note("rejected", "- einstimmig abgelehnt -"))
    assert "ERGEBNIS: ABGELEHNT" in fake.prompt
    assert "nichts als beschlossen" in fake.prompt


def test_classifier_sees_the_agenda_result_when_there_is_no_decision_text():
    """Aus der Tagesordnung abgeleitete Punkte haben keinen Beschlusstext; ohne Ergebnis
    machte die Klassifikation aus „zur Kenntnis genommen“ „wurde beschlossen“."""
    from council import topics

    zeile = topics._render_items([{"id": 7, "title": "Erweiterung des Alten Gymnasiums", "official_text": None,
                                   "outcome": "noted", "raw_result": "zur Kenntnis genommen", "committee": "Schulausschuss"}])
    assert "Ergebnis laut Tagesordnung: zur Kenntnis genommen" in zeile


def test_session_report_material_carries_every_outcome():
    """Der Bericht vom Abend (``council/session_highlight.py``) schreibt über
    Punkte, bevor es ein Protokoll gibt. Der Ausgang steht im Material als
    eigener Block, und der Prompt bindet jedes Ergebnis-Wort an ihn — sonst
    stünde ein abgelehnter Antrag als Beschluss in der Mail."""
    from council import session_highlight
    from kern import prompts

    head = session_highlight.material_head(
        "Rat", "2023-12-11", {"7": "Hebesatzung 2024", "8": "Radweg"},
        {"7": {"outcome": "rejected", "vote": "unanimous"}, "8": {"outcome": "accepted"}}, [], [])
    assert "7 | abgelehnt · einstimmig" in head and "8 | angenommen" in head
    prompt = prompts.render("session_highlight_system", max_entries=30, per_item=3)
    assert "steht NUR im Block ERGEBNISSE" in prompt and "schreib ihn nie als Beschluss" in prompt
    # Und der Code hält es fest, falls das Modell es trotzdem tut.
    assert session_highlight._outcome_problem("Der Rat beschloss die Hebesatzung.", {"outcome": "rejected"})
