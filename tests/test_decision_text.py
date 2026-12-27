"""The wording of a decision comes from the minutes (``council/decision_text.py``).

A silent regression here would show a wrong text as the official one, or a
private address on a public page."""

from council import decision_text

MINUTES = """zu 7
Benutzungsordnung für Sporthallen
Vorlage: 24/0461

Frau Beispiel erläutert die Vorlage.

Beschluss:

Die Benutzungsordnung für die Sporthallen der Stadt Oldenburg wird in der
anliegenden Fassung beschlossen. Sie gilt für alle Schul- und Vereins-
sporthallen sowie den Rad-
und Fußweg am Gelände und umfasst:

\uf0b7 die Vergabe der Hallen-
zeiten
\uf0b7 die Entgelte.

Seite: 7/36

Die Verwaltung berichtet nach einem Jahr
über die Erfahrungen.

- mehrheitlich bei drei Gegenstimmen -

zu 7.1
Bestellung einer Schiedsperson
Vorlage: 24/0462

Beschluss:
Frau Erika Muster, Musterweg 5, 26121 Oldenburg, wird für fünf Jahre als
Schiedsperson für den Bezirk Nord bestellt.

- einstimmig -

zu 8
Bericht zur Straßenreinigung

Der Bericht wird zur Kenntnis genommen.
"""
SHORT = "Die Benutzungsordnung für die Sporthallen wird beschlossen. Die Verwaltung berichtet über die Erfahrungen."
FULL = (
    "Die Benutzungsordnung für die Sporthallen der Stadt Oldenburg wird in der anliegenden Fassung beschlossen. "
    "Sie gilt für alle Schul- und Vereinssporthallen sowie den Rad- und Fußweg am Gelände und umfasst:\n"
    "• die Vergabe der Hallenzeiten\n"
    "• die Entgelte.\nDie Verwaltung berichtet nach einem Jahr über die Erfahrungen.")


def test_the_text_of_the_minutes_replaces_the_shortened_one():
    text = decision_text.from_minutes(MINUTES, "Ö 7", SHORT)
    assert text == FULL
    # Page footer, vote and the next item stay out, and the result counts as verbatim.
    verbatim = decision_text.verbatim_check(MINUTES)
    assert verbatim(text) and not verbatim(SHORT)


def test_a_private_address_is_not_taken_over():
    stored = "Erika Muster wird für fünf Jahre als Schiedsperson für den Bezirk Nord bestellt."
    assert decision_text.from_minutes(MINUTES, "7.1", stored) is None


def test_no_text_rather_than_a_wrong_one():
    # No "Beschluss:" in the item, another item's decision, and a block that
    # runs into the discussion.
    assert decision_text.from_minutes(MINUTES, "8", "Der Bericht zur Straßenreinigung wird zur Kenntnis genommen.") is None
    assert decision_text.from_minutes(MINUTES, "7", "Der Haushaltsplan für das Theater wird festgesetzt.") is None
    spoken = MINUTES.replace("- mehrheitlich bei drei Gegenstimmen -", "Ratsherr Beispiel fragt nach den Kosten.")
    assert decision_text.from_minutes(spoken, "7", SHORT) is None


def test_exact_keeps_what_already_is_the_wording():
    rows = [{"item_number": "7", "official_text": FULL.replace("\n", " ")}, {"item_number": "7", "official_text": SHORT},
            {"item_number": "8", "official_text": None}]
    assert [r["official_text"] for r in decision_text.exact(rows, MINUTES)] == [FULL.replace("\n", " "), FULL, None]
