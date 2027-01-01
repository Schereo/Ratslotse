"""Änderungsanträge lesen (council/motions.py) — ohne Netz, Modell gemockt."""
from __future__ import annotations

from council import motions

GO = ("Inhalt\n§ 24\nEinberufung und Ladung\n§ 25\nÖffentlichkeit\n\n"
      "§ 24\nEinberufung und Ladung\n \n(1)\nDer Verwaltungsausschuss wird nach Bedarf einberufen.\n \n"
      "(2) \nDie Ladungsfrist beträgt zwei Tage. In dringenden Fällen kann sie auf sechs Stunden\n"
      "abgekürzt werden.\n \n(3) \nDie Tagesordnung stellt die Oberbürgermeisterin auf.\n \n§ 25\nÖffentlichkeit\n(1)\nText")
VOLT = ("Volt-Fraktion\nÄnderungsantrag zur konstituierenden Ratssitzung\n"
        "§ 24 Absatz 2 der Geschäftsordnung für den Rat wird wie folgt neu gefasst:\n(2)\n"
        "Die Ladungsfrist beträgt eine Woche. In dringenden Fällen kann sie auf sechs\nStunden abgekürzt werden.\n"
        "Begründung\nDie bisherige Frist von zwei Tagen erschwert die Vorbereitung.")


def test_paragrafenanker_findet_den_absatz_hinter_dem_inhaltsverzeichnis():
    assert motions.paragraph_refs("§ 24 Absatz 2 und § 18 (4) sowie § 18 Abs. 4") == [("24", "2"), ("18", "4")]
    t = motions.paragraph_text(GO, "24", "2")
    assert t.startswith("Die Ladungsfrist beträgt zwei Tage") and "Tagesordnung" not in t


def test_wortdiff_zeigt_nur_die_aenderung():
    alt = motions.paragraph_text(GO, "24", "2")
    neu = motions.neufassung(VOLT, "Die Ladungsfrist beträgt eine Woche.")
    assert neu.startswith("Die Ladungsfrist beträgt eine Woche") and "Begründung" not in neu
    assert [d for d in motions.word_diff(alt, neu) if d[0] != "="] == [["-", "zwei Tage."], ["+", "eine Woche."]]


def _zurueck(diff: list[list[str]]) -> tuple[str, str]:
    """Aus einem Diff beide Texte zurückbauen — er darf kein Wort verlieren."""
    return (" ".join(t for op, t in diff if op in "=-"), " ".join(t for op, t in diff if op in "=+"))


def test_wortdiff_geglaettet_macht_aus_konfetti_ganze_saetze():
    # Beschluss 8277: Der Rat hat den Satz neu gefasst. Allerweltswörter an
    # derselben Stelle („Wirtschaftsplan", „des Eigenbetriebes", „wird") ließen
    # den Diff in 15 Stücke zerfallen.
    vor = "Dem Wirtschaftsplan 2026 des Eigenbetriebes „Bäderbetrieb der Stadt Oldenburg (Oldb)“ (BBO) wird in der als Anlage beigefügten Fassung zugestimmt."
    nach = "Der Wirtschaftsplan des Eigenbetriebes Bäder der Stadt Oldenburg für das Haushaltsjahr 2026 wird im Erfolgsplan mit Erträgen von 16.741.410 Euro beschlossen."
    roh = motions.word_diff(vor, nach)
    glatt = motions.word_diff(vor, nach, min_equal=4)
    assert len(roh) > 8
    assert glatt == [["-", vor], ["+", nach]]
    assert _zurueck(roh) == _zurueck(glatt) == (vor, nach)


def test_wortdiff_geglaettet_laesst_lange_gleiche_strecken_und_die_raender_stehen():
    vor = "Der Rat stimmt dem Neubau des Stadions zum Pauschalpreis zu."
    nach = vor + " Der Vertrag wird auflösend bedingt geschlossen."
    # Eine reine Ergänzung bleibt eine Ergänzung …
    assert motions.word_diff(vor, nach, min_equal=4) == [["=", vor], ["+", "Der Vertrag wird auflösend bedingt geschlossen."]]
    # … und eine kurze gleiche Strecke am ANFANG oder ENDE ist keine Insel.
    kurz = motions.word_diff("Die Frist beträgt zwei Tage.", "Die Frist beträgt eine Woche.", min_equal=4)
    assert kurz == [["=", "Die Frist beträgt"], ["-", "zwei Tage."], ["+", "eine Woche."]]
    # Ohne Glätten (Änderungsanträge) bleibt alles, wie es war.
    assert motions.word_diff("a b c", "a x c") == [["=", "a"], ["-", "b"], ["+", "x"], ["=", "c"]]


def test_fassungsbezug():
    assert motions.base_reference("Änderungsantrag für die Beschlussvorlage 26/0351/1 zur Studie", "26/0714") == "26/0351/1"
    assert motions.base_reference("Antrag zu TOP 9 der Vorlage 26/0792", "26/0792") is None
    # A cited paper is no base: the FDP motion of 14.12.2026 mentions an accident report.
    assert motions.base_reference("Laut Bericht (Vorlage 26/0602) gab es dort keine Unfälle.", "26/0950") is None
    # The decision it adds to is one, even from another year (CDU, 08.10.2026).
    assert motions.base_reference("Der Ratsbeschluss von 2016 (Vorlage 16/0667) wird wie folgt ergänzt: …", "26/0813") == "16/0667"
    # Another version of the item's own template is one.
    assert motions.base_reference("Der Punkt 2 der Vorlage 26/0351/1 wird gestrichen.", "26/0351/2") == "26/0351/1"


def test_applicants_are_the_senders_not_whoever_the_motion_mentions():
    body = "Die Kreuzung ist übersichtlich. " * 30
    fdp = f"FDP-Fraktion im Rat der Stadt Oldenburg\n{body}Der Antrag der Fraktion Bündnis 90/Die Grünen. {body}"
    assert motions.applicants("Änderungsantrag abknickende Vorfahrt", fdp) == ["FDP"]
    # The group is the sender; its letterhead lists the members with their party.
    group = "Gruppe Zukunft Oldenburg\nHolger Muster (Piraten)\n" + body
    assert motions.applicants("Antrag DaZ", group) == ["Zukunft Oldenburg"]
    assert motions.applicants("Antrag der Gruppe Zukunft für Oldenburg", "") == ["Zukunft Oldenburg"]
    # „für Oldenburg" is the city, and the answered motion is not the sender's.
    assert motions.applicants("Antrag Einführung einer App für Oldenburg", fdp) == ["FDP"]
    assert motions.applicants("Antrag der Gruppe Für Oldenburg", "") == ["Für Oldenburg"]
    assert motions.applicants("Änderungsantrag zum Änderungsantrag der Fraktion Die Linke zum AAA (Grüne)", "") == ["Grüne"]
    # An advisory member moves alone, whoever the letter mentions.
    letter = f"Prof. Dr. Muster\n{body}Die Grünen haben 2025 einen Wettbewerb für Oldenburg angeregt."
    title = "Entsiegelung (Beratendes Mitglied Herr Prof. Dr. Muster vom 27.08.2026) - Beschlussantrag"
    assert motions.applicants("Antrag Entsiegelung", letter, title) == []
    # A joint motion names its senders below the letterhead of the one who typed it.
    joint = "SPD-Fraktion\nGemeinsamer Antrag\n" + body + "Für die Fraktion Die Linke. " + body
    assert motions.applicants("Antrag Winterquartier", joint) == ["SPD", "Die Linke"]


def test_other_documents_name_a_sender_only_on_its_own_paper():
    body = "Die Kreuzung ist übersichtlich. " * 12 + "Die CDU sieht das anders als die SPD. " + "Danke. " * 80
    # A request: letterhead or signature. The BUND asks too and mentions a party.
    group = "Gruppe Zukunft Oldenburg im Rat der Stadt Oldenburg\nHolger Muster (Piraten)\n" + body
    assert motions.inquirers("Anfrage Stadion Kosten", group) == ["Zukunft Oldenburg"]
    assert motions.inquirers("Anfrage", body + "Mit freundlichen Grüßen\nSprecher der Grünen Ratsfraktion") == ["Grüne"]
    assert motions.inquirers("BUND Anfrage", "BUND Kreisgruppe\n" + body + "Mit freundlichen Grüßen\nBUND") == []
    # Everything else: label or letterhead, never a list of members or a letter to the factions.
    assert motions.sender("Aktualisierung Sanierungsplan", "R a t s f r a k t i o n\nBÜNDNIS 90/DIE GRÜNEN\n" + body) == ["Grüne"]
    assert motions.sender("Besetzung Ausschuss", "Fraktion/Gruppe\n1 Muster Bündnis 90/Die Grünen\n2 Muster SPD") == []
    assert motions.sender("Antwort", "Stadt Oldenburg (Oldb)\nDer Oberbürgermeister\nFDP-Fraktion\n" + body) == []
    assert motions.sender("Wohnungsbauförderungsprogramm für Oldenburg 2025", body) == []


def test_wording_has_every_point_and_stops_at_the_reasoning():
    text = ("SPD-Fraktion\nBeschlussantrag für die Sitzung am 21.12.2026\nBeschlussvorschlag:\n"
            "1. Die Verwaltung legt eine Kosten-\naufstellung vor.\n2.\nDer Rat entscheidet danach.\n"
            "Begründung:\nDie Zahlen sind alt.")
    assert motions.wording(text) == "1. Die Verwaltung legt eine Kostenaufstellung vor.\n2. Der Rat entscheidet danach."
    # Without the line that ends it, the reasoning would read as part of the request.
    assert motions.wording(text.replace("Begründung:\n", "")) is None
    assert motions.wording("Die SPD beantragt einen Bericht.\nBegründung:\nDarum.") is None
    # The Symbol font's bullet is a point; a letterhead in the cut spoils it.
    assert motions.wording("Beschlussvorschlag:\nZu prüfen ist\n\uf0b7 der Bedarf\n\uf0b7 die Miete\nBegründung:") \
        == "Zu prüfen ist\n• der Bedarf\n• die Miete"
    assert motions.wording("Beschlussvorschlag:\n1. Es wird geprüft.\nAn den Oberbürgermeister\nBegründung:") is None
    # Stored texts have the page number „-2-" glued to the letterhead's line.
    glued = "Büro FDP-Fraktion\nBeschlussvorschlag:\n1. Es wird geprüft.\n-2Büro FDP-Fraktion\n2. Es wird berichtet.\nBegründung:"
    assert motions.wording(glued) == "1. Es wird geprüft.\n2. Es wird berichtet."


def _material():
    motion = {"document_id": 315834, "label": "Antrag Volt", "text": VOLT, "pages": None}
    statutes = [{"document_id": 315818, "label": "Anlage Geschäftsordnung", "text": GO, "pages": None}]
    return motion, statutes


def test_pruefung_haelt_belegtes_und_wirft_erfundenes(monkeypatch):
    motion, statutes = _material()
    _, quellen, anchor = motions.build_input(motion, None, statutes)
    payload = {"target": "§ 24 Abs. 2 GO", "pattern": "rewrite",
               "after": {"text": "x", "quote": "Die Ladungsfrist beträgt eine Woche. In dringenden Fällen kann sie auf sechs",
                         "source": "A1"},
               "meaning": "Die Ladungsfrist steigt von zwei Tagen auf eine Woche.",
               "reason": {"text": "Die Frist erschwere die Vorbereitung.",
                          "quote": "Die bisherige Frist von zwei Tagen erschwert die Vorbereitung", "source": "A1"},
               "before": {"text": "erfunden", "quote": "Die Ladungsfrist beträgt drei Tage und mehr", "source": "A2"}}
    out = motions.verify(payload, quellen, anchor, motion, None)
    assert out["applicants"] == ["Volt"]
    assert out["before"]["quote"].startswith("Die Ladungsfrist beträgt zwei Tage")   # der Code, nicht das Modell
    assert out["meaning"] and "Woche" in out["meaning"]["text"]                       # Zahlen aus alt UND neu
    assert [d for d in out["diff"] if d[0] != "="] == [["-", "zwei Tage."], ["+", "eine Woche."]]


def test_alt_gleich_neu_ist_kein_paar():
    motion = {"document_id": 1, "label": "Änderungsantrag Grüne FDP",
              "text": "In §1 Absatz 1 wird jeweils „18. Lebensjahr“ durch „21. Lebensjahr“ ersetzt. Begründung: …", "pages": None}
    _, quellen, anchor = motions.build_input(motion, None, [])
    q = "In §1 Absatz 1 wird jeweils „18. Lebensjahr“ durch „21. Lebensjahr“ ersetzt."
    out = motions.verify({"pattern": "replace", "before": {"quote": q, "source": "A1"}, "after": {"quote": q, "source": "A1"}},
                         quellen, anchor, motion, None)
    assert out["before"] is None and out["after"] is not None


def test_zuordnung_nur_eindeutig():
    subs = [{"id": 1, "title": "Änderungsantrag der Fraktion Bündnis 90/Die Grünen: soziales Deutschlandticket", "factions": []},
            {"id": 2, "title": "Geschäftsordnungsantrag der CDU-Fraktion: Vertagung", "factions": ["CDU"]}]
    assert motions.match_subvote({"applicants": ["Grüne"], "label": "Änderungsantrag VBN"}, subs) == 1
    assert motions.match_subvote({"applicants": ["CDU"], "label": "Änderungsantrag CDU"}, subs) is None
    zwei = [{"id": 3, "title": "Änderungsantrag der SPD-Fraktion: Zuschuss Ratsvorsitz", "factions": ["SPD"]},
            {"id": 4, "title": "Änderungsantrag der SPD-Fraktion: Sitzungsgeld", "factions": ["SPD"]}]
    assert motions.match_subvote({"applicants": ["SPD"], "label": "Antrag SPD"}, zwei) is None


def test_zuordnung_ohne_verfahrensantraege_und_einzelpersonen():
    """Fehlzuordnungen vom 13.11.2026 (eval/run_zuordnung.py): Vertagungsanträge
    hingen an Hauptanträgen, und bei „Änderungsantrag von Ratsherr …" galten die
    Fraktionen, die abgestimmt hatten, als Antragsteller."""
    vertagung = {"id": 1, "title": "Antrag auf Vertagung, gestellt von Ratsfrau Unruh", "factions": ["CDU"]}
    assert motions.match_subvote({"applicants": ["CDU"], "label": "Antrag CDU"}, [vertagung]) is None
    einzeln = {"id": 2, "title": "Änderungsantrag von Ratsherr Baak (Anlage 1)", "factions": ["CDU", "SPD"]}
    assert motions.match_subvote({"applicants": ["CDU"], "label": "Antrag CDU Controlling"}, [einzeln]) is None
    fraktion = {"id": 3, "title": "Änderungsantrag der SPD-Fraktion", "factions": ["SPD"]}
    assert motions.match_subvote({"applicants": ["SPD"], "label": "zu TOP 5 Änderungsantrag SPD-Fraktion"},
                                 [vertagung, fraktion]) == 3
