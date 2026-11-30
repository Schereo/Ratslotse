"""Haushaltssicherung: was Vorbericht und Sicherungskonzept selbst sagen
(``council/budget_security.py``).

Die Zahlen kommen aus Fließtext und einer Tabelle zweier Dokumente — die
unsicherste Art von Quelle im Bereich. Diese Datei hält fest, dass sie nur
herauskommen, wenn sie aufgehen, und dass eine Zahl, die nicht aufgeht, fehlt
statt falsch dazustehen.

``VORBERICHT`` und ``KONZEPT`` sind wörtliche Auszüge aus den Dokumenten 316689
und 316684 (Haushalt 2027, Verwaltungsentwurf) — mit den Zeilenumbrüchen und
der Seitenzahl, an denen die erste Fassung des Lesers gescheitert ist.
"""
from __future__ import annotations

from council import budget_security as bs

#: Jahresergebnis des Entwurfs 2027 aus dem Gesamtergebnishaushalt:
#: ordentliches Ergebnis −172.651.771 plus außerordentliches +2.506.050.
ERGEBNIS_2027 = -170_145_721.0

VORBERICHT = """Für 2027 wird mit einem negativen Jahresergebnis von rund 170,1 Millionen Euro
geplant. Auch die mittelfristige Finanzplanung 2028 - 2030 weist dauerhaft hohe
Fehlbedarfe jeweils im dreistelligen Millionenbereich aus.
In den Jahren bis 2024, in denen im Ergebnishaushalt regelmäßig Überschüsse
erwirtschaftet wurden, konnten gezielt Überschussrücklagen gebildet werden, auf die in
finanzwirtschaftlich schwierigeren Zeiten zurückgegriffen werden kann (unter
Berücksichtigung des Ergebnisses 2025 rund 197,8 Millionen Euro). Nach Abzug des
prognostizierten Fehlbedarfs 2026 von 64,9 Millionen Euro, verbleibt eine
Überschussrücklage zum Stand 31.12.2026 in Höhe von 132,9 Millionen Euro. Dieser Betrag
reicht nicht aus, um das planerische Defizit 2027 auszugleichen. Es verbleibt ein
ungedeckter Fehlbetrag von voraussichtlich 37,2 Millionen Euro. In der Konsequenz ist ein
Haushaltsausgleich im Sinne des Niedersächsischen Kommunalverfassungsgesetztes
(NKomVG) nicht mehr möglich. Die Stadt Oldenburg wird sich daher ab dem Jahr 2027 in die
Haushaltssicherung begeben müssen und hat ein entsprechendes
Haushaltskonsolidierungskonzept aufgestellt.
7
Im Haushaltsjahr 2027 werden im Vergleich zur Planung des Haushaltes 2026 insbesondere
folgende signifikante Mehrerträge erwartet: Anteile an der Einkommens- und Umsatzsteuer
(insgesamt circa 9,7 Millionen Euro) Diese Verbesserungen relativieren sich unter anderem
aber durch prognostizierte Mehraufwendungen insbesondere im sozialen Bereich. Da der
gesetzlich vorgeschriebene Haushaltsausgleich voraussichtlich nicht erreicht werden kann,
ist die Stadt Oldenburg verpflichtet, ein Haushaltssicherungskonzept (HSK) aufzustellen.
"""

KONZEPT = """Die im Rahmen der Konzepterstellung entwickelten Konsolidierungsmaßnahmen sind im
vorliegenden Haushaltsentwurf bislang noch nicht berücksichtigt. Ihre Umsetzung würde das
geplante Defizit entsprechend verringern.
2027
2028
2029
2030
Erträge gemäß aktueller Haushaltsplanung
769.729.172
777.886.258
779.346.197
782.465.322
Aufwand gemäß aktueller Haushaltsplanung
939.874.893
940.503.928
962.744.673
982.810.635
aktuelles Defizit - Jahresergebnis
-170.145.721
-162.617.670
-183.398.476
-200.345.313
Maßnahmen zur Ertragsverbesserung
6.155.300
7.155.300
8.155.300
8.155.300
Maßnahmen zur Aufwandsverbesserung
805.868
572.168
575.868
572.168
Konsolidierungsbetrag
6.961.168
7.727.468
8.731.168
8.727.468
Defizit nach Haushaltssicherungskonzept
-163.184.553
-154.890.202
-174.667.308
-191.617.845
9
Als Anlage (Anlage 1) ist eine Gesamtübersicht beigefügt.
"""


#: Die Maßnahmenliste (Anlage 1) in klein: fünf Zeilen wörtlich aus dem
#: Dokument, dazu je Abschnitt EINE erfundene Sammelzeile („übrige …"), damit
#: die Abschnitte auf die Summen der Tabelle oben aufgehen — im Dokument sind
#: es 9 und 28 Maßnahmen. Der mehrzeilige Name und die Budget-Nummer „20.3"
#: stehen so im Text.
LISTE = """Haushaltssicherungskonzept 2027-2030
Anlage 1
Gesamtübersicht - Ergebnishaushalt
Beträge in Euro
Stand: 23. November 2026
Ertragsverbesserungen
Dezernat
Amt
Budget
Nr.
Maßnahme
2027
2028
2029
2030
2
20
20.3
HSK27_20.40
Erhöhung der Grundsteuer
5.000.000
5.000.000
5.000.000
5.000.000
4
41
41
HSK27_41.88
Anpassung der allgemeinen Parkgebühren sowie die
Gebühren der Bewohnerparkausweise
1.000.000
2.000.000
3.000.000
3.000.000
9
99
99
HSK27_99.01
übrige Ertragsmaßnahmen
155.300
155.300
155.300
155.300
6.155.300
7.155.300
8.155.300
8.155.300
Aufwandsverbesserungen
Dezernat
Amt
Budget
Nr.
Maßnahme
2027
2028
2029
2030
1
11
11
HSK27_11.21
Reduzierung des Zuschusses für den GO! Startup
Incubator
30.000
30.000
30.000
30.000
5
55
55
HSK27_55.137
befristeter Wegfall des Sicherheitsdienstes für die
Kommunale Gemeinschaftsunterkunft (KGU)
100.000
0
0
0
9
99
99
HSK27_99.02
übrige Aufwandsmaßnahmen
675.868
542.168
545.868
542.168
805.868
572.168
575.868
572.168
Für den Finanzhaushalt, Investitionen:
Verbesserung Auszahlungen
Dezernat
Amt
Budget
Nr.
Maßnahme
2027
2028
2029
2030
3
33
33
HSK27_33.3F
Reduzierung des Ansatzes für Hardware für die Schulen
20.000
20.000
20.000
20.000
20.000
20.000
20.000
20.000
13
Anlage 2
Stand: 23. November 2026
HSK27_20.40
Erhöhung der Grundsteuer
Die Beschreibung der Einzelmaßnahme gehört nicht mehr zur Liste.
"""
JAHRE = [2027, 2028, 2029, 2030]


def test_die_massnahmen_mit_namen_art_und_betrag_je_jahr():
    liste, summen = bs.measures(LISTE, JAHRE)
    assert [m["code"] for m in liste] == [
        "HSK27_20.40", "HSK27_41.88", "HSK27_99.01", "HSK27_11.21", "HSK27_55.137",
        "HSK27_99.02", "HSK27_33.3F"]
    grundsteuer, parken = liste[0], liste[1]
    assert grundsteuer["label"] == "Erhöhung der Grundsteuer" and grundsteuer["kind"] == "revenue"
    # Ein Name über zwei Zeilen bleibt ein Name.
    assert parken["label"] == ("Anpassung der allgemeinen Parkgebühren sowie die Gebühren "
                               "der Bewohnerparkausweise")
    assert parken["amounts"] == [{"year": 2027, "amount": 1_000_000.0},
                                 {"year": 2028, "amount": 2_000_000.0},
                                 {"year": 2029, "amount": 3_000_000.0},
                                 {"year": 2030, "amount": 3_000_000.0}]
    assert {m["kind"] for m in liste} == {"revenue", "expense", "payments"}
    assert summen["revenue"] == [6_155_300.0, 7_155_300.0, 8_155_300.0, 8_155_300.0]
    # Die Einzelbeschreibungen der Anlage 2 gehören nicht dazu.
    assert [m["code"] for m in liste].count("HSK27_20.40") == 1


def test_ein_abschnitt_der_nicht_aufgeht_verwirft_die_liste():
    """Eine verlesene Ziffer in EINER Maßnahme — und die Liste kommt nicht
    heraus: „Erhöhung der Grundsteuer: 6 Mio. €" wäre eine Falschmeldung."""
    assert bs.measures(LISTE.replace("HSK27_20.40\nErhöhung der Grundsteuer\n5.000.000",
                                     "HSK27_20.40\nErhöhung der Grundsteuer\n6.000.000"),
                       JAHRE) is None
    assert bs.measures("Ein Konzept ohne Liste.", JAHRE) is None
    assert bs.measures(LISTE, []) is None


def test_die_liste_muss_zur_tabelle_passen():
    """Tabelle und Liste stehen im selben Dokument. Gehen die Abschnitte der
    Liste nicht auf die Maßnahmen-Zeilen der Tabelle auf, stammt eine von
    beiden aus einem anderen Stand — dann die Tabelle ohne Liste."""
    konzept = _anlage(KONZEPT + LISTE, "konzept")
    voll = bs.overview(_anlage(VORBERICHT, "vorbericht"), konzept, 2027, ERGEBNIS_2027)
    assert len(voll["concept"]["measures"]) == 7

    anders = LISTE.replace("155.300", "255.300").replace("6.155.300", "6.255.300") \
        .replace("7.155.300", "7.255.300").replace("8.155.300", "8.255.300")
    assert bs.measures(anders, JAHRE) is not None, "in sich stimmig"
    ohne = bs.overview(_anlage(VORBERICHT, "vorbericht"), _anlage(KONZEPT + anders, "konzept"),
                       2027, ERGEBNIS_2027)
    assert ohne["concept"]["measures"] == [] and len(ohne["concept"]["years"]) == 4


def _anlage(text: str, name: str) -> dict:
    return {"label": name, "url": f"https://example.org/{name}.pdf", "raw_text": text}


def test_der_satz_kommt_woertlich_und_endet_vor_der_seitenzahl():
    """Hinter dem Satz steht im Volltext die Seitenzahl („… aufgestellt. 7 Im
    Haushaltsjahr …"). Ohne den Schnitt klebte er am nächsten Absatz, fiele
    als zu lang durch — und der Leser nähme den zweiten Satz mit dem Wort."""
    assert bs.statement(VORBERICHT) == (
        "Die Stadt Oldenburg wird sich daher ab dem Jahr 2027 in die Haushaltssicherung "
        "begeben müssen und hat ein entsprechendes Haushaltskonsolidierungskonzept aufgestellt.")
    assert bs.statement("Der Haushalt 2026 ist ausgeglichen.") is None
    assert bs.statement(None) is None


def test_die_rechnung_des_vorberichts_geht_auf():
    r = bs.reserve(VORBERICHT, ERGEBNIS_2027)
    assert r == {
        "amount": 197_800_000.0, "forecast_year": 2026, "forecast_deficit": 64_900_000.0,
        "remaining": 132_900_000.0, "remaining_as_of": "2026-12-31",
        "draft_deficit": 170_145_721.0, "uncovered": 37_200_000.0}
    # Bestand − erwartetes Minus = Rest; Rest − Minus des Entwurfs = −ungedeckt.
    assert r["amount"] - r["forecast_deficit"] == r["remaining"]
    assert abs(r["remaining"] - r["draft_deficit"] + r["uncovered"]) <= bs.TOLERANCE_TEXT


def test_passt_der_entwurf_nicht_zur_rechnung_fehlt_sie():
    """Die Gegenprobe kommt aus dem Gesamtergebnishaushalt. Nennt der einen
    anderen Fehlbedarf als der Text voraussetzt, ist eine der beiden Zahlen
    nicht die, für die wir sie halten — dann lieber keine."""
    assert bs.reserve(VORBERICHT, -150_000_000.0) is None
    # Auch das ordentliche Ergebnis (−172,7) ist nicht die Zahl des Textes.
    assert bs.reserve(VORBERICHT, -172_651_771.0) is None


def test_fehlt_ein_glied_der_rechnung_fehlt_sie_ganz():
    assert bs.reserve(VORBERICHT.replace("ungedeckter Fehlbetrag", "offener Betrag"),
                      ERGEBNIS_2027) is None
    # Der Bestand steht nicht da, wo die Rechnung ihn verlangt.
    assert bs.reserve(VORBERICHT.replace("rund 197,8 Millionen", "rund 190,0 Millionen"),
                      ERGEBNIS_2027) is None


def test_die_tabelle_des_konzepts_je_jahr():
    jahre = bs.concept(KONZEPT, 2027, ERGEBNIS_2027)
    assert [z["year"] for z in jahre] == [2027, 2028, 2029, 2030]
    assert jahre[0] == {
        "year": 2027, "deficit": -170_145_721.0, "revenue_measures": 6_155_300.0,
        "expense_measures": 805_868.0, "relief": 6_961_168.0, "deficit_after": -163_184_553.0}
    assert jahre[3]["deficit_after"] == -191_617_845.0
    for z in jahre:
        assert z["revenue_measures"] + z["expense_measures"] == z["relief"]
        assert z["deficit"] + z["relief"] == z["deficit_after"]


def test_eine_tabelle_die_nicht_aufgeht_kommt_nicht_heraus():
    # Eine Ziffer im Konsolidierungsbetrag verlesen.
    assert bs.concept(KONZEPT.replace("6.961.168", "6.981.168"), 2027, ERGEBNIS_2027) is None
    # Das Defizit des Entwurfsjahres ist nicht das des Gesamtergebnishaushalts.
    assert bs.concept(KONZEPT, 2027, -172_651_771.0) is None
    # Das Entwurfsjahr steht gar nicht in der Tabelle.
    assert bs.concept(KONZEPT, 2026, ERGEBNIS_2027) is None
    assert bs.concept("Ein Konzept ohne Tabelle.", 2027, ERGEBNIS_2027) is None


def test_ohne_den_satz_gibt_es_keinen_block():
    """Ob eine Stadt in der Haushaltssicherung ist, behaupten wir nicht aus
    einer Rechnung heraus — es muss im Vorbericht stehen."""
    ohne = _anlage("Der Haushalt ist ausgeglichen.", "vorbericht")
    assert bs.overview(ohne, _anlage(KONZEPT, "konzept"), 2027, ERGEBNIS_2027) is None
    assert bs.overview(None, None, 2027, ERGEBNIS_2027) is None


def test_der_block_traegt_was_aufgeht_und_laesst_weg_was_fehlt():
    voll = bs.overview(_anlage(VORBERICHT, "vorbericht"), _anlage(KONZEPT, "konzept"),
                       2027, ERGEBNIS_2027)
    assert voll["statement"].startswith("Die Stadt Oldenburg wird sich daher")
    assert voll["source"] == {"label": "vorbericht", "as_of": None,
                              "url": "https://example.org/vorbericht.pdf"}
    assert voll["reserve"]["uncovered"] == 37_200_000.0
    assert voll["concept"]["source"]["label"] == "konzept"
    assert len(voll["concept"]["years"]) == 4

    # Ohne Konzept-Dokument bleibt der Satz samt Rechnung.
    halb = bs.overview(_anlage(VORBERICHT, "vorbericht"), None, 2027, ERGEBNIS_2027)
    assert halb["concept"] is None and halb["reserve"] is not None
