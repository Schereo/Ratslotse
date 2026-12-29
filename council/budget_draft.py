"""Der Haushaltsentwurf als eigenes Jahr — und was er gegenüber dem Vorjahr ändert.

Die Übersicht des Haushalts-Bereichs hängt am **beschlossenen** Plan
(``council_budget``). Zwischen der Einbringung im Herbst und der Genehmigung
im Frühjahr gibt es für das kommende Jahr aber nur den **Entwurf der
Verwaltung** — und genau in diesen Monaten wird über ihn gestritten. Bis
11/2026 endete die Übersicht dann beim Vorjahr, obwohl der Entwurf mit
Gesamtergebnishaushalt, dreizehn Teilhaushalten samt Konten, Stellenplan und
Investitionsprogramm längst eingelesen war (Tim, 29.11.2026: „alle Daten, die
wir für 2027 haben, mit aufnehmen und auswerten").

Dieses Modul rechnet daraus, was die Seite zeigt. Es liest nur — alle Zahlen
stehen schon im Bestand, jede mit ihrer Herkunft.

Vier Quellen, und warum jede ihre Aufgabe hat
---------------------------------------------
* **Die Summen des Entwurfs** kommen aus dem Gesamtergebnishaushalt (Anlage
  005, Posten 12, 20 und 21). Das ist die Zahl, die der Vorbericht nennt und
  die in der Zeitung steht.
* **Die Bereiche** kommen aus den Teilhaushalten: je Teilhaushalt die Summen,
  die sein Plan selbst druckt (Posten 12 und 20). Zusammen ergeben sie die
  Summen des Gesamtergebnishaushalts auf den Euro.
* **Die Konten** (``council_budget_accounts``) tragen die Brücke und die
  größten Änderungen: Posten 1–11 (Erträge) und 13–19 (Aufwendungen). Gemessen
  am Plan 2026 stimmen 15 von 17 Posten auf 10.000 €; der Rest sind einzelne
  Konten, die der Leser keiner Spalte zuordnen konnte und deshalb weglässt.
* **Das Vorjahr** ist der beschlossene Plan (``council_budget``) für die
  Summen und die Vorjahresspalte desselben Entwurfs für Bereiche und Konten
  (s. ``store.budget_account_cells``).

Die Brücke geht auf, weil sie so gebaut ist
-------------------------------------------
Sie führt vom Ergebnis des beschlossenen Vorjahresplans zum Ergebnis des
Entwurfs. Die benannten Schritte (Steuern, Personal …) sind Unterschiede je
Posten; was dazwischen fehlt — die übrigen Posten **und** die paar Konten ohne
Spalte —, steht in den beiden Rest-Schritten. Start plus Schritte ergibt damit
immer das Ende; keine Zahl wird passend gemacht.
"""
from __future__ import annotations

from datetime import date
from typing import Any

from council import budget_security

#: Posten des ordentlichen Ergebnisses im Gesamtergebnishaushalt.
ITEM_REVENUES, ITEM_EXPENSES, ITEM_RESULT = 12, 20, 21
#: Das außerordentliche Ergebnis. Mit Posten 21 zusammen ist es das
#: JAHRESERGEBNIS — die Zahl, mit der Vorbericht und Sicherungskonzept rechnen
#: (2027: −170,1 Mio. €, das ordentliche Ergebnis allein −172,7).
ITEM_EXTRAORDINARY = 24

#: Woran die beiden Anlagen zur Haushaltssicherung zu erkennen sind.
PREFACE_LABELS = ("%Vorbericht%",)
CONCEPT_LABELS = ("%onsolidierungskonzept%", "%aushaltssicherungskonzept%")

#: Die Schritte der Brücke: Schlüssel, Seite, Posten. ``None`` ist der Rest
#: seiner Seite. Die Beschriftung gehört der Oberfläche (``lib/haushalt-
#: entwurf.ts``) — hier steht nur, was zusammengehört.
BRIDGE_STEPS: tuple[tuple[str, str, tuple[int, ...] | None], ...] = (
    ("taxes", "revenue", (1,)),
    ("grants", "revenue", (2,)),
    ("reimbursements", "revenue", (7,)),
    ("other_revenues", "revenue", None),
    ("staff", "expense", (13, 14)),
    ("transfers", "expense", (18,)),
    ("goods_services", "expense", (15,)),
    ("other_expenses", "expense", None),
)

#: Wie viele einzelne Konten die Auswertung nennt. Mehr wären eine Tabelle,
#: und die steht auf der Seite des Bereichs.
MOVERS = 8

#: Wie viele kommende Sitzungen die Übersicht nennt. Der ganze Kalender steht
#: auf der Seite der Termine.
UPCOMING = 3

#: Die Tarife, die man an der eigenen Rechnung merkt — in dieser Reihenfolge.
FEE_KEYS = ("base_fee", "per_litre_fee", "street_cleaning_per_metre")


def open_draft_year(store) -> int | None:
    """Das Jahr, für das ein Entwurf vorliegt, aber noch kein beschlossener Plan.

    ``None`` ist der Normalfall der zweiten Jahreshälfte vor der Einbringung
    und des Frühjahrs nach der Genehmigung: Dann gibt es nichts
    Aufzunehmen, und die Übersicht zeigt den beschlossenen Plan wie immer."""
    aufgestellt = store.budgeted_years()
    beschlossen = store.haushalt_years()
    if not aufgestellt:
        return None
    year = aufgestellt[-1]
    return year if not beschlossen or year > beschlossen[-1] else None


def _summe(zellen: list[dict], *, year: int, kind: str,
           items: tuple[int, ...] | None = None, sub_budget_no: int | None = None) -> float:
    return sum(z["amount"] for z in zellen
               if z["year"] == year and z["kind"] == kind
               and (items is None or z["posten_nr"] in items)
               and (sub_budget_no is None or z["sub_budget_no"] == sub_budget_no))


def _totals(posten: dict[int, dict]) -> dict[str, float] | None:
    if ITEM_REVENUES not in posten or ITEM_EXPENSES not in posten:
        return None
    revenues = posten[ITEM_REVENUES]["amount"]
    expenses = posten[ITEM_EXPENSES]["amount"]
    # Aus den beiden Summen gerechnet und nicht aus Posten 21 gelesen: Die
    # Tafel rechnet genauso, und zwei Wege zur selben Zahl dürfen sich nicht
    # um einen Rundungseuro unterscheiden.
    return {"revenues": revenues, "expenses": expenses, "result": revenues - expenses}


def _previous(store, previous_year: int) -> dict[str, float] | None:
    gesamt = next((r for r in store.get_haushalt(previous_year) if r["is_total"]), None)
    if not gesamt or gesamt["revenues"] is None or gesamt["expenses"] is None:
        return None
    return {"revenues": gesamt["revenues"], "expenses": gesamt["expenses"],
            "result": gesamt["revenues"] - gesamt["expenses"]}


def _areas(zellen: list[dict], year: int, previous_year: int,
           frueher: dict[int, str],
           printed: dict[int, dict[tuple[str, int], float]]) -> list[dict]:
    """Je Teilhaushalt Erträge und Aufwendungen beider Jahre, größte zuerst.

    ``previous_area`` nennt den Namen des Vorjahres, wo er ein anderer war.
    Das ist kein Schönheitsfeld: Im Entwurf 2027 sinkt „Kultur und Museen" um
    12,3 Mio. € und „Schule, Bildung und Sport" steigt um 12,9 — weil der
    Sport den Teilhaushalt gewechselt hat. Die Vorjahresspalte des Dokuments
    trägt noch den alten Zuschnitt; ohne den alten Namen daneben liest sich
    der Umzug wie eine Kürzung.

    The amounts are the totals the sub-budget prints itself (``printed``), so
    that the areas add up to the total next to them. The sum of the accounts
    only stands in where a total could not be read."""
    def amount(number: int, y: int, kind: str) -> float:
        total = printed.get(number, {}).get((kind, y))
        return total if total is not None else _summe(zellen, year=y, kind=kind, sub_budget_no=number)

    namen: dict[int, str] = {}
    for z in zellen:
        if z["year"] == year or z["sub_budget_no"] not in namen:
            namen[z["sub_budget_no"]] = z["sub_budget_name"] or f"Teilhaushalt {z['sub_budget_no']}"
    hat_vorjahr = any(z["year"] == previous_year for z in zellen)
    aus = []
    for nr in sorted(namen):
        if not any(z["year"] == year and z["sub_budget_no"] == nr for z in zellen):
            continue
        aus.append({
            "sub_budget_no": nr, "area": namen[nr],
            "previous_area": (frueher[nr] if nr in frueher and frueher[nr] != namen[nr]
                              else None),
            "revenues": amount(nr, year, "revenue"),
            "expenses": amount(nr, year, "expense"),
            "previous_revenues": amount(nr, previous_year, "revenue") if hat_vorjahr else None,
            "previous_expenses": amount(nr, previous_year, "expense") if hat_vorjahr else None,
        })
    return sorted(aus, key=lambda a: -a["expenses"])


def _bridge(posten: dict[int, dict], zellen: list[dict], previous_year: int,
            totals: dict[str, float], previous: dict[str, float]) -> dict | None:
    """Vom Ergebnis des Vorjahresplans zum Ergebnis des Entwurfs.

    Jeder Schritt ist seine Wirkung auf das **Ergebnis**: Mehr Erträge heben
    es, mehr Aufwendungen senken es. Die beiden Rest-Schritte nehmen auf, was
    die benannten nicht erklären (Modulkopf)."""
    if not any(z["year"] == previous_year for z in zellen):
        return None
    schritte: list[dict] = []
    for seite, gesamt in (("revenue", totals["revenues"] - previous["revenues"]),
                          ("expense", totals["expenses"] - previous["expenses"])):
        benannt = 0.0
        rest_key = None
        for key, s, items in BRIDGE_STEPS:
            if s != seite:
                continue
            if items is None:
                rest_key = key
                continue
            if any(i not in posten for i in items):
                continue
            delta = (sum(posten[i]["amount"] for i in items)
                     - _summe(zellen, year=previous_year, kind=seite, items=items))
            benannt += delta
            schritte.append({"key": key, "side": seite,
                             "change": delta if seite == "revenue" else -delta})
        rest = gesamt - benannt
        if rest_key is not None:
            schritte.append({"key": rest_key, "side": seite,
                             "change": rest if seite == "revenue" else -rest})
    return {"start": previous["result"], "end": totals["result"], "steps": schritte}


def _movers(zellen: list[dict], year: int, previous_year: int) -> list[dict]:
    """Die Konten, die sich am stärksten bewegen — nach Betrag, nicht nach Prozent.

    Gerechnet wird je Konto über die GANZE Stadt, nicht je Teilhaushalt. Wechselt
    eine Aufgabe den Teilhaushalt, stünde dasselbe Konto sonst zweimal in der
    Liste — einmal als Kürzung, einmal als Zuwachs („Leistungsentgelte EGH"
    −9,4 bei Kultur und +9,2 bei Schule, Entwurf 2027) —, obwohl sich in der
    Summe fast nichts bewegt. ``area`` steht nur dran, wo das Konto in genau
    einem Teilhaushalt geführt wird.

    Ein Konto, das es im Vorjahr nicht gab, zählt mit seinem ganzen Betrag
    (``previous`` ist dann ``None``); eines, das wegfällt, mit dem Minus."""
    je: dict[str, dict] = {}
    orte: dict[str, set[tuple[int, str | None]]] = {}
    for z in zellen:
        if z["year"] not in (year, previous_year):
            continue
        e = je.setdefault(z["account_no"], {
            "account_no": z["account_no"], "label": z["label"], "kind": z["kind"],
            "amount": None, "previous": None})
        feld = "amount" if z["year"] == year else "previous"
        e[feld] = (e[feld] or 0.0) + z["amount"]
        if z["year"] == year:
            e["label"] = z["label"]
            orte.setdefault(z["account_no"], set()).add(
                (z["sub_budget_no"], z["sub_budget_name"]))
    for konto, e in je.items():
        e["change"] = (e["amount"] or 0.0) - (e["previous"] or 0.0)
        einzig = next(iter(orte[konto])) if len(orte.get(konto, ())) == 1 else None
        e["sub_budget_no"] = einzig[0] if einzig else None
        e["area"] = einzig[1] if einzig else None
    gereiht = sorted(je.values(), key=lambda e: (-abs(e["change"]), e["account_no"]))
    return [e for e in gereiht[:MOVERS] if e["change"]]


def _outlook(store, year: int, previous_year: int, totals: dict[str, float],
             previous: dict[str, float] | None) -> list[dict]:
    """Das ordentliche Ergebnis über die Jahre — mit der ART jeder Zahl.

    Abgerechnet, beschlossen, entworfen und vorausgeschaut sind vier
    verschiedene Aussagen; in einer Reihe ohne Kennzeichnung läse man die
    Finanzplanung 2030 wie ein Ergebnis."""
    ist = {r["year"]: r["result"] for r in store.get_ergebnisrechnung()
           if r["sub_budget_no"] is None and r["nr"] == ITEM_RESULT and r["result"] is not None}
    reihe = [{"year": y, "kind": "actual", "result": ist[y]} for y in sorted(ist)[-3:]]
    letztes_ist = max(ist) if ist else 0
    for y in range(letztes_ist + 1, year):
        plan = previous if y == previous_year else _previous(store, y)
        if plan:
            reihe.append({"year": y, "kind": "plan", "result": plan["result"]})
    reihe.append({"year": year, "kind": "draft", "result": totals["result"]})
    for r in store.get_ergebnishaushalt(kind="financial_plan"):
        if r["plan_budget_year"] == year and r["nr"] == ITEM_RESULT:
            reihe.append({"year": r["year"], "kind": "financial_plan", "result": r["amount"]})
    return reihe


def _facts(store, year: int, previous_year: int) -> dict[str, Any]:
    """Was der Entwurf außerhalb des Ergebnishaushalts mitbringt.

    Je Block ``None``, wenn er für das Jahr (noch) nicht im Bestand steht —
    die Oberfläche lässt ihn dann weg, statt eine Null zu zeichnen."""
    # Die Investitionen des JAHRES stehen im Gesamtfinanzhaushalt (Auszahlungen
    # für Investitionstätigkeit). Das Investitionsprogramm nennt je Vorhaben
    # die Gesamtsumme über alle Jahre — seine Summe als „Investitionen 2027"
    # auszugeben hieße, mehrjährige Bauten in ein Jahr zu schreiben. Von ihm
    # kommt deshalb nur die Zahl der Vorhaben.
    auszahlung = next(
        (r["amount"] for r in store.get_finanzhaushalt_investitionen()
         if r["plan_budget_year"] == year and r["year"] == year
         and r["role"] == "total_out_capital"), None)
    investments = None
    if auszahlung is not None:
        investments = {
            "payments": auszahlung,
            "measures": len(store.get_investitionsmassnahmen(year=year, level="measure")),
        }

    stellen: dict[tuple[int, str], float] = {
        (r["budget_year"], r["part"]): r["positions_planned"]
        for r in store.get_stellenplan(kind="total")
        if r["budget_year"] in (year, previous_year)}
    staff = [{"part": part, "positions": stellen[(year, part)],
              "previous_positions": stellen.get((previous_year, part))}
             for part in ("A", "B") if (year, part) in stellen] or None

    tarife = {r["key"]: r for r in store.get_gebuehrensaetze() if r["year"] == year}
    fees = [{"key": k, "label": tarife[k]["label"], "amount": tarife[k]["amount"],
             "unit": tarife[k]["unit"], "previous": tarife[k]["prior_year"]}
            for k in FEE_KEYS if k in tarife] or None

    return {"investments": investments, "staff": staff, "fees": fees}


def _security(store, document_id: int | None, year: int,
              posten: dict[int, dict]) -> dict | None:
    """Was der Entwurf zur Haushaltssicherung sagt (``budget_security``).

    Die beiden Dokumente liegen an derselben Vorlage wie der
    Gesamtergebnishaushalt, aus dem die Summen stammen."""
    if document_id is None or ITEM_RESULT not in posten:
        return None
    jahresergebnis = posten[ITEM_RESULT]["amount"] + (
        posten[ITEM_EXTRAORDINARY]["amount"] if ITEM_EXTRAORDINARY in posten else 0.0)
    return budget_security.overview(
        store.haushalt_entwurf_anlage(document_id, PREFACE_LABELS),
        store.haushalt_entwurf_anlage(document_id, CONCEPT_LABELS),
        year, jahresergebnis)


def overview(store, today: date | None = None) -> dict[str, Any]:
    """Alles, was die Übersicht für das Entwurfsjahr braucht.

    Ohne offenen Entwurf dieselbe Form mit ``year: None`` und leeren Listen —
    ein fehlender Schlüssel wäre für die Clients ein Fehler, kein „gibt es
    gerade nicht"."""
    leer: dict[str, Any] = {
        "year": None, "previous_year": None, "adopted_on": None, "source": None, "rows": [],
        "totals": None, "previous": None, "areas": [], "bridge": None,
        "movers": [], "outlook": [], "upcoming": [], "security": None,
        "investments": None, "staff": None, "fees": None}
    year = open_draft_year(store)
    if year is None:
        return leer
    posten = {r["nr"]: r for r in store.get_ergebnishaushalt(year, kind="budget")
              if r["plan_budget_year"] == year}
    totals = _totals(posten)
    if totals is None:
        return leer
    previous_year = year - 1
    previous = _previous(store, previous_year)
    zellen = store.budget_account_cells(year, [previous_year, year])
    areas = _areas(zellen, year, previous_year,
                   store.budget_account_area_names(previous_year),
                   store.sub_budget_printed_totals(year))

    # Die Zeilen in der Form des beschlossenen Plans (`years` der Übersicht):
    # Tafel, Gegenbalken und Bereichstabelle zeichnen sie ohne Sonderweg.
    quelle = store.get_herkunft([posten[ITEM_EXPENSES]["herkunft_id"]]) \
        if posten[ITEM_EXPENSES].get("herkunft_id") else []
    url = quelle[0].get("url") if quelle else None
    rows = [{"area": a["area"], "revenues": a["revenues"], "expenses": a["expenses"],
             "result": a["revenues"] - a["expenses"], "is_total": 0, "source_url": url}
            for a in areas]
    rows.append({"area": "Summe", **totals, "is_total": 1, "source_url": url})

    return {
        "year": year,
        "previous_year": previous_year,
        # Between the council's vote and the published plan lie about two months
        # (2026: 9 February and 17 April). The figures here stay those of the
        # draft for so long, but "not adopted yet" would be wrong.
        "adopted_on": store.budget_adopted_on(year),
        "source": ({"label": quelle[0].get("label"), "url": url,
                    "as_of": quelle[0].get("as_of")} if quelle else None),
        "rows": rows,
        "totals": totals,
        "previous": previous,
        "areas": areas,
        "bridge": (_bridge(posten, zellen, previous_year, totals, previous)
                   if previous else None),
        "movers": _movers(zellen, year, previous_year),
        "outlook": _outlook(store, year, previous_year, totals, previous),
        # Wo der Entwurf als Nächstes beraten wird — solange er offen ist, die
        # einzige Frage mit einem Datum.
        "upcoming": store.haushalt_entwurf_termine(
            year, (today or date.today()).isoformat())[:UPCOMING],
        "security": _security(store, quelle[0].get("document_id") if quelle else None,
                              year, posten),
        **_facts(store, year, previous_year),
    }
