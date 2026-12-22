"""Focused offline tests for live claim-check guards and page-offset lookup."""
from __future__ import annotations

from types import SimpleNamespace

import pytest

from council import claim_check, item_brief


def _sample_brief() -> dict:
    text = (
        "Wirtschaftsplan 2027\n"
        "Die Investitionen belaufen sich auf 2.412.000 € im Jahr 2027.\n"
        "Der Gebührensatz steigt um 4,5 Prozent.\n"
        "Die Grundgebühr beträgt 75,00 €."
    )
    return {
        "ksinr": 4712,
        "item_number": "Ö 8.1",
        "number": "8.1",
        "title": "Wirtschaftsplan 2027",
        "documents": [
            {
                "document_id": 316035,
                "label": "Anlage 1 Wirtschaftsplan",
                "scope": "item",
                "url": "https://example.org/getfile.php?id=316035",
                "text": text,
                "page_offsets": [0, 21, 83],
            }
        ],
    }


def test_apply_guards_rejects_differs_when_quote_missing_from_document():
    brief = _sample_brief()
    claim = {
        "quote": "Das kostet drei Millionen Euro.",
        "statement": "Die Investitionen betragen 3.000.000 Euro.",
        "kind": "amount",
    }
    answer = {
        "verdict": "differs",
        "document_id": 316035,
        "quote": "Dieser Satz steht so gar nicht in der Unterlage: 2.412.000 €.",
        "note": "Laut Anlage sind es 2.412.000 €.",
    }
    out = claim_check.apply_guards(claim, answer, brief)
    assert out["verdict"] == "not_found"
    assert out["guard"] == "quote"
    assert out["source"] is None


def test_differs_becomes_a_note_when_rounded_numbers_agree():
    brief = _sample_brief()
    claim = {
        "quote": "Es geht um rund 2,4 Millionen Euro.",
        "statement": "Die Investitionen betragen rund 2,4 Millionen Euro.",
        "kind": "amount",
    }
    answer = {
        "verdict": "differs",
        "document_id": 316035,
        "quote": "Die Investitionen belaufen sich auf 2.412.000 € im Jahr 2027.",
        "note": "In der Anlage stehen 2.412.000 €.",
    }
    out = claim_check.apply_guards(claim, answer, brief)
    assert (out["verdict"], out["guard"]) == ("partly", "numbers_agree")
    assert out["source"]["document_id"] == 316035


def test_apply_guards_passes_real_differs_with_source_and_page():
    brief = _sample_brief()
    claim = {
        "quote": "Wir investieren fünf Millionen Euro.",
        "statement": "Die Investitionen betragen 5.000.000 Euro.",
        "kind": "amount",
    }
    answer = {
        "verdict": "differs",
        "document_id": 316035,
        "quote": "Die Investitionen belaufen sich auf 2.412.000 € im Jahr 2027.",
        "note": "In der Anlage stehen 2.412.000 € für 2027.",
    }
    out = claim_check.apply_guards(claim, answer, brief)
    assert out["verdict"] == "differs"
    assert out["guard"] is None
    assert out["source"] == {
        "document_id": 316035,
        "label": "Anlage 1 Wirtschaftsplan",
        "scope": "item",
        "url": "https://example.org/getfile.php?id=316035",
        "page": 2,
        "quote": "Die Investitionen belaufen sich auf 2.412.000 € im Jahr 2027.",
    }


def test_apply_guards_rejects_matches_when_statement_number_missing_from_quote():
    brief = _sample_brief()
    claim = {
        "quote": "Der Gebührensatz steigt um 9 Prozent.",
        "statement": "Der Gebührensatz steigt um 9 Prozent.",
        "kind": "share",
    }
    answer = {
        "verdict": "matches",
        "document_id": 316035,
        "quote": "Der Gebührensatz steigt um 4,5 Prozent.",
        "note": "In der Anlage stehen 4,5 Prozent.",
    }
    out = claim_check.apply_guards(claim, answer, brief)
    assert out["verdict"] == "not_found"
    assert out["guard"] == "numbers_missing"
    assert out["source"] is None


def test_apply_guards_partly_requires_at_least_one_matching_number():
    brief = _sample_brief()
    claim_ok = {
        "quote": "Die Grundgebühr steigt in zwei Jahren von 50 auf 75 Euro.",
        "statement": "Die Grundgebühr steigt in zwei Jahren von 50 auf 75 Euro.",
        "kind": "amount",
    }
    answer = {
        "verdict": "partly",
        "document_id": 316035,
        "quote": "Die Grundgebühr beträgt 75,00 €.",
        "note": "Belegt sind 75,00 € für 2027; der frühere Wert von 50 € steht nicht in den Unterlagen.",
    }
    passed = claim_check.apply_guards(claim_ok, answer, brief)
    assert passed["verdict"] == "partly"
    assert passed["guard"] is None
    assert passed["source"]["page"] == 3

    claim_miss = {
        "quote": "Die Grundgebühr steigt von 40 auf 60 Euro.",
        "statement": "Die Grundgebühr steigt von 40 auf 60 Euro.",
        "kind": "amount",
    }
    rejected = claim_check.apply_guards(claim_miss, answer, brief)
    assert rejected["verdict"] == "not_found"
    assert rejected["guard"] == "numbers_missing"
    assert rejected["source"] is None
    assert rejected["raw"] == answer


def test_apply_guards_drops_unfound_fragment_when_found_fragment_carries_number():
    brief = _sample_brief()
    claim = {
        "quote": "Die Investitionen belaufen sich auf 2,4 Millionen Euro.",
        "statement": "Die Investitionen belaufen sich auf 2,4 Millionen Euro.",
        "kind": "amount",
    }
    answer = {
        "verdict": "matches",
        "document_id": 316035,
        "quotes": [
            "Die Investitionen belaufen sich auf 2.412.000 €",
            "dieser zweite Abschnitt existiert nirgends im Dokument",
        ],
        "note": "In der Anlage stehen 2.412.000 €.",
    }
    out = claim_check.apply_guards(claim, answer, brief)
    assert out["verdict"] == "matches"
    assert out["guard"] is None
    assert out["dropped_quotes"] == 1
    assert out["raw"] == answer
    assert out["source"]["page"] == 2
    assert out["source"]["quote"] == "Die Investitionen belaufen sich auf 2.412.000 €"

    ok_answer = {
        "verdict": "matches",
        "document_id": 316035,
        "quotes": [
            "Wirtschaftsplan 2027",
            "2.412.000 € im Jahr 2027",
        ],
        "note": "In der Anlage stehen 2.412.000 €.",
    }
    ok = claim_check.apply_guards(claim, ok_answer, brief)
    assert ok["verdict"] == "matches"
    assert ok["guard"] is None
    assert ok["dropped_quotes"] == 0
    assert ok["raw"] is None
    assert ok["source"]["page"] == 1
    assert ok["source"]["quote"] == "Wirtschaftsplan 2027 … 2.412.000 € im Jahr 2027"


def test_apply_guards_rejects_when_dropped_fragment_carried_the_missing_number():
    doc_text = "3. \n60 Liter \n100,20 €, \n4. \n80 Liter \n133,60 €\n"
    brief = {
        "ksinr": 4712,
        "item_number": "Ö 8.2",
        "number": "8.2",
        "title": "Tarifsatzung 2027",
        "documents": [
            {
                "document_id": 316187,
                "label": "V26-0723 Anlage 1 Tarifsatzung 2027",
                "scope": "item",
                "url": "https://example.org/getfile.php?id=316187",
                "text": doc_text,
                "page_offsets": [0],
            }
        ],
    }
    claim = {
        "quote": "60-Liter-Tonne 100,20 Euro statt 80,40 Euro",
        "statement": "Die 60-Liter-Tonne kostet 100,20 Euro statt 80,40 Euro.",
        "kind": "amount",
    }
    answer = {
        "verdict": "matches",
        "document_id": 316187,
        "quotes": [
            "60 Liter \n100,20 €",
            "60 Liter \n80,40 €",
        ],
        "note": "Die 60-Liter-Tonne kostet 100,20 € statt 80,40 €.",
    }
    out = claim_check.apply_guards(claim, answer, brief)
    assert out["verdict"] == "not_found"
    assert out["guard"] == "numbers_missing"
    assert out["dropped_quotes"] == 1
    assert out["source"] is None
    assert out["raw"] == answer


def test_apply_guards_table_cell_matching_and_number_boundaries():
    doc_text = (
        "| 60 Liter | 100,20 € | - € | 80,40 € | 19,80 € |\n"
        "AS\tGrundgebühr\t20,97%\t75,00 €\t62,00 €\t50,00 €\t50,00 €\t50,00 €\n"
        "| 80 Liter | 133,60 € | - € | 180,40 € | 10,00 € |\n"
    )
    brief = {
        "ksinr": 4712,
        "item_number": "Ö 8.2",
        "number": "8.2",
        "title": "Gebührenbedarfsberechnungen 2027",
        "documents": [
            {
                "document_id": 316027,
                "label": "V26-0722 Anlagen 1-4 Gebührenbedarfsberechnungen 2027",
                "scope": "referenced",
                "url": "https://example.org/getfile.php?id=316027",
                "text": doc_text,
                "page_offsets": [0],
            }
        ],
    }

    # 1. Skipped cell in pipe table row: matches via cell match with both numbers.
    claim_bin = {
        "quote": "100,20 Euro aus statt 80,40 Euro",
        "statement": "Die 60-Liter-Tonne kostet 100,20 Euro statt 80,40 Euro.",
        "kind": "amount",
    }
    ans_bin = {
        "verdict": "matches",
        "document_id": 316027,
        "quotes": ["| 60 Liter | 100,20 € | 80,40 € | 19,80 € |"],
        "note": "Die 60-Liter-Tonne steigt von 80,40 € auf 100,20 €.",
    }
    res_bin = claim_check.apply_guards(claim_bin, ans_bin, brief)
    assert res_bin["verdict"] == "matches"
    assert res_bin["guard"] is None
    assert res_bin["dropped_quotes"] == 0

    # 2. Tab-separated row with picked cells joined by pipes.
    claim_base = {
        "quote": "Grundgebühr von 50 auf 75 Euro",
        "statement": "Die Grundgebühr steigt von 50 auf 75 Euro.",
        "kind": "amount",
    }
    ans_base = {
        "verdict": "matches",
        "document_id": 316027,
        "quotes": [
            "Grundgebühr | 62,00 € | 50,00 € | 50,00 € | 50,00 €",
            "Grundgebühr | 20,97% | 75,00 € | 62,00 €",
        ],
        "note": "Die Grundgebühr steigt von 50,00 € (2025) über 62,00 € auf 75,00 € (2027).",
    }
    res_base = claim_check.apply_guards(claim_base, ans_base, brief)
    assert res_base["verdict"] == "matches"
    assert res_base["guard"] is None
    assert res_base["dropped_quotes"] == 0

    # 3. Token boundary: `80,40 €` must NOT match inside `180,40 €`.
    claim_boundary = {
        "quote": "80-Liter-Tonne kostet 80,40 Euro",
        "statement": "Die 80-Liter-Tonne kostete 80,40 Euro.",
        "kind": "amount",
    }
    ans_boundary = {
        "verdict": "matches",
        "document_id": 316027,
        "quotes": ["| 80 Liter | 133,60 € | 80,40 € |"],
        "note": "In der Tabelle stehen 80,40 €.",
    }
    res_boundary = claim_check.apply_guards(claim_boundary, ans_boundary, brief)
    assert res_boundary["verdict"] == "not_found"
    assert res_boundary["guard"] == "quote"
    assert res_boundary["dropped_quotes"] == 1


def test_apply_guards_splits_ellipsis_and_matches_tab_separated_table():
    doc_text = (
        "\tGebührenvorschläge 2027\n"
        "KTR\tBezeichnung Gebühr\tVeränderung in % (ggü. Vorjahr)\tVorschlag 2027\t2026\t2016\n"
        "AS\tSperrmüllkarte\t0,00%\t25,00 €\t25,00 €\t25,00 €\n"
    )
    brief = {
        "ksinr": 4712,
        "item_number": "Ö 8.2",
        "number": "8.2",
        "title": "Tarifsatzung 2027",
        "documents": [
            {
                "document_id": 316027,
                "label": "V26-0722 Anlagen 1-4 Gebührenbedarfsberechnungen 2027",
                "scope": "referenced",
                "url": "https://example.org/getfile.php?id=316027",
                "text": doc_text,
                "page_offsets": [0],
            }
        ],
    }
    claim = {
        "quote": "25 Euro an und das seit über zehn Jahren",
        "statement": "Die Sperrmüllkarte kostet 25 Euro.",
        "kind": "amount",
    }
    answer = {
        "verdict": "matches",
        "document_id": 316027,
        "quotes": [
            "Gebührenvorschläge 2027 ... Vorschlag 2027 ... 2016",
            "AS Sperrmüllkarte 0,00% 25,00 € 25,00 € …",
        ],
        "note": "In der Gebührenübersicht stehen 25,00 € für die Sperrmüllkarte.",
    }
    out = claim_check.apply_guards(claim, answer, brief)
    assert out["verdict"] == "matches"
    assert out["guard"] is None
    assert out["raw"] is None
    assert out["source"]["page"] == 1
    assert out["source"]["quote"] == (
        "Gebührenvorschläge 2027 … Vorschlag 2027 … AS Sperrmüllkarte 0,00% 25,00 € 25,00 €"
    )


@pytest.mark.parametrize(
    ("statement", "quote_text", "expected"),
    [
        (
            "Die 60-Liter-Tonne kostet 100,20 Euro statt 80,40 Euro.",
            "| 60 Liter | 100,20 € | - € | 80,40 € | 19,80 € |",
            True,
        ),
        (
            "Das Kompostwerk kostet 30 bis 38 Millionen Euro.",
            "Umbau Kompostwerk: 32.811.840 €",
            True,
        ),
        (
            "Das Kompostwerk kostet zwischen 30 und 38 Millionen Euro.",
            "Umbau Kompostwerk: 32.811.840 €",
            True,
        ),
        ("Es geht um über 3,5 Millionen Euro.", "Kosten: 3.600.000 €", True),
        ("Es geht um über 3,5 Millionen Euro.", "Kosten: 36.000.000 €", False),
        ("Es sind fast 400.000.", "Gesamtzahl: 390.000", True),
        ("Es sind fast 400.000.", "Gesamtzahl: 410.000", False),
    ],
)
def test_numbers_confirmed_ranges_and_bounds(statement: str, quote_text: str, expected: bool):
    assert claim_check.numbers_confirmed(statement, quote_text) is expected


@pytest.mark.parametrize(
    ("offsets", "pos", "expected"),
    [
        (None, 0, None),
        ([], 0, None),
        ([0, 100, 250], -1, None),
        ([0, 100, 250], 0, 1),
        ([0, 100, 250], 99, 1),
        ([0, 100, 250], 100, 2),
        ([0, 100, 250], 249, 2),
        ([0, 100, 250], 250, 3),
        ([0, 100, 250], 999, 3),
        ([6, 348, 2700], 0, 1),
        ([6, 348, 2700], 347, 1),
        ([6, 348, 2700], 348, 2),
    ],
)
def test_page_of_boundaries(offsets: list[int] | None, pos: int, expected: int | None):
    assert item_brief.page_of(offsets, pos) == expected


def test_table_header_above_pipe_tab_and_prose():
    pipe_doc = (
        "Litergebühr für 400 - 1100 l Behälter\n\n"
        "| Größe in Liter | Litergebühr 2027 | 2026 | Differenz |\n"
        "| :--- | :--- | :--- | :--- |\n"
        "| | 14 täglich | wö. f. Restabfall | 14 täglich | Litergebühr |\n"
        "| 35 Liter | 58,45 € | - € | 46,90 € | 11,55 € |\n"
        "| 60 Liter | 100,20 € | - € | 80,40 € | 19,80 € |\n"
    )
    pos_60 = pipe_doc.index("| 60 Liter |")
    assert claim_check.table_header_above(pipe_doc, pos_60) == (
        "| Größe in Liter | Litergebühr 2027 | 2026 | Differenz |\n"
        "| | 14 täglich | wö. f. Restabfall | 14 täglich | Litergebühr |"
    )

    tab_doc = (
        "Übersicht Entwicklung der Gebühren\n\n"
        "\tGebührenvorschläge 2027\n"
        "KTR\tBezeichnung Gebühr\tVeränderung in % (ggü. Vorjahr)\tVorschlag 2027\t2026\t2025\n"
        "AB\tGebühr je Mg\t19,38%\t180,52 €\t151,21 €\t139,70 €\n"
        "AS\tGrundgebühr\t20,97%\t75,00 €\t62,00 €\t50,00 €\n"
    )
    pos_grund = tab_doc.index("AS\tGrundgebühr")
    assert claim_check.table_header_above(tab_doc, pos_grund) == (
        "Gebührenvorschläge 2027\n"
        "KTR\tBezeichnung Gebühr\tVeränderung in % (ggü. Vorjahr)\tVorschlag 2027\t2026\t2025"
    )

    prose_doc = "Für das Jahr 2027 werden Gesamterträge in Höhe von circa 30,0 Mio. Euro erwartet.\n"
    assert claim_check.table_header_above(prose_doc, 10) == ""


def test_parse_confirm_answer_requires_all_four_booleans():
    all_true = {
        "grund": "Beide nennen die 60-Liter-Tonne für 2027 mit unterschiedlichen Werten.",
        "satz_vollstaendig": True,
        "gleicher_gegenstand": True,
        "gleicher_bezug": True,
        "werte_verschieden": True,
    }
    ok, info = claim_check._parse_confirm_answer(all_true)
    assert ok is True
    assert info["grund"].startswith("Beide nennen")
    assert all(info[f] is True for f in claim_check.CONFIRM_FIELDS)

    one_false = {**all_true, "gleicher_bezug": False}
    ok2, info2 = claim_check._parse_confirm_answer(one_false)
    assert ok2 is False
    assert info2["gleicher_bezug"] is False

    missing_field = {k: v for k, v in all_true.items() if k != "werte_verschieden"}
    ok3, info3 = claim_check._parse_confirm_answer(missing_field)
    assert ok3 is False
    assert info3["werte_verschieden"] is None


def test_cent_amounts_match_euro_in_number_guards():
    doc_text = (
        "Variante 2: Eine Erhöhung um 0,10 € führt zu Mehreinnahmen von rund 55.000 € pro Jahr.\n"
        "Variante 1: Erhöhung um 0,25 € (+5,4 %) ab dem Schuljahr 2027/28.\n"
    )
    brief = {
        "ksinr": 4715,
        "item_number": "Ö 7.1",
        "number": "7.1",
        "title": "Mittagsverpflegung",
        "documents": [
            {
                "document_id": 99001,
                "label": "Vorlage 26/0900",
                "scope": "item",
                "url": "https://example.org/doc/99001",
                "text": doc_text,
                "page_offsets": [0],
            }
        ],
    }

    # Real case 1: 10 Cent + 55.000 Euro vs 0,10 € + 55.000 €
    claim1 = {
        "quote": "um 10 Cent bringt rund 55.000 Euro pro Jahr",
        "statement": "Eine Erhöhung um 10 Cent bringt rund 55.000 Euro pro Jahr.",
        "kind": "amount",
    }
    ans1 = {
        "verdict": "matches",
        "document_id": 99001,
        "quotes": ["Eine Erhöhung um 0,10 € führt zu Mehreinnahmen von rund 55.000 € pro Jahr."],
        "note": "In der Vorlage stehen 0,10 € und rund 55.000 € pro Jahr.",
    }
    res1 = claim_check.apply_guards(claim1, ans1, brief)
    assert res1["verdict"] == "matches"
    assert res1["guard"] is None

    # Real case 2: 25 Cent oder 5,4 Prozent vs 0,25 € (+5,4 %)
    claim2 = {
        "quote": "25 Cent oder 5,4 Prozent",
        "statement": "Variante 1 bedeutet eine Erhöhung um 25 Cent oder 5,4 Prozent.",
        "kind": "amount",
    }
    ans2 = {
        "verdict": "matches",
        "document_id": 99001,
        "quotes": ["Variante 1: Erhöhung um 0,25 € (+5,4 %) ab dem Schuljahr 2027/28."],
        "note": "Variante 1 sieht 0,25 € (+5,4 %) vor.",
    }
    res2 = claim_check.apply_guards(claim2, ans2, brief)
    assert res2["verdict"] == "matches"
    assert res2["guard"] is None

    # Saying `differs` when 10 Cent actually agrees with 0,10 € is no correction.
    ans_agree = {
        "verdict": "differs",
        "document_id": 99001,
        "quotes": ["Eine Erhöhung um 0,10 € führt zu Mehreinnahmen von rund 55.000 € pro Jahr."],
        "note": "Stimmt eigentlich überein.",
    }
    res_agree = claim_check.apply_guards(claim1, ans_agree, brief)
    assert (res_agree["verdict"], res_agree["guard"]) == ("partly", "numbers_agree")


@pytest.mark.parametrize(("statement", "kind", "said", "quote", "expected"), [
    # Real cases of 02.11., 30.11. and 21.12.2026.
    ("Die Entschädigung beträgt 30 Euro pro Sitzung.", "amount", "differs",
     "ein Sitzungsgeld nach § 2 Abs. 6 in Höhe von 35,00 Euro pro Sitzung", ("differs", None)),
    ("Es gab sieben beratende Mitglieder.", "count", "differs",
     "höchstens 6 beratende Mitglieder entsprachen § 71 Abs. 7 NKomVG", ("partly", "legal_limit")),
    ("Das Gesetz erlaubt sieben beratende Mitglieder.", "count", "differs",
     "höchstens 6 beratende Mitglieder entsprachen § 71 Abs. 7 NKomVG", ("differs", None)),
    ("Die Vertretung ist Sina Behrens.", "other", "differs",
     "Stellvertreterin: Sina Berends", ("partly", "no_figure")),
    ("Beschlossen wurde das am 27. November 2025.", "date", "differs",
     "Betriebsausschuss 27. November 2025", ("partly", "numbers_agree")),
    ("Die genannten Zahlen von über 700 Obdachlosen waren völlig überzogen.", "count", "differs",
     "die Zahl der obdachlosen Menschen wird auf etwa 100 Personen geschätzt", ("partly", "speaker_disputes")),
    ("Der Preis steigt um 10 Cent.", "amount", "matches",
     "bisher 0,70 Euro, künftig 0,80 Euro", ("matches", None)),
    ("Ein Verein trägt 19 Prozent der Kosten.", "share", "matches",
     "Eigenanteil 1,00 Euro bei einem Entgelt von 21,40 Euro", ("not_found", "numbers_missing")),
])
def test_only_a_wrong_figure_is_a_correction(statement, kind, said, quote, expected):
    brief = {"documents": [{"document_id": 1, "scope": "item", "text": quote}]}
    out = claim_check.apply_guards(
        {"statement": statement, "kind": kind},
        {"verdict": said, "document_id": 1, "quotes": [quote], "note": "x"}, brief)
    assert (out["verdict"], out["guard"]) == expected


def test_matches_with_a_note_that_denies_it_is_not_found():
    text = "Die Vorlage regelt die Zahl der beratenden Mitglieder."
    out = claim_check.apply_guards(
        {"statement": "Beratende Mitglieder wurden zurückgezogen.", "kind": "other"},
        {"verdict": "matches", "document_id": 1, "quotes": [text],
         "note": "Die Vorlage sagt aber nicht, dass Mitglieder zurückgezogen wurden."},
        {"documents": [{"document_id": 1, "scope": "item", "text": text}]})
    assert (out["verdict"], out["guard"]) == ("not_found", "note_denies")


def test_a_quote_counts_for_the_document_it_really_stands_in():
    """The checker quotes word for word but names the neighbouring document."""
    row = "Gebühr je Meter Quadratwurzel\t4,46%\t4,22 €\t4,04 €"
    documents = [
        {"document_id": 1, "scope": "item", "text": "Beschlussvorschlag: Die Satzung wird beschlossen."},
        {"document_id": 2, "scope": "predecessor", "text": f"Übersicht 2026\n{row}"},
        {"document_id": 3, "scope": "referenced", "text": f"Übersicht 2027\n{row}"},
    ]
    claim = {"statement": "Die Straßenreinigung steigt um 9 Prozent.", "kind": "share"}
    answer = {"verdict": "differs", "document_id": 1, "quotes": [row], "note": ""}
    assert claim_check.apply_guards(claim, answer, {"documents": documents})["source"]["document_id"] == 3
    # Last year's line is another year's fact: it must not step in.
    without = claim_check.apply_guards(claim, answer, {"documents": documents[:2]})
    assert (without["verdict"], without["guard"]) == ("not_found", "quote")


def test_differs_needs_the_majority_and_an_outage_is_visible(monkeypatch):
    """No correction without a second opinion — and no silent loss of all of them."""
    brief = _sample_brief()
    claim = {"quote": "x", "statement": "Die Grundgebühr beträgt 85 Euro.", "kind": "amount"}
    verdict = '{"verdict":"differs","document_id":316035,"quotes":["Die Grundgebühr beträgt 75,00 €."],"note":"75 Euro."}'
    yes = '{"grund":"","satz_vollstaendig":true,"gleicher_gegenstand":true,"gleicher_bezug":true,"werte_verschieden":true}'
    no = yes.replace('"gleicher_bezug":true', '"gleicher_bezug":false')

    def run(votes: list[str | None]) -> dict:
        left = list(votes)

        def fake(*, _feature: str, **_: object) -> SimpleNamespace:
            content = verdict if _feature == "live_claim_check" else left.pop()
            if content is None:
                raise TimeoutError("provider down")
            return SimpleNamespace(choices=[SimpleNamespace(message=SimpleNamespace(content=content))])

        monkeypatch.setattr(claim_check.llm, "chat_complete", fake)
        return claim_check.check(claim, brief)

    assert run([yes, yes, no])["verdict"] == "differs"
    assert run([yes, no, no])["guard"] == "not_same_fact"
    assert run([yes, None, None])["verdict"] == "partly"
    assert run([None, None, None])["guard"] == "confirm_failed"


def test_a_quote_is_found_across_a_divided_word_and_a_page_break():
    """The stadium costs of 21.12.2026: the passage was there, the PDF had broken it up,
    and the most quoted figure of the evening counted as "nothing found"."""
    text = ("Unter der Prämisse einer Ratsentscheidung Ende Februar 2027 \n \nSeite 5 von 6 \n \n"
            "summieren sich die nicht mehr abwendbaren, ver-\ntraglich gebundenen Kosten auf rund 18,96 Millionen Euro.")
    brief = {"documents": [{"document_id": 1, "label": "Stellungnahme", "scope": "sibling", "text": text}]}
    claim = {"statement": "Die gebundenen Kosten betragen 18,96 Millionen Euro.", "kind": "amount"}
    whole = ("Unter der Prämisse einer Ratsentscheidung Ende Februar 2027 summieren sich die nicht mehr "
             "abwendbaren, vertraglich gebundenen Kosten auf rund 18,96 Millionen Euro.")

    def verdict(quote: str) -> str:
        return claim_check.apply_guards(claim, {"verdict": "matches", "document_id": 1, "quotes": [quote], "note": ""},
                                        brief)["verdict"]

    assert verdict(whole) == "matches"
    # Another figure or an invented first half is still no quote.
    assert verdict(whole.replace("18,96", "8,96")) == "not_found"
    assert verdict(whole.replace("Ratsentscheidung", "Kündigung")) == "not_found"


def test_the_transcript_does_not_confirm_itself():
    brief = {"documents": [{"document_id": 1, "label": "Einwohnerfrage", "scope": "item",
                            "text": "Einwohnerfrage für den Rat am 21.12.2026"}]}
    answer = {"verdict": "matches", "document_id": 1, "quotes": ["Einwohnerfrage für den Rat am 21.12.2026"],
              "note": "Im Transkript wird das gesagt; die Unterlagen enthalten dazu keine wörtliche Bestätigung."}
    got = claim_check.apply_guards({"statement": "Jemand hat heute Geburtstag.", "kind": "other"}, answer, brief)
    assert (got["verdict"], got["guard"]) == ("not_found", "note_denies")


def test_the_question_hour_takes_the_documents_of_the_items_asked_about():
    items = [
        {"item_number": "Ö 5", "title": "Einwohnerfragestunde"},
        {"item_number": "Ö 7.1", "title": "Satzung über die Mittagsverpflegung - Beschluss", "template_number": "26/0700"},
        {"item_number": "Ö 8.8", "title": "Stadion GmbH & Co. KG: Wirtschaftsplan 2027", "template_number": "26/0800"},
        {"item_number": "Ö 15.5", "title": "Unterbrechung aller Arbeiten am Neubau", "template_number": "26/1009"},
    ]
    docs = [{"text": "Betreff der Frage: Stadionneubau 1. Frage: Was folgt aus dem Antrag zu TOP 15.5 der Sitzung?"}]
    asked = item_brief._items_asked_about(items[0], docs, items)
    assert [i["item_number"] for i in asked] == ["Ö 15.5", "Ö 8.8"]
    assert item_brief._items_asked_about(items[1], docs, items) == []
