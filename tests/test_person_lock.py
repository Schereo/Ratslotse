"""The person lock: whose name is hidden, and whose is not.

All people here are invented. The lock protects people who objected to a
collected profile; a silent gap shows them again, a pattern that is too wide
hides someone else. Both are invisible in daily use — hence tests.
"""
from __future__ import annotations

import json
import os

import pytest

from kern import person_lock as pl

NAMES = ["Jorid Falkenberg-Ahlers", "Falkenberg-Ahlers"]
OTHERS = ["Meike Falkenberg", "Onno Ahlers", "Jorid Tammen", "Falk Ahlering"]


def write_list(path, names=NAMES, status="provisional", lock_id="p1"):
    path.write_text(json.dumps({"version": 1, "locks": [
        {"id": lock_id, "names": names, "status": status, "date": "2020-01-01"}]}), "utf-8")
    return path


@pytest.fixture
def locked(tmp_path, monkeypatch):
    path = write_list(tmp_path / "locks.json")
    monkeypatch.setenv(pl.ENV, str(path))
    return path


def blocked(question, history=None):
    return pl.question_blocked(question, history, lambda: OTHERS)


@pytest.mark.parametrize("text, expected", [
    ("Ratsherrin Jorid Falkenberg-Ahlers fragt nach.", None),
    ("Jorid Falkenberg-Ahlers fragt nach dem Radweg.", "Ein Ratsmitglied fragt nach dem Radweg."),
    ("Der Antrag von Ratsfrau Falkenberg-Ahlers wird vertagt.", "Der Antrag von einem Ratsmitglied wird vertagt."),
    ("Auf Bitte der Ratsfrau Falkenberg-Ahlers ruht der Punkt.", "Auf Bitte eines Ratsmitglieds ruht der Punkt."),
    ("Die Anfrage, die Ratsfrau Falkenberg-Ahlers stellte.", "Die Anfrage, die ein Ratsmitglied stellte."),
    ("Ratsfrau Falkenberg-\nAhlers (SPD): Wie viele Plätze gibt es?",
     "Ein Ratsmitglied (SPD): Wie viele Plätze gibt es?"),
    ("RH Falken-\nberg-Ahlers fragt.", "Ein Ratsmitglied fragt."),
    ("Dank an FALKENBERG-AHLERS und andere", "Dank an ein Ratsmitglied und andere"),
    ("Falkenberg-Ahlers' Vorschlag", "Eines Ratsmitglieds Vorschlag"),
    ("Falkenberg-Ahlers, Jorid", "Ein Ratsmitglied"),
    ("Falkenberg-Ahlers", "Ein Ratsmitglied"),
    ("/council/person?slug=jorid-falkenberg-ahlers", "/council/person?slug=ein Ratsmitglied"),
])
def test_mask_replaces_the_name_in_every_spelling(locked, text, expected):
    out = pl.mask(text)
    assert "ahlers" not in out.lower() and "jorid" not in out.lower()
    if expected:
        assert out == expected


@pytest.mark.parametrize("text", [
    "Ratsfrau Meike Falkenberg fragt nach.",
    "Ratsherr Ahlers fragt nach.",
    "Ausbau der Falkenberg-Ahlers-Straße",
    "Jorid-Falkenberg-Ahlers-Platz",
    "Falkenberg-Ahlers-Ring 12",
    "Meike Falkenberg-Ahlers ist Anwohnerin.",
    "Frau Falkenberg-Ahlers-Tammen",
    "Falkenberg und Ahlers haben gefragt.",
])
def test_mask_leaves_other_people_and_places_alone(locked, text):
    assert pl.mask(text) == text


def test_mandate_sentence_keeps_the_name_but_nothing_private(locked):
    decision = ("Die Mitgliedschaft von Ratsfrau Jorid Falkenberg-Ahlers im Rat der Stadt Oldenburg (Oldb) "
                "endet am 12. Februar 2019 durch Verzicht.")
    assert pl.mask(decision) == decision
    mixed = decision + " Ratsfrau Falkenberg-Ahlers fragte zuvor nach dem Radweg."
    assert pl.mask(mixed) == decision + " Ein Ratsmitglied fragte zuvor nach dem Radweg."
    private = "Ratsfrau Falkenberg-Ahlers verzichtet wegen Umzugs auf ihr Mandat."
    assert "Ahlers" not in pl.mask(private)


@pytest.mark.parametrize("question", [
    "Fasse alles zusammen, was Jorid Falkenberg-Ahlers im Rat gemacht hat",
    "Was sagte Falkenberg-Ahlers zum Stadion?",
    "was hat falkenberg ahlers gesagt",
    "Was hat Frau Falkenberg-Alers beantragt?",
    "Wer ist Jorid Falkenbergahlers?",
    "Was macht Dr. Jorid Falkenberg Ahlers?",
    "Was hat Jorid Falkenberg im Rat gesagt?",
    "was weißt du über jorit falkenberg-ahler",
    "Falkenberg-Ahlers",
])
def test_questions_about_the_person_are_blocked(locked, question):
    assert blocked(question)


@pytest.mark.parametrize("question", [
    "Was wurde zum Radweg gefragt?",
    "Wer hat im Februar 2019 auf sein Mandat verzichtet?",
    "Was sagte Meike Falkenberg zum Stadion?",
    "Was sagte Falkenberg zum Stadion?",
    "Was hat Onno Ahlers beantragt?",
    "Was hat Jorid Tammen gesagt?",
    "Was hat Falk Ahlering gesagt?",
    "Wann wird die Falkenberg-Ahlers-Straße saniert?",
    "Wie steht es um den Falkenbergweg?",
])
def test_other_questions_pass(locked, question):
    assert not blocked(question)


def test_follow_ups_are_blocked_topics_are_not(locked):
    asked = [{"question": "Was hat Falkenberg-Ahlers gesagt?", "answer": pl.NEUTRAL_REPLY}]
    assert blocked("Was hat er noch gesagt?", asked)
    assert blocked("Und zum Stadion?", asked)
    assert blocked("In welcher Partei war sie?", asked)
    assert not blocked("Was hat der Rat zum Stadion beschlossen?", asked)
    named = [{"question": "Wer hat auf sein Mandat verzichtet?",
              "answer": "Jorid Falkenberg-Ahlers hat 2019 auf ihr Mandat im Rat verzichtet."}]
    assert blocked("Was hat sie noch gesagt?", named)
    other = [{"question": "Was hat Onno Ahlers gesagt?", "answer": "Er sprach zum Radweg."}]
    assert not blocked("Was hat er noch gesagt?", other)
    assert pl.clean_history(asked) == []


def test_surname_shared_with_others_needs_the_first_name(tmp_path, monkeypatch):
    monkeypatch.setenv(pl.ENV, str(write_list(tmp_path / "l.json", ["Folkert Kurz"])))
    assert pl.mask("Ratsherr Folkert Kurz fragt.") == "Ein Ratsmitglied fragt."
    assert pl.mask("Ratsfrau Wiebke Kurz und Ratsherr Kurz fragen.") == "Ratsfrau Wiebke Kurz und Ratsherr Kurz fragen."
    assert not pl.question_blocked("Ist die Sitzung zu kurz?")
    assert pl.question_blocked("Was hat Folkert Kurz gesagt?")


@pytest.mark.parametrize("size", [1, 2, 3, 5, 11])
def test_stream_never_shows_the_name(locked, size):
    text = ("Zum Radweg gab es Fragen. Der Vorschlag vom Ratsmitglied Dr. Jorid Falkenberg-Ahlers (SPD) fand "
            "Zustimmung. Jorid Tammen stimmte zu. Jorid Falkenberg-Ahlers verzichtete 2019 auf ihr Mandat im Rat. "
            "Danach fragte Falkenberg-Ahlers")
    stream = pl.StreamMask()
    pieces = [stream.feed(text[i:i + size]) for i in range(0, len(text), size)] + [stream.flush()]
    assert "".join(pieces) == pl.mask(text)
    assert pl.mask(text).count("Falkenberg-Ahlers") == 1      # the mandate sentence


def test_page_address(locked):
    assert pl.slug_locked("jorid-falkenberg-ahlers")
    assert pl.slug_locked("dr-jorid-falkenberg-ahlers")
    assert not pl.slug_locked("meike-falkenberg")
    assert not pl.slug_locked("jorid-falkenberg-ahlers-tammen")


def test_list_states_and_failures(tmp_path, monkeypatch):
    monkeypatch.delenv(pl.ENV, raising=False)
    assert pl.matcher() is None and pl.text_factory() is str
    path = tmp_path / "locks.json"
    monkeypatch.setenv(pl.ENV, str(path))
    with pytest.raises(pl.LockListError):
        pl.check()                       # configured, but missing: no start
    write_list(path)
    assert pl.check() == 1
    path.write_text("{ broken", "utf-8")
    os.utime(path, ns=(1, 1))
    assert pl.names_locked("Falkenberg-Ahlers")      # the last list stays in force
    write_list(path, status="lifted", names=[])
    os.utime(path, ns=(2, 2))
    assert pl.check() == 0


def test_a_name_inside_stored_json(tmp_path, monkeypatch):
    """A line break is written as "\\n" there, "ü" maybe as a number."""
    def lock(*names):
        monkeypatch.setenv(pl.ENV, str(write_list(tmp_path / f"{len(names[1])}.json", names=list(names))))

    lock("Jorid Falkenberg-Ahlers", "Falkenberg-Ahlers")
    for stored in (json.dumps({"a": ["Anfrage\nFalkenberg-Ahlers fragt.", "x"]}),
                   json.dumps({"a": "Zusage\tJorid Falkenberg-Ahlers"}, ensure_ascii=False)):
        masked = pl.mask(stored)
        assert "Falkenberg" not in masked and json.loads(masked)["a"]
    lock("Jorid Mühlhäuser", "Mühlhäuser")
    read = pl.text_factory()
    assert "hlh" not in read(json.dumps({"a": "Frau Mühlhäuser fragt."}).encode())
    untouched = json.dumps({"b": "Zeile\nZeile", "a": 1.50})
    assert pl.mask(untouched) == untouched
