"""The wording of the minutes for a speech (``council/minutes_passages.py``).

A parser on the text layer of a PDF: a wrong cut puts one speaker's words
under another speaker's name on a public page, and nothing else reports it.
"""
from council import minutes_passages as mp

MINUTES = """\
zu 5
Einwohnerfragestunde

Ratsherr Vorher spricht zu einem anderen Punkt.

zu 6.1
Neubau der Musterhalle
- Beschluss
Vorlage: 26/0001

Ratsvorsitzender Leiter berichtet, dass die Redezeit sieben Minuten betrage.

Oberbürgermeister Meier führt aus, dass die Halle lange geplant sei. Zwischenzeit-
lich habe der Verein

Seite: 10/34

den Aufstieg geschafft. Die Weser-Ems-
Halle bleibe daneben bestehen, als Sport- 
und Kulturstätte.

Ratsfrau Dr. Schulze-Wessel lehnt den Beschluss ab.

Sie verweist außerdem auf den Sanierungsstau.

Erste Stadträtin Dr. Berger stellt den Sachverhalt klar.

Oberbürgermeister Meier erklärt, dass der Verein Miete zahle.

Der Änderungsantrag der A-Fraktion wird angenommen.

- mehrheitlich bei zwei Gegenstimmen -

Beschluss:

Ratsherr Nachher wird im Beschlusstext genannt und ist kein Redner.

zu 6.2
Bürgschaft

Ratsherr Anders spricht zum nächsten Punkt.
"""


def test_passages_are_cut_per_speaker_and_assigned_in_order():
    found = mp.passages(mp.point_section(MINUTES, "6.1"))
    assert [" ".join(p.split()[:3]) for p in found] == [
        "Ratsvorsitzender Leiter berichtet,",
        "Oberbürgermeister Meier führt",
        "Ratsfrau Dr. Schulze-Wessel",
        "Erste Stadträtin Dr.",
        "Oberbürgermeister Meier erklärt,",
    ]
    # The page break and the divided words are healed; a real hyphen stays.
    assert found[1] == (
        "Oberbürgermeister Meier führt aus, dass die Halle lange geplant sei. "
        "Zwischenzeitlich habe der Verein den Aufstieg geschafft. Die Weser-Ems-Halle "
        "bleibe daneben bestehen, als Sport- und Kulturstätte.")
    # A second paragraph of the same speaker belongs to the passage.
    assert found[2].endswith("ab.\n\nSie verweist außerdem auf den Sanierungsstau.")

    # Stored speeches: the chair is not among them, Meier speaks twice.
    assigned = mp.assign(["Meier", "Dr. Schulze-Wessel", "Dr. Berger", "Meier", "Fremd"], found)
    assert assigned[0] is found[1]
    assert assigned[1] is found[2]
    assert assigned[2] is found[3]
    assert assigned[3] is found[4]
    assert assigned[4] is None
    assert mp.office(found[3], "Dr. Berger") == "Erste Stadträtin"


def test_nothing_from_neighbouring_points_or_the_result():
    text = " ".join(mp.passages(mp.point_section(MINUTES, "6.1")))
    assert "Vorher" not in text and "Anders" not in text and "Nachher" not in text
    assert "wird angenommen" not in text
    assert mp.point_section(MINUTES, "9") == ""


def test_an_unnamed_administration_paragraph_is_a_passage_of_its_own():
    # The stored minutes name staff only as "Die Verwaltung": its paragraph
    # must not hang under the council member who spoke before — and must not
    # go to the member it names in its opening words.
    section = (
        "Ratsherr Erster hebt hervor, dass der Verkauf nötig sei.\n\n"
        "Die Verwaltung habe das stets bestätigt, so der Ratsherr.\n\n"
        "Die Verwaltung schließt sich den Ausführungen von Ratsherrn Erster an.\n\n"
        "Ergänzend führt er aus, dass ein Plan kein Vertragsteil sein dürfe.\n\n"
        "Ratsfrau Zweite widerspricht.\n\n"
        "Ratsherr Erster bleibt dabei.\n"
    )
    erster = ("Ratsherr Erster hebt hervor, dass der Verkauf nötig sei.\n\n"
              "Die Verwaltung habe das stets bestätigt, so der Ratsherr.")
    verwaltung = ("Die Verwaltung schließt sich den Ausführungen von Ratsherrn Erster an.\n\n"
                  "Ergänzend führt er aus, dass ein Plan kein Vertragsteil sein dürfe.")
    found = mp.passages(section)
    assert found == [erster, verwaltung, "Ratsfrau Zweite widerspricht.", "Ratsherr Erster bleibt dabei."]
    assert mp.assign(["Erster", mp.ADMINISTRATION, "Zweite", "Erster"], found) == found
    # Without a stored speech of the administration its passage goes to nobody.
    assert mp.assign(["Erster", "Erster"], found) == [erster, "Ratsherr Erster bleibt dabei."]


def test_the_page_of_a_passage_is_the_mark_above_it():
    raw = (
        "Ratsherr Erster eröffnet die Sitzung des Rates.\n\n"
        "Seite: 2/3\n"
        "Ratsfrau Zweite widerspricht dem Antrag der Fraktion\nund begründet das.\n\n"
        "Seite: 3/3\n"
        "Die Verwaltung schließt sich den Ausführungen an.\n"
    )
    assert mp.page_of(raw, "Ratsherr Erster eröffnet die Sitzung des Rates.") == 1
    assert mp.page_of(raw, "Ratsfrau Zweite widerspricht dem Antrag der Fraktion und begründet das.") == 2
    assert mp.page_of(raw, "Die Verwaltung schließt sich den Ausführungen an.") == 3
    assert mp.page_of(raw, "Ratsherr Dritter steht nicht im Protokoll.") is None
