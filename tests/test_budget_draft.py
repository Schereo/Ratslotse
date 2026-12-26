"""Der Haushaltsentwurf als Jahr der Übersicht (``council/budget_draft.py``).

Drei Dinge können hier still falsch werden:

1. **Ein Entwurf verdrängt einen beschlossenen Plan.** Sobald der Plan des
   Jahres vorliegt, gibt es keinen „offenen" Entwurf mehr — sonst stünde im
   Frühjahr weiter „noch nicht beschlossen" über einem genehmigten Haushalt.
2. **Die Brücke geht nicht auf.** Sie führt vom beschlossenen Vorjahresplan
   zum Entwurf; die benannten Schritte kommen aus zwei Quellen (Posten des
   Entwurfs, Vorjahresspalte der Konten), und dazwischen fehlen einzelne
   Konten. Der Rest gehört in die Rest-Schritte, nicht unter den Tisch.
3. **Eine Zahl verliert ihre Art.** Abgerechnet, beschlossen, entworfen und
   Finanzplanung stehen in einer Reihe — ohne Kennzeichnung läse man die
   Vorausschau wie ein Ergebnis.
"""
from __future__ import annotations

import pytest

from council import budget_draft
from council.store import CouncilStore

MIO = 1_000_000.0

#: Posten des Gesamtergebnishaushalts 2027 (Entwurf), in Mio. €.
POSTEN_2027 = {1: 420, 2: 100, 7: 60, 11: 30, 12: 610,
               13: 250, 14: 10, 15: 60, 18: 431, 19: 40, 20: 791, 21: -181}

#: Konten der beiden Teilhaushalte: (Teilhaushalt, Konto, Name, Posten, Art,
#: Ansatz 2026, Ansatz 2027) in Mio. €. ``None`` = das Konto gibt es in dem
#: Jahr nicht. Posten 15 fehlt im Vorjahr um 5 (60 statt 55 wären es im Plan)
#: — der Fall „Konto ohne Spalte", den der Rest-Schritt aufnehmen muss.
KONTEN = [
    (4, "3013", "Gewerbesteuer", 1, "revenue", 380, 420),
    (4, "3111", "Schlüsselzuweisungen", 2, "revenue", 110, 100),
    (10, "3481", "Erstattungen vom Land", 7, "revenue", 80, 60),
    (4, "3691", "Verzinsung", 11, "revenue", 30, 30),
    (10, "4011", "Dienstbezüge", 13, "expense", 230, 250),
    (10, "4111", "Versorgung", 14, "expense", 10, 10),
    (4, "4211", "Unterhaltung", 15, "expense", 55, 60),
    (10, "4339", "Sonstige soziale Leistungen", 18, "expense", 350, 380),
    (4, "4431", "Geschäftsaufwendungen", 19, "expense", 50, 38),
    (10, "4432", "Neues Konto", 19, "expense", None, 2),
    # Eine Aufgabe wechselt den Teilhaushalt: dasselbe Konto fällt hier und
    # wächst dort — stadtweit bewegt es sich um 1.
    (4, "4455", "Leistungsentgelte", 18, "expense", 30, 5),
    (10, "4455", "Leistungsentgelte", 18, "expense", 20, 46),
]


@pytest.fixture()
def bestand(tmp_path, source):
    """Beschlossener Plan 2026, Entwurf 2027 mit Konten, zwei Abschlüsse."""
    store = CouncilStore(tmp_path / "council.sqlite")
    store.save_haushalt(2026, [
        {"area": "Finanzmanagement und Recht", "revenues": 520 * MIO, "expenses": 105 * MIO,
         "result": 415 * MIO, "is_total": 0},
        {"area": "Soziales und Gesundheit", "revenues": 80 * MIO, "expenses": 595 * MIO,
         "result": -515 * MIO, "is_total": 0},
        {"area": "Summe", "revenues": 600 * MIO, "expenses": 700 * MIO,
         "result": -100 * MIO, "is_total": 1},
    ], source("Beschlossener Haushaltsplan 2026", "https://example.org/plan-2026.pdf"))

    zeilen = [{"year": 2027, "kind": "budget", "nr": nr, "label": f"Posten {nr}",
               "amount": v * MIO, "is_total": nr in (12, 20, 21)}
              for nr, v in POSTEN_2027.items()]
    zeilen += [{"year": y, "kind": "financial_plan", "nr": 21, "label": "ordentliches Ergebnis",
                "amount": v * MIO, "is_total": True} for y, v in ((2028, -150), (2029, 20))]
    store.save_ergebnishaushalt(
        2027, zeilen, source("2027 005 Vw Gesamtergebnishaushalt",
                             "https://example.org/geh-2027.pdf"))

    namen = {4: "Finanzmanagement und Recht", 10: "Soziales und Gesundheit"}
    for thh in (4, 10):
        rows = []
        for t, konto, name, posten, art, v26, v27 in KONTEN:
            if t != thh:
                continue
            for jahr, v in ((2026, v26), (2027, v27)):
                if v is not None:
                    rows.append({"account_no": konto, "label": name, "posten_nr": posten,
                                 "kind": art, "sub_budget_name": namen[thh], "year": jahr,
                                 "column_kind": "budget", "amount": v * MIO})
        # Was die Auswertung NICHT mitzählen darf: interne Verrechnung und
        # das Ist von vor zwei Jahren.
        rows.append({"account_no": "4811", "label": "Interne Leistungen", "posten_nr": 27,
                     "kind": "internal_expense", "sub_budget_name": namen[thh], "year": 2027,
                     "column_kind": "budget", "amount": 9 * MIO})
        rows.append({"account_no": "3013" if thh == 4 else "4011", "label": "Ist",
                     "posten_nr": 1 if thh == 4 else 13,
                     "kind": "revenue" if thh == 4 else "expense",
                     "sub_budget_name": namen[thh], "year": 2025, "column_kind": "actual",
                     "amount": 999 * MIO})
        store.save_budget_accounts(2027, thh, rows, source(f"2027 THH{thh:02d}"))

    for jahr, ergebnis in ((2024, 34.6), (2025, -28.5)):
        store._conn.execute(
            "INSERT INTO council_income_statement (year, nr, label, result, is_total, fetched_at) "
            "VALUES (?, 21, 'ordentliches Ergebnis', ?, 1, '2026-09-24')", (jahr, ergebnis * MIO))
    store._conn.commit()
    yield store
    store.close()


def test_ohne_entwurf_bleibt_die_form_vollstaendig(tmp_path):
    """Kein offener Entwurf ist der Normalfall — und die Antwort trägt dann
    trotzdem jeden Schlüssel: Ein fehlender wäre für die Clients ein 500er."""
    store = CouncilStore(tmp_path / "council.sqlite")
    leer = budget_draft.overview(store)
    store.close()
    assert leer["year"] is None and leer["rows"] == [] and leer["bridge"] is None
    assert set(leer) == {"year", "previous_year", "adopted_on", "source", "rows", "totals", "previous",
                         "areas", "bridge", "movers", "outlook", "upcoming", "security",
                         "investments", "staff", "fees"}


def test_beschlossener_plan_beendet_den_entwurf(bestand, source):
    """Im Frühjahr liegt der genehmigte Plan vor. Dann ist 2027 ein
    gewöhnliches Planjahr und kein Entwurf mehr."""
    assert budget_draft.open_draft_year(bestand) == 2027
    bestand.save_haushalt(2027, [{"area": "Summe", "revenues": 1.0, "expenses": 2.0,
                                  "result": -1.0, "is_total": 1}], source("Plan 2027"))
    assert budget_draft.open_draft_year(bestand) is None
    assert budget_draft.overview(bestand)["year"] is None


def test_summen_aus_dem_gesamtergebnishaushalt_bereiche_aus_den_konten(bestand):
    d = budget_draft.overview(bestand)
    assert (d["year"], d["previous_year"]) == (2027, 2026)
    assert d["totals"] == {"revenues": 610 * MIO, "expenses": 791 * MIO, "result": -181 * MIO}
    # Das Vorjahr ist der BESCHLOSSENE Plan.
    assert d["previous"] == {"revenues": 600 * MIO, "expenses": 700 * MIO, "result": -100 * MIO}
    assert d["source"]["url"] == "https://example.org/geh-2027.pdf"

    # Die Zeilen in der Form von `years`: Bereiche nach Größe, Summe zuletzt.
    assert [r["area"] for r in d["rows"]] == [
        "Soziales und Gesundheit", "Finanzmanagement und Recht", "Summe"]
    assert [r["is_total"] for r in d["rows"]] == [0, 0, 1]
    assert d["rows"][-1]["expenses"] == 791 * MIO

    soziales = next(a for a in d["areas"] if a["sub_budget_no"] == 10)
    # 250 + 10 + 380 + 2 + 46 — ohne die interne Verrechnung und ohne das Ist.
    assert soziales["expenses"] == 688 * MIO
    assert soziales["previous_expenses"] == 610 * MIO
    assert soziales["revenues"] == 60 * MIO and soziales["previous_revenues"] == 80 * MIO


def test_die_bruecke_geht_auf_und_der_rest_steht_im_rest(bestand):
    """Start plus Schritte ergibt das Ende — auch wenn den Konten des
    Vorjahres etwas fehlt (Posten 15: 55 statt der 60 im beschlossenen Plan)."""
    b = budget_draft.overview(bestand)["bridge"]
    assert b["start"] == -100 * MIO and b["end"] == -181 * MIO
    assert b["start"] + sum(s["change"] for s in b["steps"]) == pytest.approx(b["end"])

    schritt = {s["key"]: s["change"] / MIO for s in b["steps"]}
    assert schritt["taxes"] == 40            # 420 − 380: hebt das Ergebnis
    assert schritt["grants"] == -10
    assert schritt["reimbursements"] == -20
    assert schritt["staff"] == -20           # 260 − 240: senkt es
    assert schritt["transfers"] == -31       # 431 − (350 + 30 + 20)
    assert schritt["goods_services"] == -5   # 60 − 55 (Konten des Vorjahres)
    # Einnahmen +10 gesamt, benannt +10 → kein Rest. Ausgaben +91 gesamt,
    # benannt +56 → der Rest ist +35 und senkt das Ergebnis um 35.
    assert schritt["other_revenues"] == 0
    assert schritt["other_expenses"] == -35
    assert {s["side"] for s in b["steps"]} == {"revenue", "expense"}


def test_groesste_konten_nach_betrag_und_ein_neues_zaehlt_ganz(bestand, monkeypatch):
    assert len(budget_draft.overview(bestand)["movers"]) == budget_draft.MOVERS, \
        "neun Konten bewegen sich — die Liste ist gedeckelt"
    monkeypatch.setattr(budget_draft, "MOVERS", 20)
    movers = budget_draft.overview(bestand)["movers"]
    # 40, 30, dann zweimal 20 — bei Gleichstand entscheidet die Kontonummer,
    # damit die Reihenfolge von Lauf zu Lauf dieselbe bleibt.
    assert [m["label"] for m in movers[:4]] == [
        "Gewerbesteuer", "Sonstige soziale Leistungen", "Erstattungen vom Land", "Dienstbezüge"]
    assert movers[0]["change"] == 40 * MIO and movers[0]["kind"] == "revenue"
    neu = next(m for m in movers if m["label"] == "Neues Konto")
    assert neu["previous"] is None and neu["change"] == 2 * MIO
    assert (neu["sub_budget_no"], neu["area"]) == (10, "Soziales und Gesundheit")
    # Unveränderte Konten sind keine Bewegung.
    assert all(m["change"] for m in movers)
    assert "Verzinsung" not in [m["label"] for m in movers]


def test_ein_umzug_zwischen_teilhaushalten_ist_keine_bewegung(bestand, monkeypatch):
    """Wechselt eine Aufgabe den Teilhaushalt, fällt ihr Konto dort (−25) und
    wächst hier (+26). Je Teilhaushalt gereiht stünden beide ganz oben — als
    Kürzung und als Zuwachs. Stadtweit bewegt sich das Konto um 1 (Entwurf
    2027: „Leistungsentgelte EGH" −9,4 bei Kultur, +9,2 bei Schule)."""
    monkeypatch.setattr(budget_draft, "MOVERS", 20)
    movers = budget_draft.overview(bestand)["movers"]
    umzug = next(m for m in movers if m["label"] == "Leistungsentgelte")
    assert umzug["change"] == 1 * MIO
    assert (umzug["previous"], umzug["amount"]) == (50 * MIO, 51 * MIO)
    # In zwei Teilhaushalten geführt — dann steht keiner dran.
    assert umzug["sub_budget_no"] is None and umzug["area"] is None
    assert [m["label"] for m in movers].count("Leistungsentgelte") == 1


def test_ein_umbenannter_teilhaushalt_nennt_seinen_alten_namen(bestand, source):
    """Die Nummer bleibt, der Zuschnitt nicht. Ohne den alten Namen daneben
    liest sich „Kultur und Museen −12,3 Mio. €" wie eine Kürzung — der Sport
    ist nur in einen anderen Teilhaushalt gewandert."""
    bestand.save_budget_accounts(2026, 10, [
        {"account_no": "4011", "label": "Dienstbezüge", "posten_nr": 13, "kind": "expense",
         "sub_budget_name": "Soziales, Gesundheit und Sport", "year": 2026,
         "column_kind": "budget", "amount": 230 * MIO}], source("2026 THH10"))
    bestand.save_budget_accounts(2026, 4, [
        {"account_no": "3013", "label": "Gewerbesteuer", "posten_nr": 1, "kind": "revenue",
         "sub_budget_name": "Finanzmanagement und Recht", "year": 2026,
         "column_kind": "budget", "amount": 380 * MIO}], source("2026 THH04"))
    areas = {a["sub_budget_no"]: a for a in budget_draft.overview(bestand)["areas"]}
    assert areas[10]["previous_area"] == "Soziales, Gesundheit und Sport"
    assert areas[4]["previous_area"] is None


def test_jede_zahl_des_ausblicks_traegt_ihre_art(bestand):
    reihe = budget_draft.overview(bestand)["outlook"]
    assert [(r["year"], r["kind"]) for r in reihe] == [
        (2024, "actual"), (2025, "actual"), (2026, "plan"),
        (2027, "draft"), (2028, "financial_plan"), (2029, "financial_plan")]
    werte = {r["year"]: r["result"] / MIO for r in reihe}
    assert werte[2026] == -100 and werte[2027] == -181 and werte[2029] == 20


def test_naechste_beratungen_nur_kommende_nur_dieses_jahr(bestand):
    """Zwischen Einbringung und Beschluss ist „wann wird beraten?" die einzige
    Frage mit einem Datum. Vergangene Sitzungen und der Haushalt eines
    anderen Jahres gehören nicht dazu; zwei Punkte derselben Sitzung sind
    eine Zeile."""
    from datetime import date

    from council.scraper import AgendaItem, CouncilSession

    def sitzung(ksinr, gremium, tag, *titel):
        bestand.save_session(CouncilSession(ksinr, gremium, tag, "17:00", "Rathaus", agenda_items=[
            AgendaItem(f"Ö {i + 1}", t) for i, t in enumerate(titel)]))

    sitzung(1, "Ausschuss für Finanzen und Beteiligungen", "2026-11-23",
            "Haushalt 2027 - Verwaltungsentwurf - Bericht")
    sitzung(2, "Schulausschuss", "2026-12-01",
            "Haushalt 2027 - Verwaltungsentwurf -Teilhaushalt 12 - Bericht", "Verschiedenes")
    sitzung(3, "Ausschuss für Finanzen und Beteiligungen", "2026-12-02",
            "Haushalt 2027", "Haushaltsentwurf 2027 - Verwaltungsentwurf - Teilhaushalt 01",
            "Haushalt 2026 - Bericht zum Vollzug")
    sitzung(4, "Sportausschuss", "2026-12-03", "Haushaltsplan der Stiftung 2027")

    d = budget_draft.overview(bestand, today=date(2026, 11, 29))
    assert [(t["ksinr"], t["date"], t["committee"], t["items"]) for t in d["upcoming"]] == [
        (2, "2026-12-01", "Schulausschuss", 1),
        (3, "2026-12-02", "Ausschuss für Finanzen und Beteiligungen", 2)]
    assert budget_draft.overview(bestand, today=date(2027, 1, 1))["upcoming"] == []


def test_haushaltssicherung_kommt_aus_den_anlagen_derselben_vorlage(bestand, source):
    """Vorbericht und Sicherungskonzept hängen an derselben Vorlage wie der
    Gesamtergebnishaushalt. Gefunden werden sie über die Vorlage, nicht über
    eine Jahreszahl im Namen — und ohne den Satz im Vorbericht gibt es keinen
    Block (Einzelheiten: tests/test_budget_security.py)."""
    assert budget_draft.overview(bestand)["security"] is None

    # Der Gesamtergebnishaushalt als Anlage einer Vorlage, daneben die beiden
    # Dokumente — und ein Vorbericht einer ANDEREN Vorlage, der nicht zählt.
    def anlage(document_id, kvonr, label, text):
        bestand._conn.execute(
            "INSERT INTO council_attachments (document_id, kvonr, label, url, raw_text, "
            " n_pages, fetched_at) VALUES (?,?,?,?,?,?,?)",
            (document_id, kvonr, label, f"https://example.org/{document_id}.pdf", text, 20,
             "2026-11-24"))

    anlage(900, 77, "2027 005 Vw Gesamtergebnishaushalt", "…")
    anlage(901, 77, "2027 001 Vw Vorbericht Haushalt 2027 Verwaltungsentwurf",
           "Die Stadt Oldenburg wird sich daher ab dem Jahr 2027 in die Haushaltssicherung "
           "begeben müssen und hat ein Konzept aufgestellt.")
    anlage(902, 78, "2026 001 Vw Vorbericht Haushalt 2026", "Der Haushalt 2026 ist ausgeglichen.")
    bestand._conn.commit()
    from council import herkunft as h

    zeilen = [dict(r) for r in bestand.get_ergebnishaushalt()
              if r["plan_budget_year"] == 2027]
    bestand.save_ergebnishaushalt(2027, zeilen, h.Herkunft(
        kind="ris", probe="structure_check", document_id=900,
        label="2027 005 Vw Gesamtergebnishaushalt", url="https://example.org/900.pdf"))

    sicherung = budget_draft.overview(bestand)["security"]
    assert sicherung["statement"].startswith("Die Stadt Oldenburg wird sich daher")
    assert sicherung["source"]["url"] == "https://example.org/901.pdf"
    # Fließtext ohne die Rechnung, kein Konzept-Dokument: beides bleibt leer.
    assert sicherung["reserve"] is None and sicherung["concept"] is None


def test_was_fehlt_bleibt_leer_statt_null(bestand):
    """Stellenplan, Investitionen und Gebühren kommen einzeln herein. Fehlt
    einer, steht dort ``None`` — eine 0 wäre eine Behauptung."""
    d = budget_draft.overview(bestand)
    assert d["investments"] is None and d["staff"] is None and d["fees"] is None


def test_endpunkt_liefert_die_form(bestand, monkeypatch):
    """Die Antwortform ist streng: Ein Schlüssel zu wenig wäre ein 500er."""
    from web.backend.app import antworten

    d = budget_draft.overview(bestand)
    assert set(d) == set(antworten.BudgetDraft.__annotations__)
    assert set(d["rows"][0]) == set(antworten.BudgetDraftRow.__annotations__)
    assert set(d["areas"][0]) == set(antworten.BudgetDraftArea.__annotations__)
    assert set(d["bridge"]["steps"][0]) == set(antworten.BudgetDraftStep.__annotations__)
    assert set(d["movers"][0]) == set(antworten.BudgetDraftMover.__annotations__)
    assert set(d["outlook"][0]) == set(antworten.BudgetDraftOutlook.__annotations__)
    assert set(d["source"]) == set(antworten.BudgetDraftSource.__annotations__)
