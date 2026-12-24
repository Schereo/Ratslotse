"""The evening report in the wording for Instagram: what the code checks.

The wording looks for the good side of a decision. That is exactly where a
friendly sentence turns into a wrong one, and it stands under the name of the
project on a public account. The models are stubbed; these are the checks no
model is asked for (``council/session_instagram.py``). What the models really
write is read by hand (``docs-site/…/sitzungen.md``, "Fassung für Instagram").
"""
from __future__ import annotations

import pytest

from council import session_instagram as si

SOURCE = "Die Parkgebühr würde dann je viertel Stunde betragen:\nbisher\nzukünftig\nZone 1\n0,70 EUR\n0,80 EUR"
MAIL = "In allen 3 Parkzonen steigen die Gebühren um 5 Cent je Viertelstunde."
GOOD = ("Parken: 5 statt 10 Cent mehr", "Die Gebühren steigen um 5 Cent. Vorgeschlagen waren 10 Cent mehr.")


def _entry(**over) -> dict:
    return {"item_number": "12.1", "label": "Parkgebühren", "text": MAIL, "template_number": "26/1", "source": SOURCE,
            "result": {"item_number": "12.1", "outcome": "accepted", "vote": "majority", "no_votes": 15,
                       "abstentions": 3}, **over}


@pytest.mark.parametrize(("label", "text", "problem"), [
    (*GOOD, None),
    ("Parken: 5 statt 20 Cent mehr", GOOD[1], "20"),                                   # no such proposal
    ("Parken bleibt bezahlbar", "Es gelten 5 Cent je Viertelstunde.", "etwas steigt"),  # the rise is gone
    (GOOD[0], "Der Rat hat die Erhöhung abgelehnt.", "anderes Ergebnis"),
    (GOOD[0], "Endlich: Die Gebühren steigen um 5 Cent.", "wertet"),
])
def test_what_the_code_holds_an_entry_to(label, text, problem):
    found = si._entry_problem(_entry(), label, text)
    assert found is None if problem is None else problem in (found or "")


def _stub(monkeypatch, texts: list[tuple[str, str]], evidence: str, headline: str = "Parken: Rat wählt 5 Cent") -> list:
    """``texts``: what the model writes, one per try. The checker passes
    everything, proven by ``evidence``. Returns the objections of each try."""
    seen: list[list[str]] = []

    def write(_, objections):
        label, text = texts[min(len(seen), len(texts) - 1)]
        seen.append(objections)
        return {"ueberschrift": headline, "punkte": [{"nr": 1, "stichwort": label, "text": text}]}

    ok = {"urteil": "ok", "hinweis": "", "aussagen": [{"aussage": "x", "urteil": "belegt", "beleg": evidence}]}
    monkeypatch.setattr(si, "write", write)
    monkeypatch.setattr(si, "check", lambda *_: {"punkte": [{"nr": 1, **ok}], "ueberschrift": ok})
    return seen


def test_a_text_that_fails_twice_leaves_the_text_of_the_mail(monkeypatch):
    seen = _stub(monkeypatch, [("Parken bleibt bezahlbar", "Es gelten 5 Cent.")], MAIL)
    out = si.build({"headline": "Parken wird teurer", "entries": [_entry()]})
    assert out["chosen"] == [None] and out["headline"] == "Parken: Rat wählt 5 Cent"
    assert len(seen) == si.ATTEMPTS and "etwas steigt" in seen[1][0]


def test_evidence_that_is_not_in_the_material_proves_nothing(monkeypatch):
    data = {"headline": "Parken wird teurer", "entries": [_entry()]}
    _stub(monkeypatch, [GOOD], "Die Verwaltung schlug zehn Cent mehr vor.")
    assert si.build(data)["chosen"] == [None]
    _stub(monkeypatch, [GOOD], "0,70 EUR 0,80 EUR")
    assert si.build(data)["chosen"] == [{"label": GOOD[0], "text": GOOD[1]}]
