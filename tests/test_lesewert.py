"""The reading-value judge turns a model's observation into grades.

Three things can break silently here: the grades drift when someone moves a
dial in ``grade`` (every later run then compares against a different scale),
a judge answer in an unexpected shape crashes a paid run halfway, and an
answer that says nothing scores like a good one — short, tidy and unhedged
is exactly what an optimisation loop would find first.
"""
from __future__ import annotations

from eval import lesewert


def test_observation_becomes_the_written_down_grades():
    observation = {
        "antwort_zuerst": {"grund": "nennt 539 %", "urteil": "konkret"},
        "abschnitte": [{"titel": "Einstieg", "beitrag": "antwort"}, {"titel": "Reform", "beitrag": "kontext"},
                       {"titel": "Debatte", "beitrag": "beiwerk"}, {"titel": "Presse", "beitrag": "beiwerk"}],
        "absicherungen": ["Die Unterlagen belegen weder", "Das ist kein Nachweis", "geht daraus nicht hervor"],
        "form": {"kernaussage_oben": True, "hauptinhalt": "einzelangabe", "hauptinhalt_passt": False,
                 "textbloecke": 2, "leere_form": 0},
    }
    grades = lesewert.grade(observation, words=400)
    assert grades == {
        "answer_first": 5.0,
        "selection": 2.0,   # half the sections are padding: over 0, 20 and 40 %
        "clarity": 3.0,     # three hedges: over one and two
        "length": 3.0,      # 400 words: over 250 and 350
        "form": 3.0,        # 1 + answer on top (1) + two text blocks (0.5) + no empty form (0.5)
    }
    assert round(lesewert.reading_value(grades), 4) == 0.55


def test_what_the_judge_did_not_confirm_earns_nothing():
    """Words where a count or a yes belongs do not crash and do not count as "none found"."""
    observation = {"antwort_zuerst": {}, "abschnitte": [], "absicherungen": [],
                   "form": {"textbloecke": "viele", "hauptinhalt_passt": "ja"}}
    grades = lesewert.grade(observation, words=900)
    assert grades["form"] == 1.0
    assert grades["answer_first"] == 1.0
    assert grades["length"] == 1.0


def test_an_answer_that_does_not_answer_cannot_score():
    """Nothing padded, nothing hedged, eight words, a tidy single sentence: 0.8 without the cap."""
    nothing = {
        "antwort_zuerst": {"grund": "sagt nur, dass nichts vorliegt", "urteil": "fehlanzeige"},
        "abschnitte": [{"titel": "Einstieg", "beitrag": "antwort"}], "absicherungen": [],
        "form": {"kernaussage_oben": True, "hauptinhalt_passt": True, "textbloecke": 0, "leere_form": 0},
    }
    grades = lesewert.grade(nothing, words=8)
    assert lesewert.no_answer(grades)
    assert lesewert.reading_value(grades) == 0.25

    answered = lesewert.grade({**nothing, "antwort_zuerst": {"urteil": "konkret"}}, words=8)
    assert lesewert.reading_value(answered) == 1.0
    assert lesewert.reading_value(answered, broken=True) == 0.25   # the text stops in mid-sentence


def test_only_prose_can_break_off():
    assert lesewert.cut_off("Der Rat hat am 13. April den Plan beschlossen. Die Verwaltung")
    assert lesewert.cut_off("")
    assert not lesewert.cut_off("Der Rat hat den Plan beschlossen. [20886]")
    assert not lesewert.cut_off("## Verlauf\n- **11.09.2024** — Sportausschuss: vertagt, einstimmig")
    assert not lesewert.cut_off("| 2024 | 4,4 Mio. € | 4,5 Mio. € |")


def test_a_judge_tie_is_not_agreement():
    texts = [
        {"id": "a", "hand": 4.0, "judge": 0.50}, {"id": "a", "hand": 3.0, "judge": 0.50},   # judge cannot tell
        {"id": "b", "hand": 5.0, "judge": 0.80}, {"id": "b", "hand": 3.0, "judge": 0.40},   # same order
        {"id": "c", "hand": 4.0, "judge": 0.90}, {"id": "c", "hand": 4.0, "judge": 0.20},   # hand undecided
        {"id": "d", "hand": 4.0, "judge": 0.62}, {"id": "d", "hand": 3.5, "judge": 0.58},   # same order, within the judge's noise
    ]
    assert lesewert.pair_agreement(texts, "hand", "judge") == (2, 3)
    assert lesewert.pair_agreement(texts, "hand", "judge", margin=0.05) == (1, 3)
    assert lesewert.pair_agreement(texts, "hand", "judge", margin=0.05, clear=1.0) == (1, 2)


def test_writers_are_compared_over_their_common_questions():
    """Two writers in one run: the mean decides, and a mean difference inside
    the judge's own noise is not agreement."""
    def text(system: str, case: int, rating: float, value: float) -> dict[str, object]:
        return {"set": "lauf", "system": system, "writer": system, "id": f"f{case}",
                "rating": rating, "reading_value": value}

    better = [text("a", i, 4.0, 0.8) for i in range(5)]
    worse = [text("b", i, 3.0, 0.6) for i in range(5)]
    level = [text("c", i, 3.0, 0.79) for i in range(5)]
    assert lesewert.writer_order(better + worse, "rating", "reading_value") == (1, 1)
    assert lesewert.writer_order(better + level, "rating", "reading_value") == (0, 1)
    # Same writer twice (before and after a follow-up search) is no writer comparison.
    again = [{**t, "system": "a2"} for t in worse]
    assert lesewert.writer_order(better + [{**t, "writer": "a"} for t in again], "rating", "reading_value") == (0, 0)


def test_the_overall_impression_counts_half_and_cannot_lift_the_cap():
    good: dict[str, float] = dict.fromkeys(lesewert.CRITERIA, 5.0)
    assert lesewert.reading_value(good) == 1.0
    assert lesewert.reading_value(good, impression=6) == 0.8
    # "Nothing documented" is honest, and the impression likes honest.
    empty = {**good, "answer_first": 1.0}
    assert lesewert.reading_value(empty, impression=9) == lesewert.NO_ANSWER_CAP
    assert lesewert.reading_value(good, broken=True, impression=9) == lesewert.NO_ANSWER_CAP
