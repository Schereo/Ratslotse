"""The reading-value judge turns a model's observation into grades.

Two things can break silently here: the grades drift when someone moves a
dial in ``grade`` (every later run then compares against a different scale),
and a judge answer in an unexpected shape crashes a paid run halfway.
"""
from __future__ import annotations

from eval import lesewert


def test_observation_becomes_the_written_down_grades():
    observation = {
        "fragetyp": "punkt",
        "antwort_zuerst": {"grund": "nennt 539 %", "urteil": "konkret"},
        "abschnitte": [{"titel": "Einstieg", "beitrag": "antwort"}, {"titel": "Reform", "beitrag": "kontext"},
                       {"titel": "Debatte", "beitrag": "beiwerk"}, {"titel": "Presse", "beitrag": "beiwerk"}],
        "absicherungen": ["Die Unterlagen belegen weder", "Das ist kein Nachweis", "geht daraus nicht hervor"],
        "form": {"kernaussage_oben": True, "hauptinhalt": "einzelangabe", "hauptinhalt_passt": False,
                 "textbloecke": 2, "leere_form": 0},
    }
    grades = lesewert.grade(observation, words=200)
    assert grades == {
        "answer_first": 5.0,
        "selection": 2.0,   # half the sections are padding: over 0, 20 and 40 %
        "clarity": 3.0,     # three hedges: over one and two
        "length": 3.0,      # 200 words on a 150-word budget: over 1.0 and 1.25
        "form": 3.0,        # 1 + answer on top (1) + two text blocks (0.5) + no empty form (0.5)
    }
    assert round(lesewert.reading_value(grades), 4) == 0.55


def test_what_the_judge_did_not_confirm_earns_nothing():
    """Words where a count or a yes belongs do not crash and do not count as "none found"."""
    observation = {"fragetyp": None, "antwort_zuerst": {}, "abschnitte": [], "absicherungen": [],
                   "form": {"textbloecke": "viele", "hauptinhalt_passt": "ja"}}
    grades = lesewert.grade(observation, words=900)
    assert grades["form"] == 1.0
    assert grades["answer_first"] == 1.0
    assert grades["length"] == 1.0   # unknown kind of question: the 300-word budget, three times over


def test_a_judge_tie_is_not_agreement():
    texts = [
        {"id": "a", "hand": 4.0, "judge": 3.0}, {"id": "a", "hand": 3.0, "judge": 3.0},   # judge cannot tell
        {"id": "b", "hand": 5.0, "judge": 4.0}, {"id": "b", "hand": 3.0, "judge": 2.0},   # same order
        {"id": "c", "hand": 4.0, "judge": 4.5}, {"id": "c", "hand": 4.0, "judge": 2.0},   # hand undecided
    ]
    assert lesewert.pair_agreement(texts, "hand", "judge") == (1, 2)
