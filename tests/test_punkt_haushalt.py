"""Der Kasten „Im Haushalt" der Punkt-Seite (``council/punkt_haushalt.py``):
zugeordnet wird nur, was die Vorlage ausdrücklich nennt — lieber nichts als
etwas Falsches. Jede Regel hier stammt aus der Prüfung an 59 echten Punkten
(13.11.2026)."""
import pytest

from council import punkt_haushalt as ph
from council.store import CouncilStore

JETZT = "2026-11-13T00:00:00"


@pytest.fixture
def store(tmp_path):
    s = CouncilStore(str(tmp_path / "c.sqlite"))
    c = s._conn  # noqa: SLF001 — Testdaten
    with c:
        c.execute("INSERT INTO council_provenance (id, key, kind, label, url, probe, as_of, fetched_at) "
                  "VALUES (1, 'k1', 'budget', 'Beschlossener Haushaltsplan 2025', 'https://example.org/hh25.pdf', '[]', '2025', ?)", (JETZT,))
        for jahr, th5, th4_aufwand, th4_ertrag in ((2024, 56.0e6, 95e6, 500e6), (2025, 60.2e6, 98e6, 515e6), (2026, 65.4e6, 100.7e6, 529.3e6)):
            c.execute("INSERT INTO council_budget (year, area, revenues, expenses, is_total, fetched_at, herkunft_id) VALUES (?,?,?,?,0,?,1)",
                      (jahr, "Sicherheit und Ordnung", 30e6, th5, JETZT))
            c.execute("INSERT INTO council_budget (year, area, revenues, expenses, is_total, fetched_at, herkunft_id) VALUES (?,?,?,?,0,?,1)",
                      (jahr, "Finanzmanagement und Recht", th4_ertrag, th4_aufwand, JETZT))
            c.execute("INSERT INTO council_budget (year, area, revenues, expenses, is_total, fetched_at, herkunft_id) VALUES (?,?,?,?,1,?,1)",
                      (jahr, "Summe", 800e6, 880e6, JETZT))
            for nr, name, pno, pname in ((5, "Sicherheit und Ordnung", "P10.127000", "Rettungsdienst"),
                                         (4, "Finanzmanagement und Recht", "P10.111003", "Allgemeine Finanzwirtschaft")):
                c.execute("INSERT INTO council_products (year, product_no, product_name, sub_budget_no, sub_budget_name, revenues, expenses, "
                          "short_description, fetched_at, herkunft_id) VALUES (?,?,?,?,?,?,?,?,?,1)",
                          (jahr, pno, pname, nr, name, 1e6, 12e6, "Notfallrettung und Krankentransport.", JETZT))
            for kennung, name, erg in (("stadion", "Stadion Oldenburg GmbH & Co. KG", -1.0), ("stadion_planung", "Stadionplanungsgesellschaft mbH", -9.0)):
                c.execute("INSERT INTO council_business_plans (enterprise, year, enterprise_name, template_number, revenues, expenses, result, "
                          "probes, herkunft_id, fetched_at) VALUES (?,?,?,?,?,?,?,'[]',1,?)", (kennung, jahr, name, "x", 5.0, 6.0, erg, JETZT))
        for jahr, satz in ((2011, 430), (2015, 445), (2025, 539)):
            c.execute("INSERT INTO council_tax_rates (year, kind, rate, herkunft_id, fetched_at) VALUES (?, 'Grundsteuer B', ?, 1, ?)", (jahr, satz, JETZT))
        for jahr, satz in ((2011, 430), (2015, 439), (2025, 439)):
            c.execute("INSERT INTO council_tax_rates (year, kind, rate, herkunft_id, fetched_at) VALUES (?, 'Gewerbesteuer', ?, 1, ?)", (jahr, satz, JETZT))
        for jahr in (2023, 2024, 2025):
            c.execute("INSERT INTO council_taxes (year, kind, amount, fetched_at, herkunft_id) VALUES (?, 'Grundsteuer A+B', 33e6, ?, 1)", (jahr, JETZT))
            c.execute("INSERT INTO council_debt (year, total, per_capita, revised, herkunft_id, fetched_at) VALUES (?, 300e6, 1700, 0, 1, ?)", (jahr, JETZT))
    yield s
    s.close()


def _kontext(store, titel, vorschlag="", datum="2025-12-01"):
    return ph.item_budget_context(store, {"item": {"title": titel}, "session_date": datum}, {"proposed_decision": vorschlag})


def _keys(k):
    return [b["key"] for b in (k or {}).get("blocks", [])]


def test_nachbewilligung_zeigt_den_teilhaushalt_mit_anteil_und_nur_aufwendungen(store):
    k = _kontext(store, "Überplanmäßige Bewilligung von Mehraufwendungen in Höhe von 481.300 Euro für den Rettungsdienst - Beschluss",
                 "Für das Budget des Rettungsdienstes (Budget 23.1) im Teilhaushalt 05 werden zusätzliche Haushaltsmittel in Höhe von "
                 "481.300 Euro bewilligt. Der Mehrbedarf wird durch Mehrerträge bei der Gewerbesteuer (Budget 20.3) im Teilhaushalt 04 gedeckt.")
    assert _keys(k) == ["sub_budget:5"]          # nicht Teilhaushalt 04 — das ist die Deckung
    b = k["blocks"][0]
    assert b["title"] == "Teilhaushalt 05 · Sicherheit und Ordnung" and b["basis"] == "plan"
    assert b["columns"] == ["Aufwendungen"]       # die Erträge daneben führten in die Irre
    assert [r["year"] for r in b["rows"]] == [2024, 2025, 2026]
    # Anteil am Ansatz des Sitzungsjahrs, exakt (die Seite rundet einmal)
    assert b["share"]["year"] == 2025 and b["share"]["percent"] == pytest.approx(481300 / 60.2e6 * 100)
    assert b["sources"] == [{"label": "Beschlossener Haushaltsplan 2025", "year": 2025, "url": "https://example.org/hh25.pdf"}]


def test_investive_mehrauszahlung_bekommt_keinen_teilhaushalt(store):
    """Investition gegen laufende Aufwendungen: zwei Töpfe."""
    k = _kontext(store, "Überplanmäßige Bewilligung einer Mehrauszahlung in Höhe von 65.000 Euro für einen Einsatzleitwagen",
                 "Für das Budget des Rettungsdienstes im Teilhaushalt 05 wird eine überplanmäßige Mehrauszahlung bewilligt.")
    assert k is None


def test_produkt_aus_dem_deckungssatz_zaehlt_nicht(store):
    k = _kontext(store, "Mehr Geld für den Rettungsdienst",
                 "Beim Produkt P10.127000 werden Mittel bereitgestellt. Zur Deckung stehen Mehrerträge beim Produkt P10.111003 zur Verfügung.")
    assert _keys(k) == ["product:P10.127000"]
    assert k["blocks"][0]["description"] == "Notfallrettung und Krankentransport."


def test_betrieb_nur_mit_finanzwort_und_genau_dieser_betrieb(store):
    assert _kontext(store, "Sitzungstermine 2026 - Stadion Oldenburg GmbH & Co. KG") is None
    k = _kontext(store, "Stadion Oldenburg GmbH & Co. KG: Wirtschaftsplan 2026 - Beschluss")
    assert _keys(k) == ["enterprise:stadion"]
    b = k["blocks"][0]
    # nicht die Stadionplanungsgesellschaft, die der Name „Stadion" auch träfe
    assert b["title"] == "Stadion Oldenburg GmbH & Co. KG" and b["rows"][-1]["values"][2] == -1.0


def test_hebesatzsatzung_zeigt_beide_saetze_ohne_wiederholte_zeile(store):
    k = _kontext(store, "Satzung über die Festsetzung der Realsteuerhebesätze für die Grundsteuer A und B - Beschluss", datum="2025-12-15")
    assert _keys(k) == ["series:hebesatz_grundsteuer_b", "series:hebesatz_gewerbesteuer", "series:grundsteuer"]
    gewerbe = k["blocks"][1]
    assert gewerbe["basis"] == "rate" and gewerbe["unit"] == "percent"
    assert [(r["year"], r["values"][0]) for r in gewerbe["rows"]] == [(2011, 430), (2015, 439)]   # 2025 wiederholte 439 nur
    assert k["blocks"][2]["basis"] == "actual"   # Einnahmen sind Ist — nie in einer Reihe mit Plan


def test_grundsteuer_c_bekommt_satz_und_einnahmen(store):
    k = _kontext(store, "Einführung einer Grundsteuer C zur Bekämpfung von Bodenspekulation (BSW-Fraktion) - Beschlussantrag", datum="2026-10-26")
    assert _keys(k) == ["series:hebesatz_grundsteuer_b", "series:grundsteuer"]


def test_haushalt_als_ganzes_aber_nicht_ein_teil_oder_sein_zeitplan(store):
    assert _keys(_kontext(store, "Haushalt 2026 - Verwaltungsentwurf -Bericht Beschluss: zur Kenntnis genommen")) == ["budget:total"]
    assert _kontext(store, "Haushalt 2026 - Verwaltungsentwurf - Rechtsfähige Stiftungen") is None
    assert _kontext(store, "Zeitplan Aufstellung Haushaltsplan 2027") is None


def test_teilhaushalt_ueber_den_namen(store):
    k = _kontext(store, "Haushalt 2026 - Verwaltungsentwurf - Teilhaushalt Sicherheit und Ordnung - Bericht")
    assert _keys(k) == ["sub_budget:5"]
    assert k["blocks"][0]["columns"] == ["Aufwendungen", "Erträge"]   # beim Entwurf gehören die Erträge dazu
    assert k["blocks"][0]["share"] is None


def test_schulden_und_gewoehnlicher_punkt(store):
    assert _keys(_kontext(store, "Unterrichtung des Rates über Kreditaufnahmen, Derivatabschlüsse und Umschuldungen")) \
        == ["series:schulden", "series:schulden_je_einwohner"]
    assert _kontext(store, "Bebauungsplan 871 (Etzhorner Weg) - Aufstellungsbeschluss") is None
    assert _kontext(store, "Bericht", datum="") is None


def test_teilhaushalt_findet_das_jahr_mit_anderer_schreibweise(store):
    """Der Haushaltsplan 2024 schreibt „Personal- und …", die Produktliste
    „Personal- u. …": Das Jahr fehlte in der Reihe."""
    c = store._conn  # noqa: SLF001 — Testdaten
    with c:
        for jahr, bereich in ((2024, "Personal- und Verwaltungsmanagement"), (2025, "Personal- u. Verwaltungsmanagement")):
            c.execute("INSERT INTO council_budget (year, area, revenues, expenses, is_total, fetched_at) VALUES (?,?,1e6,40e6,0,?)", (jahr, bereich, JETZT))
        c.execute("INSERT INTO council_products (year, product_no, product_name, sub_budget_no, sub_budget_name, fetched_at) "
                  "VALUES (2025, 'P10.111002', 'Personal', 2, 'Personal- u. Verwaltungsmanagement', ?)", (JETZT,))
    assert [z["year"] for z in store.teilhaushalt_plan(2, 2026)] == [2024, 2025]
    assert store.teilhaushalt_plan(3, 2026) == []


REPORT = """THH 05 Sicherheit und Ordnung
Euro Euro Euro Euro Prozent Euro Euro
ordentliche Erträge 30.000.000 30.000.000 30.000.000 0 0,0 0
ordentliche Aufwendungen 58.000.000 {plan} 63.000.000 2.800.000 4,7 0 2.800.000
außerordentliche Aufwendungen 0 900.000 0 -900.000 0
"""


def test_was_aus_dem_plan_wurde_steht_neben_der_tabelle(store):
    """Abschluss für abgeschlossene Jahre, sonst die Prognose der ORDENTLICHEN
    Aufwendungen von der Detailseite des Berichts. Die Übersichtstabelle zählt
    außerordentliche mit: Am 30.09.2026 lag Teilhaushalt 06 dort genau im Plan
    und in Wahrheit eine halbe Million darüber."""
    c = store._conn  # noqa: SLF001 — Testdaten
    with c:
        for jahr, ansatz, plan, ist in ((2023, 50.0e6, 54.0e6, 53.0e6), (2024, 56.0e6, 56.0e6, 58.0e6)):
            c.execute("INSERT INTO council_income_statement (year, sub_budget_no, nr, label, budgeted, result, deviation, is_total, fetched_at, plan, herkunft_id) "
                      "VALUES (?, 5, 20, 'Summe ordentliche Aufwendungen', ?, ?, ?, 0, ?, ?, 1)", (jahr, ansatz, ist, ist - plan, JETZT, plan))
        c.execute("INSERT INTO council_provenance (id, key, kind, document_id, label, url, probe, as_of, fetched_at) "
                  "VALUES (2, 'k2', 'budget', 77, 'Bericht', 'https://example.org/bericht.pdf', '[]', '2025', ?)", (JETZT,))
        c.execute("INSERT INTO council_attachments (document_id, kvonr, label, url, raw_text, fetched_at, status) "
                  "VALUES (77, 1, 'Bericht', 'https://example.org/bericht.pdf', ?, ?, 'ok')", (REPORT.format(plan="60.200.000"), JETZT))
        for jahr in (2024, 2025):
            c.execute("INSERT INTO council_budget_execution (budget_year, as_of, budget, sub_budget, kind, label, budgeted, forecast, deviation, plan_basis, is_total, probes, herkunft_id, fetched_at) "
                      "VALUES (?,?,'result',5,'expense','x',61.1e6,63.0e6,1.9e6,'plan',0,'[]',2,?)", (jahr, f"{jahr}-09-30", JETZT))
    punkt = {"item": {"title": "Teilhaushalt Sicherheit und Ordnung - Bericht"}, "session_date": "2025-12-01"}

    def outcomes():
        b = ph.item_budget_context(store, punkt, None, outlook=True)["blocks"][0]
        assert [r["year"] for r in b["rows"]] == [2024, 2025, 2026]   # kein Ist in der Tabelle
        return [(o["year"], o["kind"], o["amount"], o["deviation"], o["plan"]) for o in b["outcomes"]]

    assert "outcomes" not in ph.item_budget_context(store, punkt, None)["blocks"][0]
    assert outcomes() == [(2024, "result", 58.0e6, 2.0e6, None), (2025, "forecast", 63.0e6, 2.8e6, None)]
    # Ein anderer Ansatz als der beschlossene: nicht vergleichbar, keine Prognose.
    with c:
        c.execute("UPDATE council_attachments SET raw_text = ? WHERE document_id = 77", (REPORT.format(plan="60.900.000"),))
    # 2023 rechnete mit Nachtrag und Resten — dieser Plan steht dabei.
    assert outcomes() == [(2023, "result", 53.0e6, -1.0e6, 54.0e6), (2024, "result", 58.0e6, 2.0e6, None)]


def test_neuer_name_sagt_was_umgezogen_ist(store):
    c = store._conn  # noqa: SLF001 — Testdaten
    with c:
        for jahr, sechs, zwoelf in ((2025, "Kultur, Museen, Sport", "Schule und Bildung"), (2026, "Kultur und Museen", "Schule, Bildung und Sport")):
            for nr, name in ((6, sechs), (12, zwoelf), (2, "Personal- u. Verwaltung" if jahr == 2025 else "Personal- und Verwaltung")):
                c.execute("INSERT INTO council_products (year, product_no, product_name, sub_budget_no, sub_budget_name, fetched_at) VALUES (?,?,?,?,?,?)",
                          (jahr, f"P{nr}", "x", nr, name, JETZT))
    assert store.sub_budget_renamed(6, [2025, 2026]) == {
        "until": 2025, "name": "Kultur, Museen, Sport", "moved": [{"topic": "Sport", "sub_budget": 12, "direction": "to"}]}
    assert store.sub_budget_renamed(12, [2025, 2026])["moved"] == [{"topic": "Sport", "sub_budget": 6, "direction": "from"}]
    assert store.sub_budget_renamed(2, [2025, 2026]) is None       # nur anders abgekürzt
    assert store.sub_budget_renamed(6, [2024, 2025]) is None
