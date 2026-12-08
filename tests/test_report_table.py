"""The reading aids of a report table (`council/report_table.py`): distance
between rows, change from row to row, lowest and highest value. These are
numbers a reader takes as fact."""
from council import report_table

HEBESAETZE = {"spalten": ["Seit", "Grundsteuer B", "Gewerbesteuer"],
              "zeilen": [["1980", "300 %", "370 %"], ["1984", "330 %", "370 %"],
                         ["2015", "445 %", "439 %"], ["2025", "539 %", "439 %"]]}


def test_uneven_years_show_their_distance_and_the_change_between_rows():
    a = report_table.analyse(HEBESAETZE)
    assert a["abstand"] == [None, "+4 Jahre", "+31 Jahre", "+10 Jahre"]
    b = a["spalten"][1]
    assert [d and d["text"] for d in b["delta"]] == [None, "+30 Pkt.", "+115 Pkt.", "+94 Pkt."]
    assert (b["min"], b["max"]) == ([0], [3])
    # Ties are all marked; no change is said as such.
    g = a["spalten"][2]
    assert (g["min"], g["max"]) == ([0, 1], [2, 3])
    assert g["delta"][1] == {"text": "±0", "richtung": 0}
    assert a["spalten"][0] is None


def test_change_runs_from_the_older_to_the_newer_row_whichever_way_it_is_sorted():
    neu_oben = {"spalten": ["Jahr", "Zuschuss"],
                "zeilen": [["2026", "1.250.000 €"], ["2025", "1.400.000 €"], ["2023", "980.500 €"]]}
    a = report_table.analyse(neu_oben)
    assert a["abstand"] == [None, "+1 Jahr", "+2 Jahre"]
    assert [d and (d["text"], d["richtung"]) for d in a["spalten"][1]["delta"]] == [
        None, ("−150.000 €", -1), ("+419.500 €", 1)]


def test_decimals_units_and_dates_are_kept_as_written():
    t = {"spalten": ["Stand", "Kosten"],
         "zeilen": [["15.04.2024", "57,3 Mio. €"], ["01.06.2026", "61,0 Mio. €"]]}
    a = report_table.analyse(t)
    assert a["abstand"] == [None, "+2 Jahre"]
    assert a["spalten"][1]["delta"][1]["text"] == "+3,7 Mio. €"
    assert a["spalten"][1]["min"] == []          # two rows have no lowest and highest worth marking


def test_no_time_column_no_change_and_mixed_columns_are_left_alone():
    varianten = {"spalten": ["Variante", "Kosten", "Hinweis"],
                 "zeilen": [["Sanierung", "12 Mio. €", "bis 2028"], ["Neubau", "31 Mio. €", "offen"],
                            ["Abriss", "2 Mio. €", "20 %"]]}
    a = report_table.analyse(varianten)
    assert a["abstand"] == [None, None, None]
    assert a["spalten"][1]["delta"] == [None, None, None]
    assert (a["spalten"][1]["min"], a["spalten"][1]["max"]) == ([2], [1])
    assert a["spalten"][2] is None
    # Years that jump back and forth are no time axis; text only has nothing to offer.
    assert report_table.analyse({"spalten": ["Jahr", "Wert"], "zeilen": [["2020", "1"], ["2018", "2"], ["2022", "2"]]})["abstand"] == [None] * 3
    assert report_table.analyse({"spalten": ["A", "B"], "zeilen": [["x", "y"], ["z", "w"]]}) is None


def test_enrich_replaces_whatever_the_model_wrote_into_the_field():
    blocks = [{"typ": "table", "titel": "t", "daten": {**HEBESAETZE, "auswertung": {"abstand": ["erfunden"]}}},
              {"typ": "section", "titel": "s", "daten": {"text": "x"}}]
    report_table.enrich(blocks)
    assert blocks[0]["daten"]["auswertung"]["abstand"][1] == "+4 Jahre"
    assert "auswertung" not in blocks[1]["daten"]


def test_a_date_or_school_year_column_is_no_number_column():
    # „12.01.2027“ was read as 12 with the unit „.01.2027“ — and the dates got min/max marks.
    termine = {"spalten": ["Gremium", "Datum", "Schuljahr"],
               "zeilen": [["Rat", "12.01.2027", "2024/25"], ["AFB", "14.01.2027", "2025/26"],
                          ["SpA", "20.01.2027", "2026/27"]]}
    assert report_table.analyse(termine) is None


def test_the_answer_tables_are_cut_like_web_and_app_cut_them():
    """Web and app take the i-th analysis for the i-th table they draw."""
    text = ("Satz davor.\n\n| Jahr | Hebesatz |\n|---|---|\n| 1980 | 300 % [12] |\n"
            "| 2025 | **539 %** [12, 14] |\n| 2015 | 445 % |\n\n"
            "| Gremium | Was |\n|---|---|\n| Rat | Haushalt |\n\n"
            "Satz.\n| Jahr | Betrag |\n|---|---|\n| 2023 | 5 € |\n| 2024 | 7 € |\n| 2025 | 6 € |")
    a = report_table.analyse_answer(text)
    assert len(a) == 3
    # Unsorted years: no strip, but the marks — read past citation and bold.
    assert a[0]["abstand"] == [None, None, None] and a[0]["spalten"][1]["max"] == [1]
    assert a[1] is None
    assert [d and d["text"] for d in a[2]["spalten"][1]["delta"]] == [None, "+2 €", "−1 €"]
    assert report_table.analyse_answer("Kein | Tisch.") is None
