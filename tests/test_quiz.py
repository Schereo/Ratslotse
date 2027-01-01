"""Tests für die Quiz-Generierung + -Speicherung (ohne Netz/LLM).

Der Generierungs-Pfad wird gegen ein Fixture-JSON getestet (LLM gemockt); die
Live-Quellen (Wikipedia/oldenburg.de) und der echte LLM-Aufruf werden hier
bewusst NICHT angefasst.
"""
from __future__ import annotations

import json
from types import SimpleNamespace

from council import geo, places, quiz
from council.store import CouncilStore
from scripts import generate_quiz


# ---- Gebiets-Geometrie (Spiegel von lib/stadtteile.ts) ----------------------

def test_geo_taxonomy():
    assert len(geo.ortsbereiche()) == 31
    assert geo.stadtteile() == geo.ortsbereiche()  # kompatibler Altname
    assert geo.WAHLBEREICHE == [1, 2, 3, 4, 5, 6]
    assert geo.wahlbereiche_of("Osternburg") == [5, 2]      # überwiegend 5, ragt in 2
    assert geo.wahlbereiche_of("Eversten") == [6]
    assert "Fliegerhorst" in geo.stadtteile_im_wahlbereich(3)


def test_shared_place_catalog_has_stable_ids_aliases_and_sources():
    catalog = places.public_catalog()
    assert catalog["singular"] == "Ortsbereich"
    assert "keine amtlich festgelegten Stadtteile" in catalog["definition"]
    assert catalog["schema_version"] == 2
    assert len(catalog["places"]) == 40
    assert len(places.primary_places()) == 31
    assert len(places.secondary_places()) == 9
    assert len({place["id"] for place in catalog["places"]}) == 40
    assert places.resolve("bornhorst").name == "Bornhorst"
    assert places.resolve("Drielaker Moor").id == "drielaker-moor"
    assert places.resolve("Nord-Moslesfehn").name == "Nordmoslesfehn"
    assert {"definition", "reference", "geometry", "place"} == {
        source["type"] for source in catalog["sources"]
    }
    neu = places.resolve("Donnerschwee-Kaserne")
    assert neu.id == "neu-donnerschwee" and neu.parent_ids == ("donnerschwee",)
    assert neu.kind == "neighborhood" and neu.description


def test_place_mentions_prefer_specific_child_over_parent():
    assert [place.id for place in places.find_mentions(
        "Was wurde in Neu Donnerschwee beschlossen?")] == ["neu-donnerschwee"]


def test_place_catalog_and_geometry_cover_the_same_areas():
    feature_names = set(geo._by_name())
    assert feature_names == set(geo.ortsbereiche())


def test_geo_multi_wahlbereich():
    # Grenzstadtteile werden in ALLEN zugehörigen Wahlbereichen gelistet.
    assert geo.wahlbereiche_of("Bürgerfelde") == [1, 3]     # der Fall aus dem Feedback
    assert "Bürgerfelde" in geo.stadtteile_im_wahlbereich(1)
    assert "Bürgerfelde" in geo.stadtteile_im_wahlbereich(3)
    assert "Osternburg" in geo.stadtteile_im_wahlbereich(5)
    assert "Osternburg" in geo.stadtteile_im_wahlbereich(2)
    # eindeutige Stadtteile bleiben einfach
    assert geo.stadtteile_im_wahlbereich(6).count("Nordmoslesfehn") == 1


def test_geo_point_in_stadtteil():
    # bekannte Koordinaten (wie in lib/stadtteile.ts verifiziert)
    assert geo.ortsbereich_for(53.1720, 8.1850) == "Fliegerhorst"
    assert geo.ortsbereich_for(53.128, 8.175) == "Eversten"
    assert geo.ortsbereich_for(53.253, 8.32) is None  # Umland


# ---- Parser + Validierung ---------------------------------------------------

def test_parse_handles_code_fence():
    payload = {"questions": [{"question": "x"}]}
    assert quiz._parse("```json\n" + json.dumps(payload) + "\n```") == payload["questions"]
    assert quiz._parse(json.dumps(payload)) == payload["questions"]


def test_valid_rejects_bad_questions():
    good = {"question": "In welchem Jahr wurde X eingemeindet?",
            "options": ["1922", "1913", "1891", "1945"], "correct_index": 0, "category": "history"}
    assert quiz._valid(good)
    assert not quiz._valid({**good, "options": ["1922", "1913", "1891"]})       # nur 3
    assert not quiz._valid({**good, "options": ["1922", "1922", "1891", "1945"]})  # Dublette
    assert not quiz._valid({**good, "correct_index": 4})                          # außerhalb
    assert not quiz._valid({**good, "category": "quatsch"})                       # unbekannte Kategorie
    assert not quiz._valid({**good, "question": "kurz"})                          # zu kurz


def test_content_hash_stable_and_distinct():
    a = quiz._content_hash("district", "Osternburg", "Frage A?")
    assert a == quiz._content_hash("district", "Osternburg", "  frage a? ")  # normalisiert
    assert a != quiz._content_hash("district", "Osternburg", "Frage B?")
    assert a != quiz._content_hash("district", "Eversten", "Frage A?")


def _fake_llm(questions: list[dict]):
    def chat_complete(**kwargs):
        content = json.dumps({"questions": questions})
        msg = SimpleNamespace(content=content)
        return SimpleNamespace(choices=[SimpleNamespace(message=msg)], usage=None)
    return chat_complete


def test_generate_for_area_parses_and_tags(monkeypatch):
    qs = [
        {"category": "history", "difficulty": "easy", "question": "Wann wurde X eingemeindet?",
         "options": ["1922", "1913", "1891", "1945"], "correct_index": 0, "explanation": "1922."},
        {"category": "places", "difficulty": "medium", "question": "Welches Wahrzeichen steht in X?",
         "options": ["Kirche", "Turm", "Brücke", "Mühle"], "correct_index": 0, "explanation": "…"},
        {"category": "quatsch", "question": "ungültig", "options": ["a", "b", "c", "d"], "correct_index": 0},
    ]
    monkeypatch.setattr(quiz.llm, "chat_complete", _fake_llm(qs))
    rows = quiz.generate_for_area("district", "Osternburg", "Stadtteil Osternburg",
                                  "x" * 500, n=3, source_type="wikipedia", source_ref="http://w",
                                  verify=False, judge=False)
    assert len(rows) == 2  # die ungültige Kategorie fliegt raus
    r = rows[0]
    assert r["area_type"] == "district" and r["area_key"] == "Osternburg"
    assert r["source_type"] == "wikipedia" and r["content_hash"]
    assert len(r["options"]) == 4 and 0 <= r["correct_index"] < 4


def test_generate_does_not_cut_explanation_mid_sentence(monkeypatch):
    explanation = "Ein vollständiger erster Satz. " + ("Weitere Erklärung " * 50)
    qs = [{"category": "history", "difficulty": "easy",
           "question": "Wann wurde der Beispielort gegründet?",
           "options": ["1922", "1913", "1891", "1945"], "correct_index": 0,
           "explanation": explanation}]
    monkeypatch.setattr(quiz.llm, "chat_complete", _fake_llm(qs))
    rows = quiz.generate_for_area("district", "Osternburg", "Osternburg", "x" * 500,
                                  n=1, source_type="wikipedia", source_ref="http://w",
                                  verify=False, judge=False)
    assert rows[0]["explanation"].endswith((".", "…"))
    assert len(rows[0]["explanation"]) <= 600


def test_quiz_backfill_overorders_but_saves_only_the_gap(tmp_path, monkeypatch):
    """Drei fehlen → sechs werden bestellt (die Filter lassen nur einen Teil
    durch), gespeichert werden aber nur drei, die bestbenoteten zuerst."""
    store = CouncilStore(tmp_path / "c.sqlite")
    store.save_quiz_questions([_row("Testort", f"Alte Frage Nummer {i}?") for i in range(7)])
    store.close()
    area = {"area_type": "district", "area_key": "Testort", "label": "Testort",
            "place_name": "Testort", "place_id": None, "slug": None}
    monkeypatch.setattr(generate_quiz, "_areas", lambda _store: [area])
    monkeypatch.setattr(generate_quiz.quiz, "council_facts", lambda *args, **kwargs: "")
    requested = []

    def fake_gen(_area, _facts, n, _verify, _existing=None, _subjects=None):
        requested.append(n)
        rows = [{**_row("Testort", f"Ganz neue Kandidatin {k}?"), "appeal": k % 5 + 1}
                for k in range(n)]
        return {"status": "ok", "label": "Testort", "rows": rows}

    monkeypatch.setattr(generate_quiz, "_gen", fake_gen)
    stats = generate_quiz.process(tmp_path / "c.sqlite", target=10, per_run=8, workers=1)
    assert requested == [6]
    assert stats["neue_fragen"] == 3
    store = CouncilStore(tmp_path / "c.sqlite")
    notes = sorted(q["appeal"] for q in store.quiz_active_rows() if q["appeal"])
    store.close()
    assert notes == [3, 4, 5]


def test_generate_skips_thin_sources(monkeypatch):
    monkeypatch.setattr(quiz.llm, "chat_complete", _fake_llm([]))  # würde nie aufgerufen
    assert quiz.generate_for_area("district", "X", "X", "zu kurz", n=3,
                                  source_type="wikipedia", source_ref="", verify=False, judge=False) == []


# ---- Store-Roundtrip --------------------------------------------------------

def _row(area_key: str, question: str, cat: str = "history") -> dict:
    return {"area_type": "district", "area_key": area_key, "category": cat,
            "difficulty": "easy", "question": question,
            "options": ["A", "B", "C", "D"], "correct_index": 1,
            "explanation": "weil B", "source_type": "wikipedia", "source_ref": "http://w",
            "content_hash": quiz._content_hash("district", area_key, question)}


def test_store_quiz_roundtrip(tmp_path):
    store = CouncilStore(tmp_path / "c.sqlite")
    rows = [_row("Osternburg", f"Frage {i}?") for i in range(4)]
    assert store.save_quiz_questions(rows) == 4
    assert store.save_quiz_questions(rows) == 0  # Dedup
    assert store.quiz_area_counts() == {("district", "Osternburg"): 4}

    picked = store.pick_quiz_questions([("district", "Osternburg")], None, [], 2)
    assert len(picked) == 2
    for p in picked:  # Lösung darf nicht ausgeliefert werden
        assert "correct_index" not in p and "explanation" not in p
        assert len(p["options"]) == 4

    full = store.get_quiz_question(picked[0]["id"])
    assert full["correct_index"] == 1 and full["explanation"] == "weil B"


def test_store_quiz_retire_and_exclude(tmp_path):
    store = CouncilStore(tmp_path / "c.sqlite")
    store.save_quiz_questions([_row("Eversten", f"F{i}?") for i in range(3)])
    all_ids = [q["id"] for q in store.pick_quiz_questions([("district", "Eversten")], None, [], 10)]
    assert len(all_ids) == 3
    # ausgemusterte Frage fliegt aus den Runden
    store.retire_quiz_question(all_ids[0])
    remaining = [q["id"] for q in store.pick_quiz_questions([("district", "Eversten")], None, [], 10)]
    assert all_ids[0] not in remaining and len(remaining) == 2
    assert store.get_quiz_question(all_ids[0]) is None  # retired → nicht mehr abrufbar
    # exclude_ids meidet schon beantwortete (füllt aber auf, wenn nötig)
    picked = store.pick_quiz_questions([("district", "Eversten")], None, [remaining[0]], 1)
    assert picked and picked[0]["id"] != remaining[0]


def test_store_pick_category_filter(tmp_path):
    store = CouncilStore(tmp_path / "c.sqlite")
    store.save_quiz_questions([
        _row("Nadorst", "Geschichte?", "history"),
        _row("Nadorst", "Ort?", "places"),
    ])
    only_orte = store.pick_quiz_questions([("district", "Nadorst")], ["places"], [], 10)
    assert len(only_orte) == 1 and only_orte[0]["category"] == "places"


# ---- Schätzfrage-Slider (estimate) ------------------------------------------

def test_valid_estimate():
    good = {"qtype": "estimate", "category": "estimation",
            "question": "Wie viele Einwohner hat X etwa?",
            "answer_value": 12000, "unit": "Einwohner", "range_min": 2000, "range_max": 30000}
    assert quiz._valid(good)
    assert not quiz._valid({**good, "answer_value": 30000})   # nicht strikt innerhalb
    assert not quiz._valid({**good, "answer_value": 1000})    # unter range_min
    assert not quiz._valid({**good, "unit": ""})              # Einheit fehlt
    assert not quiz._valid({**good, "range_min": "x"})        # nicht numerisch
    assert not quiz._valid({**good, "answer_value": True})    # bool zählt nicht als Zahl


def test_generate_estimate_question(monkeypatch):
    qs = [{"category": "estimation", "difficulty": "medium", "qtype": "estimate",
           "question": "Wie viele Einwohner hat X etwa?",
           "answer_value": 12000, "unit": "Einwohner", "range_min": 2000, "range_max": 30000,
           "explanation": "rund 12.000"}]
    monkeypatch.setattr(quiz.llm, "chat_complete", _fake_llm(qs))
    rows = quiz.generate_for_area("district", "Osternburg", "Osternburg", "x" * 500,
                                  n=1, source_type="wikipedia", source_ref="http://w", verify=False, judge=False)
    assert len(rows) == 1
    r = rows[0]
    assert r["qtype"] == "estimate" and r["answer_value"] == 12000.0
    assert r["answer_unit"] == "Einwohner" and r["range_min"] == 2000.0 and r["range_max"] == 30000.0
    assert r["options"] == [] and r["correct_index"] == 0


def _estimate_row(area_key: str, question: str) -> dict:
    return {"area_type": "district", "area_key": area_key, "category": "estimation",
            "difficulty": "medium", "question": question, "qtype": "estimate",
            "options": [], "correct_index": 0,
            "answer_value": 12000.0, "answer_unit": "Einwohner",
            "range_min": 2000.0, "range_max": 30000.0,
            "explanation": "rund 12.000", "source_type": "wikipedia", "source_ref": "http://w",
            "content_hash": quiz._content_hash("district", area_key, question)}


def test_store_estimate_roundtrip(tmp_path):
    store = CouncilStore(tmp_path / "c.sqlite")
    assert store.save_quiz_questions([_estimate_row("Osternburg", "Wie viele Einwohner?")]) == 1
    picked = store.pick_quiz_questions([("district", "Osternburg")], None, [], 5)
    assert len(picked) == 1
    p = picked[0]
    assert p["qtype"] == "estimate" and p["unit"] == "Einwohner"
    assert p["range_min"] == 2000.0 and p["range_max"] == 30000.0
    assert "answer_value" not in p  # Lösung nicht in der Runde
    full = store.get_quiz_question(p["id"])
    assert full["answer_value"] == 12000.0


# ---- Reichere Antworten: Detail, Karte, Bild --------------------------------

def test_license_ok():
    assert quiz._license_ok("CC BY-SA 4.0")
    assert quiz._license_ok("CC0")
    assert quiz._license_ok("Public domain")
    assert not quiz._license_ok("Fair use")          # unfrei → verwerfen
    assert not quiz._license_ok("")
    assert not quiz._license_ok(None)


def test_enrich_row_point_for_landmark(monkeypatch):
    # Bekannter Einzelort (hat Bild) + keine kompakte Straße → Punkt-Pin.
    monkeypatch.setattr(quiz, "commons_image", lambda s: {
        "url": "http://img", "author": "A", "license": "CC BY 4.0",
        "license_url": "http://l", "source_url": "http://s"})
    monkeypatch.setattr(quiz, "street_line", lambda s, **k: None)
    monkeypatch.setattr(quiz, "geocode_place", lambda s: (53.14, 8.21))
    row = {}
    quiz.enrich_row(row, "Schloss Oldenburg")
    assert row["image_url"] == "http://img" and row["image_license"] == "CC BY 4.0"
    assert row["lat"] == 53.14 and row["lon"] == 8.21 and row["place_label"] == "Schloss Oldenburg"
    assert "geojson" not in row
    row2 = {}
    quiz.enrich_row(row2, "")           # kein subject → keine Anreicherung, kein Netz
    assert row2 == {}


def test_enrich_row_line_for_street(monkeypatch):
    # Kompakte, eindeutige Straße → Linie (geojson), NICHT der (evtl. falsche) Pin.
    monkeypatch.setattr(quiz, "commons_image", lambda s: None)
    monkeypatch.setattr(quiz, "street_line", lambda s, **k: [[[8.20, 53.17], [8.21, 53.17]]])
    monkeypatch.setattr(quiz, "geocode_place", lambda s: (99.0, 99.0))  # darf NICHT genutzt werden
    row = {}
    quiz.enrich_row(row, "Theodor-Pekol-Straße")
    import json as _json
    gj = _json.loads(row["geojson"])
    assert gj["type"] == "MultiLineString" and gj["coordinates"][0][0] == [8.20, 53.17]
    assert abs(row["lat"] - 53.17) < 0.01 and abs(row["lon"] - 8.205) < 0.01  # Mittelpunkt der Linie
    assert row["place_label"] == "Theodor-Pekol-Straße"


def test_street_line_extent_guard(monkeypatch):
    # Kompakte Straße → Linie; weit verstreute (mehrere gleichnamige) → None.
    def fake_get(url, **kw):
        return SimpleNamespace(status_code=200, json=lambda: fake_get.payload, raise_for_status=lambda: None)
    monkeypatch.setattr(quiz.requests, "get", fake_get)
    fake_get.payload = {"elements": [{"type": "way", "geometry": [
        {"lat": 53.170, "lon": 8.198}, {"lat": 53.171, "lon": 8.199}]}]}
    assert quiz.street_line("Theodor-Pekol-Straße") is not None
    # zwei Stücke ~8 km auseinander → verstreut → verworfen
    fake_get.payload = {"elements": [
        {"type": "way", "geometry": [{"lat": 53.12, "lon": 8.20}]},
        {"type": "way", "geometry": [{"lat": 53.20, "lon": 8.28}]}]}
    assert quiz.street_line("Mittelweg") is None


def test_generate_attaches_detail_and_media(monkeypatch):
    qs = [{"category": "places", "difficulty": "easy", "question": "Was ist das Schloss?",
           "options": ["A", "B", "C", "D"], "correct_index": 0, "explanation": "kurz",
           "detail": "Das Schloss war die Residenz der Großherzöge.", "subject": "Schloss Oldenburg"}]
    monkeypatch.setattr(quiz.llm, "chat_complete", _fake_llm(qs))
    monkeypatch.setattr(quiz, "commons_image", lambda s: {
        "url": "http://img", "author": "A", "license": "CC BY 4.0",
        "license_url": "http://l", "source_url": "http://s"})
    monkeypatch.setattr(quiz, "street_line", lambda s, **k: None)
    monkeypatch.setattr(quiz, "geocode_place", lambda s: (53.14, 8.21))
    monkeypatch.setattr(quiz, "wikipedia_page_url", lambda s: None)  # kein Netz
    rows = quiz.generate_for_area("district", "Oldenburg", "Oldenburg", "x" * 500,
                                  n=1, source_type="wikipedia", source_ref="http://w", verify=False, judge=False)
    r = rows[0]
    assert r["detail"] == "Das Schloss war die Residenz der Großherzöge."
    assert r["image_url"] == "http://img" and r["image_license"] == "CC BY 4.0"
    assert r["lat"] == 53.14 and r["place_label"] == "Schloss Oldenburg"


# ---- Ganze Gebiete + präziser Quelle-Link + Tipp ----------------------------

def test_geo_stadtteil_polygon():
    # Wir besitzen die Polygone selbst → immer verlässlich einzeichenbar.
    assert geo.is_stadtteil("Bloherfelde") and geo.is_stadtteil("Osternburg")
    assert not geo.is_stadtteil("Bremen") and not geo.is_stadtteil("")
    poly = geo.stadtteil_polygon("Bloherfelde")
    assert poly and poly["type"] in ("Polygon", "MultiPolygon") and poly["coordinates"]
    assert geo.stadtteil_polygon("Bremen") is None
    lat, lon = geo.stadtteil_center("Bloherfelde")
    assert 53.10 < lat < 53.23 and 8.13 < lon < 8.31   # im Oldenburger Stadtgebiet


def test_enrich_row_area_polygon_fallback():
    # Kein konkretes Subjekt, aber die Frage gehört zu einem Stadtteil → das
    # ganze Gebiet als Polygon (kein Netz nötig, nur die eigene GeoJSON-Datei).
    row = {}
    quiz.enrich_row(row, "", area_type="district", area_key="Osternburg")
    gj = json.loads(row["geojson"])
    assert gj["type"] in ("Polygon", "MultiPolygon")
    assert row["place_label"] == "Osternburg" and row["lat"] is not None
    # Gebiet nur, wenn es sich um einen Stadtteil handelt:
    themen_row = {}
    quiz.enrich_row(themen_row, "", area_type="thema", area_key="fliegerhorst")
    assert themen_row == {}


def test_enrich_row_source_link_to_subject(monkeypatch):
    # Der Lehmkuhl-Fall: Frage stammt aus dem Bloherfelde-Artikel, aber die
    # Person hat eine eigene Seite → „Quelle" verlinkt die Person, nicht das
    # Gebiet; zugleich wird das Gebiet als Polygon gezeichnet.
    monkeypatch.setattr(quiz, "commons_image", lambda s: None)
    monkeypatch.setattr(quiz, "street_line", lambda s, **k: None)
    monkeypatch.setattr(quiz, "wikipedia_page_url",
                        lambda s: "https://de.wikipedia.org/wiki/Hermann_Lehmkuhl")
    row = {"source_type": "wikipedia", "source_ref": "https://de.wikipedia.org/wiki/Bloherfelde"}
    quiz.enrich_row(row, "Hermann Lehmkuhl", area_type="district", area_key="Bloherfelde")
    assert row["source_ref"] == "https://de.wikipedia.org/wiki/Hermann_Lehmkuhl"
    assert json.loads(row["geojson"])["type"] in ("Polygon", "MultiPolygon")  # Bloherfelde
    # Bei Nicht-Wikipedia-Quellen (z. B. Ratsbeschluss) NICHT überschreiben:
    rats = {"source_type": "ratsinfo", "source_ref": "decision:42"}
    monkeypatch.setattr(quiz, "wikipedia_page_url", lambda s: "https://de.wikipedia.org/wiki/X")
    quiz.enrich_row(rats, "Irgendwer", area_type="thema", area_key="x")
    assert rats["source_ref"] == "decision:42"


def test_hint_roundtrip(tmp_path):
    # Tipp gehört zur Frage (vor dem Auflösen sichtbar), nicht zur Lösung.
    store = CouncilStore(tmp_path / "c.sqlite")
    row = _row("Eversten", "Knifflige Frage?")
    row["hint"] = "Denk an das Wahrzeichen."
    store.save_quiz_questions([row])
    picked = store.pick_quiz_questions([("district", "Eversten")], None, [], 5)
    assert picked[0]["hint"] == "Denk an das Wahrzeichen."
    # Frage ohne Tipp liefert kein hint-Feld:
    plain = _row("Eversten", "Einfache Frage?")
    store.save_quiz_questions([plain])
    got = [p for p in store.pick_quiz_questions([("district", "Eversten")], None, [], 5)
           if p["question"] == "Einfache Frage?"][0]
    assert "hint" not in got


def test_generate_attaches_hint(monkeypatch):
    qs = [{"category": "people", "difficulty": "hard", "question": "Wer war X?",
           "options": ["A", "B", "C", "D"], "correct_index": 0, "explanation": "kurz",
           "hint": "Ein Politiker des 19. Jahrhunderts."}]
    monkeypatch.setattr(quiz.llm, "chat_complete", _fake_llm(qs))
    monkeypatch.setattr(quiz, "wikipedia_page_url", lambda s: None)
    rows = quiz.generate_for_area("district", "Bloherfelde", "Bloherfelde", "x" * 500,
                                  n=1, source_type="wikipedia", source_ref="http://w",
                                  verify=False, judge=False, enrich=False)
    assert rows[0]["hint"] == "Ein Politiker des 19. Jahrhunderts."


def test_topic_roundtrip(tmp_path):
    # „Beschlüsse dazu": topic gehört zur Auflösung, NICHT in die Runde.
    store = CouncilStore(tmp_path / "c.sqlite")
    row = _row("Bloherfelde", "Was beschloss der Rat?", "council_politics")
    row["topic"] = "Lebensquartier"
    store.save_quiz_questions([row])
    q = store.pick_quiz_questions([("district", "Bloherfelde")], None, [], 5)[0]
    assert "topic" not in q                       # nicht in der Runde
    assert store.get_quiz_question(q["id"])["topic"] == "Lebensquartier"


def test_generate_attaches_topic(monkeypatch):
    qs = [{"category": "council_politics", "difficulty": "medium", "question": "Was wurde beschlossen?",
           "options": ["A", "B", "C", "D"], "correct_index": 0, "explanation": "kurz",
           "topic": "Fliegerhorst"}]
    monkeypatch.setattr(quiz.llm, "chat_complete", _fake_llm(qs))
    rows = quiz.generate_for_area("district", "Bloherfelde", "Bloherfelde", "x" * 500,
                                  n=1, source_type="wikipedia", source_ref="http://w",
                                  verify=False, judge=False, enrich=False)
    assert rows[0]["topic"] == "Fliegerhorst"


# ---- Stadt-generische Karten-Pins unterdrücken -------------------------------

def test_is_city_generic():
    assert geo.is_city_generic("Oldenburg")
    assert geo.is_city_generic(" oldenburg (Oldb) ")
    assert geo.is_city_generic("Stadt Oldenburg")
    assert not geo.is_city_generic("Schloss Oldenburg")
    assert not geo.is_city_generic("Osternburg")
    assert not geo.is_city_generic(None)


def test_city_generic_map_suppressed_on_read(tmp_path):
    # Ein Punkt-Pin, der nur „Oldenburg" markiert, wird beim LESEN unterdrückt —
    # heilt auch schon gespeicherte Fragen; echte Orte bleiben.
    store = CouncilStore(tmp_path / "c.sqlite")
    generic = _row("Bürgerfelde", "Frage zur Bewegung?")
    generic.update({"lat": 53.143, "lon": 8.214, "place_label": "Oldenburg (Oldb)"})
    real = _row("Bürgerfelde", "Frage zum Schloss?")
    real.update({"lat": 53.137, "lon": 8.211, "place_label": "Schloss Oldenburg"})
    store.save_quiz_questions([generic, real])
    by_q = {p["question"]: store.get_quiz_question(p["id"])
            for p in store.pick_quiz_questions([("district", "Bürgerfelde")], None, [], 5)}
    assert "map" not in by_q["Frage zur Bewegung?"]
    assert by_q["Frage zum Schloss?"]["map"]["label"] == "Schloss Oldenburg"


def test_enrich_row_skips_city_generic_subject(monkeypatch):
    # „Oldenburg" als Subjekt → keine Netz-Lookups, kein Pin …
    calls = []
    monkeypatch.setattr(quiz, "commons_image", lambda s: calls.append(s) or None)
    monkeypatch.setattr(quiz, "street_line", lambda s, **k: calls.append(s) or None)
    monkeypatch.setattr(quiz, "geocode_place", lambda s: calls.append(s) or (53.14, 8.21))
    row = {}
    quiz.enrich_row(row, "Oldenburg (Oldb)", area_type="thema", area_key="fff")
    assert row == {} and calls == []
    # … aber der Gebiets-Fallback greift weiter, wenn die Frage zu einem
    # Stadtteil gehört (Polygon statt sinnlosem Stadt-Pin).
    row2 = {}
    quiz.enrich_row(row2, "Stadt Oldenburg", area_type="district", area_key="Bürgerfelde")
    assert json.loads(row2["geojson"])["type"] in ("Polygon", "MultiPolygon")


# ---- Richter, Dubletten, Deckel (09/2026) -----------------------------------

def _mc(question: str, cat: str = "places") -> dict:
    return {"category": cat, "difficulty": "easy", "question": question,
            "options": ["Eins", "Zwei", "Drei", "Vier"], "correct_index": 0,
            "explanation": "Weil es so ist."}


def test_judge_drops_dull_questions_and_keeps_the_note(monkeypatch):
    qs = [_mc("Welches Wahrzeichen steht am Schlossplatz?"),
          _mc("Wie breit wird die Fahrbahn der Ziegelhofstraße nach dem Ausbau?")]
    monkeypatch.setattr(quiz.llm, "chat_complete", _fake_llm(qs))
    monkeypatch.setattr(quiz, "rate_appeal",
                        lambda q: 4 if "Wahrzeichen" in q["question"] else 2)
    rows = quiz.generate_for_area("district", "Innenstadt", "Innenstadt", "x" * 500, n=2,
                                  source_type="wikipedia", source_ref="", verify=False,
                                  enrich=False)
    assert [r["question"] for r in rows] == ["Welches Wahrzeichen steht am Schlossplatz?"]
    assert rows[0]["appeal"] == 4


def test_judge_outage_is_no_verdict(monkeypatch):
    """Fällt der Richter aus, bleibt die Frage — unbenotet, nicht verworfen."""
    monkeypatch.setattr(quiz.llm, "chat_complete", _fake_llm([_mc("Welcher Fluss fließt durch die Stadt?")]))
    monkeypatch.setattr(quiz, "rate_appeal", lambda q: None)
    rows = quiz.generate_for_area("district", "Innenstadt", "Innenstadt", "x" * 500, n=1,
                                  source_type="wikipedia", source_ref="", verify=False,
                                  enrich=False)
    assert len(rows) == 1 and rows[0]["appeal"] is None


def test_rate_appeal_reads_the_digit(monkeypatch):
    def chat(**kwargs):
        assert kwargs["_feature"] == "quiz_appeal"
        return SimpleNamespace(choices=[SimpleNamespace(message=SimpleNamespace(content=" 4\n"))])
    monkeypatch.setattr(quiz.llm, "chat_complete", chat)
    assert quiz.rate_appeal(_mc("Welcher Fluss fließt durch die Stadt?")) == 4

    def broken(**kwargs):
        raise RuntimeError("weg")
    monkeypatch.setattr(quiz.llm, "chat_complete", broken)
    assert quiz.rate_appeal(_mc("Welcher Fluss fließt durch die Stadt?")) is None


def test_near_duplicates_are_caught_siblings_are_not():
    # Beide Paare stehen so im Bestand vom 23.09.2026.
    assert quiz.is_near_duplicate(
        "Wie viele Personen können die beiden neuen, jeweils teilbaren Säle jeweils aufnehmen?",
        ["Wie viele Personen können in den neuen teilbaren Festsälen jeweils untergebracht werden?"])
    assert not quiz.is_near_duplicate(
        "Was ist der Hauptzweck der Klävemann-Stiftung?",
        ["Wer verwaltet die Klävemann-Stiftung?"])


def test_generate_skips_rephrasings_of_existing_questions(monkeypatch):
    qs = [_mc("Wodurch sind die Bornhorster Seen ursprünglich entstanden?")]
    monkeypatch.setattr(quiz.llm, "chat_complete", _fake_llm(qs))
    rows = quiz.generate_for_area("district", "Ohmstede", "Ohmstede", "x" * 500, n=1,
                                  source_type="wikipedia", source_ref="", verify=False,
                                  judge=False, enrich=False,
                                  existing=["Wodurch entstanden die beiden Bornhorster Seen?"])
    assert rows == []


def test_council_politics_is_capped_per_delivery(monkeypatch):
    qs = [_mc(f"Welche Entscheidung traf der Rat zum Projekt Nummer {w}?", "council_politics")
          for w in ("eins", "zwei", "drei", "vier", "fünf", "sechs")]
    qs.append(_mc("Welches Wahrzeichen steht am Schlossplatz?"))
    monkeypatch.setattr(quiz.llm, "chat_complete", _fake_llm(qs))
    monkeypatch.setattr(quiz, "is_near_duplicate", lambda *a, **k: False)
    rows = quiz.generate_for_area("district", "Innenstadt", "Innenstadt", "x" * 500, n=6,
                                  source_type="wikipedia", source_ref="", verify=False,
                                  judge=False, enrich=False)
    cats = [r["category"] for r in rows]
    assert cats.count("council_politics") == 2 and "places" in cats


def test_questions_about_the_sources_are_invalid():
    q = _mc("Welches Thema wurde in den Quellen neben der Quartiersentwicklung diskutiert?")
    assert not quiz._valid(q)


def test_appeal_orders_the_round_and_gates_the_daily(tmp_path):
    store = CouncilStore(tmp_path / "c.sqlite")
    store.save_quiz_questions([
        {**_row("Osternburg", "Reizvolle Frage?"), "appeal": 4},
        {**_row("Osternburg", "Unbenotete Frage?")},
        {**_row("Osternburg", "Dröge Frage?"), "appeal": 2},
    ])
    for _ in range(5):
        picked = store.pick_quiz_questions([("district", "Osternburg")], None, [], 3)
        assert picked[-1]["question"] == "Dröge Frage?"
    daily = {q["question"] for q in store.daily_quiz_questions("2026-09-23", n=5)}
    assert daily == {"Reizvolle Frage?", "Unbenotete Frage?"}
    store.set_quiz_appeal({store.quiz_active_rows()[1]["id"]: 1})
    assert {q["question"] for q in store.daily_quiz_questions("2026-09-23", n=5)} == {"Reizvolle Frage?"}
    store.close()


def test_sweep_keeps_the_newest_of_exact_and_near_duplicates():
    from scripts import sweep_quiz
    qs = [
        {"id": 643, "area_type": "topic", "area_key": "haushalt", "question": "Wofür gibt die Stadt am meisten aus?"},
        {"id": 1093, "area_type": "topic", "area_key": "haushalt", "question": "Wofür gibt die Stadt am meisten aus?"},
        # Haushalt: „fast gleich" zählt dort nicht — die Bereichsfragen
        # unterscheiden sich nur im Namen.
        {"id": 640, "area_type": "topic", "area_key": "haushalt", "question": "Wie viel plant Oldenburg für „Soziales und Gesundheit“?"},
        {"id": 641, "area_type": "topic", "area_key": "haushalt", "question": "Wie viel plant Oldenburg für „Jugend und Familie“?"},
        {"id": 35, "area_type": "district", "area_key": "Ohmstede", "question": "Wodurch entstanden die beiden Bornhorster Seen?"},
        {"id": 338, "area_type": "district", "area_key": "Ohmstede", "question": "Wodurch sind die Bornhorster Seen ursprünglich entstanden?"},
    ]
    pairs = {(drop["id"], keep["id"]) for drop, keep in sweep_quiz.find_duplicates(qs)}
    assert pairs == {(643, 1093), (35, 338)}


# ---- Aus den letzten Sitzungen (Plan Q10) -----------------------------------

def test_recent_facts_carry_the_outcome():
    """Ein abgelehnter Antrag trägt sein Ergebnis, und seine Kurzfassung (die
    den Vorschlag beschreiben könnte, als gälte er) bleibt weg."""
    class _Store:
        def quiz_recent_decisions(self, sessions, min_interest):
            return [
                {"session_date": "2026-06-29", "committee": "Rat", "title": "Mehr Bänke", "outcome": "accepted",
                 "amount_eur": 50000, "simple_summary": "Es gibt mehr Bänke.", "raw_result": None, "interest": 70},
                {"session_date": "2026-06-29", "committee": "Rat", "title": "Grundsteuer senken", "outcome": "rejected",
                 "amount_eur": None, "simple_summary": "Die Grundsteuer sinkt.", "raw_result": "abgelehnt", "interest": 80},
            ]
    text = quiz.recent_facts(_Store())
    assert "Mehr Bänke [beschlossen] 50.000 €" in text and "Es gibt mehr Bänke." in text
    assert "Grundsteuer senken [ABGELEHNT]" in text and "Die Grundsteuer sinkt." not in text


def test_recent_area_is_kept_fresh(tmp_path):
    store = CouncilStore(tmp_path / "c.sqlite")
    row = {**_row("x", "Alte aktuelle Frage?"), "area_type": "topic", "area_key": "aktuell",
           "content_hash": "akt-1"}
    store.save_quiz_questions([row])
    with store._conn:
        store._conn.execute("UPDATE council_quiz_questions SET generated_at = '2026-01-01T00:00:00'")
    assert store.retire_stale_quiz_area("topic", "aktuell", "2026-06-01T00:00:00") == 1
    assert store.quiz_area_counts() == {}
    store.close()


def test_backfill_has_the_recent_area(tmp_path):
    store = CouncilStore(tmp_path / "c.sqlite")
    areas = generate_quiz._areas(store)
    store.close()
    recent = [a for a in areas if a.get("recent")]
    assert [(a["area_type"], a["area_key"]) for a in recent] == [quiz.RECENT_AREA]
