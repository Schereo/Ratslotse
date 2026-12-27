"""Der Haushaltsentwurf — das Jahr, über das gerade entschieden wird.

Zwischen Einbringung (Herbst) und Genehmigung (Frühjahr) gibt es für das
kommende Jahr nur den Entwurf der Verwaltung. Die alten Facetten kennen ihn
nur stückweise: ``plan`` sagt „für 2027 liegt diese Quelle nicht vor" (sie
liest den BESCHLOSSENEN Plan), ``ansatz`` nennt einzelne Posten. Gemessen am
29.11.2026: „Wie hoch ist das Defizit im Haushalt 2027?" bekam 4.262 Zeichen
Vollzug 2026 und Jahresabschluss 2025 — und die Zahl 172,7 Mio. € nicht.
„Warum fehlt der Stadt 2027 so viel Geld?" bekam gar nichts.

Dieser Baustein ist die Auswertung, die auch die Übersicht ``/haushalt``
zeigt (``council/budget_draft.py``): die Summen des Entwurfs, der beschlossene
Plan des Vorjahres daneben, woran die Veränderung liegt, die Bereiche und
Konten mit der größten Bewegung, der Ausblick der Finanzplanung und die
nächsten Beratungen.

ZWEI DINGE MUSS JEDE ANTWORT MITFÜHREN, und beide stehen im Baustein:

* **Es ist ein Entwurf.** Der Rat hat nicht beschlossen; in den Beratungen
  ändert sich der Plan (2026: um rund 20 Mio. € im Saldo).
* **Die Veränderungen je Teilhaushalt sind nicht immer mehr oder weniger
  Geld.** Wechselt eine Aufgabe den Teilhaushalt (2027: der Sport), steht der
  frühere Name dabei.

Nennt die Frage ein ANDERES Jahr als das des Entwurfs, schweigt die Facette:
„Wie hoch war das Defizit 2025?" ist eine Frage an den Jahresabschluss.
"""
from __future__ import annotations

import re

from council import budget_draft, geld
from council.store_basis import StoreBasis

NAME = "entwurf"

_HART = re.compile(
    r"haushaltsentwurf|verwaltungsentwurf|etatentwurf|"
    r"entwurf\w* [^.?!]{0,30}haushalt|haushalt\w* [^.?!]{0,30}entwurf")
#: Die Frage nach der LAGE des Stadthaushalts. Ein Defizit braucht dafür den
#: Haushalt, die Stadt oder Oldenburg im selben Satz — „Wie hoch ist das
#: Defizit des Klinikums?" ist eine Frage an eine andere Quelle.
_LAGE = re.compile(
    r"(?:defizit|fehlbetrag|fehlbedarf|\bminus)[^.?!]{0,60}(?:haushalt|\bstadt\b|oldenburg)|"
    r"(?:haushalt|\bstadt\b|oldenburg)[^.?!]{0,60}(?:defizit|fehlbetrag|fehlbedarf|\bminus\b)|"
    r"haushaltsloch|loch im haushalt|haushaltslage|finanzlage|"
    r"fehlt der stadt|stadt [^.?!]{0,30}(?:pleite|kein geld)")

#: Die Schritte der Brücke, wie der Baustein sie nennt (Schlüssel aus
#: ``budget_draft.BRIDGE_STEPS``).
_SCHRITT = {
    "taxes": "Steuern", "grants": "Zuweisungen", "reimbursements": "Kostenerstattungen",
    "other_revenues": "übrige Erträge", "staff": "Personal",
    "transfers": "Transferaufwendungen (Sozialleistungen, Zuschüsse)",
    "goods_services": "Sach- und Dienstleistungen", "other_expenses": "übrige Aufwendungen",
}
_ART = {"actual": "Ist", "plan": "beschlossener Plan", "draft": "Entwurf",
        "financial_plan": "Finanzplanung"}

#: Wie viele Bereiche der Baustein nennt — die mit der größten Bewegung.
BEREICHE = 6


def recognize(text: str, typ: str, facets: set[str]) -> bool:
    return bool(_HART.search(text) or _LAGE.search(text))


class Store(StoreBasis):
    """Mixin für ``CouncilStore`` — der offene Entwurf für den Prompt."""

    def entwurf_context(self, terms: list[str], year: int | None = None) -> dict | None:
        """Die Auswertung des offenen Entwurfs — ``None``, wenn es keinen gibt
        oder die Frage ein anderes Jahr meint."""
        d = budget_draft.overview(self)  # type: ignore[arg-type]
        if d["year"] is None or (year is not None and year != d["year"]):
            return None
        zeilen = {r["nr"]: r for r in self.get_ergebnishaushalt(d["year"], kind="budget")  # type: ignore[attr-defined]
                  if r["plan_budget_year"] == d["year"]}
        posten = [zeilen[budget_draft.ITEM_EXPENSES]] if budget_draft.ITEM_EXPENSES in zeilen else []
        # Das JAHRESERGEBNIS (ordentlich plus außerordentlich) — die Zahl, die
        # Vorbericht und Presse nennen (2027: −170,1 gegen −172,7 ordentlich).
        # Fehlt sie im Baustein, hält das Modell eine der beiden für falsch.
        ao = zeilen.get(budget_draft.ITEM_EXTRAORDINARY)
        return {
            "year": d["year"], "previous_year": d["previous_year"], "adopted_on": d["adopted_on"],
            "totals": d["totals"], "previous": d["previous"],
            "annual_result": (d["totals"]["result"] + ao["amount"]) if ao else None,
            "bridge": d["bridge"], "areas": d["areas"], "movers": d["movers"],
            "outlook": d["outlook"], "upcoming": d["upcoming"],
            "beleg": self._beleg(posten[0]["herkunft_id"]) if posten else None,  # type: ignore[attr-defined]
        }


def _mit_vorzeichen(euro: float) -> str:
    return ("+" if euro > 0 else "") + geld.de_mio(euro)


def block(data: dict | None) -> str:
    if not data or not data.get("totals"):
        return ""
    j, v = data["year"], data["previous_year"]
    t, p = data["totals"], data.get("previous")
    z = [f"- Erträge {j} (Entwurf): {geld.de_mio(t['revenues'])}",
         f"- Aufwendungen {j} (Entwurf): {geld.de_mio(t['expenses'])}",
         f"- ordentliches Ergebnis {j} (Entwurf): {geld.de_mio(t['result'])}"
         + (" — ein Minus" if t["result"] < 0 else "")]
    if data.get("annual_result") is not None:
        z.append(f"- Jahresergebnis {j} (Entwurf; ordentliches plus außerordentliches Ergebnis — "
                 f"diese Zahl nennt der Vorbericht): {geld.de_mio(data['annual_result'])}")
    if p:
        z.append(f"- Zum Vergleich der BESCHLOSSENE Plan {v}: Erträge {geld.de_mio(p['revenues'])}, "
                 f"Aufwendungen {geld.de_mio(p['expenses'])}, Ergebnis {geld.de_mio(p['result'])}")
    if data.get("bridge"):
        z.append(f"- Woran die Veränderung von {v} auf {j} liegt (Wirkung auf das Ergebnis; "
                 "plus verbessert es, minus verschlechtert es):")
        z += [f"  - {_SCHRITT.get(s['key'], s['key'])} {j} gegenüber {v}: {_mit_vorzeichen(s['change'])}"
              for s in data["bridge"]["steps"] if abs(s["change"]) >= 50_000]
    bereiche = sorted((a for a in data.get("areas") or [] if a.get("previous_expenses") is not None),
                      key=lambda a: -abs(a["expenses"] - a["previous_expenses"]))[:BEREICHE]
    if bereiche:
        z.append("- Teilhaushalte mit der größten Veränderung der Aufwendungen:")
        for a in bereiche:
            frueher = (f" — hieß {v} noch „{a['previous_area']}“: Der Zuschnitt hat sich geändert, "
                       "die Veränderung ist nicht nur mehr oder weniger Geld"
                       if a.get("previous_area") else "")
            z.append(f"  - {a['area']}, Aufwendungen {v} und {j}: "
                     f"{v} {geld.de_mio(a['previous_expenses'])}, "
                     f"{j} {geld.de_mio(a['expenses'])}{frueher}")
    if data.get("movers"):
        z.append("- Einzelne Konten mit der größten Veränderung (über die ganze Stadt):")
        for m in data["movers"]:
            art = "Ertrag" if m["kind"] == "revenue" else "Aufwand"
            z.append(f"  - {m['label']} ({art}), {v} und {j}: "
                     f"{v} {geld.de_mio(m['previous'] or 0.0)}, "
                     f"{j} {geld.de_mio(m['amount'] or 0.0)}")
    reihe = [o for o in data.get("outlook") or [] if o["kind"] == "financial_plan"]
    if reihe:
        z.append("- Finanzplanung desselben Entwurfs (Ausblick, kein Haushaltsansatz):")
        z += [f"  - ordentliches Ergebnis {o['year']} ({_ART[o['kind']]}): {geld.de_mio(o['result'])}"
              for o in reihe]
    if data.get("upcoming"):
        z.append("- Nächste Beratungen des Entwurfs: " + "; ".join(
            f"{t_['date'][8:10]}.{t_['date'][5:7]}.{t_['date'][:4]} {t_['committee']}"
            for t_ in data["upcoming"]))
    if data.get("adopted_on"):
        stand = (f"Der Rat hat den Haushalt {j} am {geld.de_tag(data['adopted_on'])}\nBESCHLOSSEN; der "
                 "beschlossene Plan mit den Änderungen des Rates liegt hier noch nicht vor.\nDie Zahlen "
                 "unten sind also die des Entwurfs: Sag beides dazu.")
    else:
        stand = ("Der Rat hat ihn NOCH NICHT\nbeschlossen und kann ihn ändern: Schreibe „Entwurf“ "
                 "und „plant die Verwaltung“, nie „beschlossen“.")
    return (f"\nHAUSHALTSENTWURF {j} — der Entwurf der VERWALTUNG, Stand der Einbringung. {stand}\n"
            "Das ordentliche Ergebnis ist das, was die "
            f"Haushaltsseite zeigt. Jahr immer nennen, NIE mit [id]{geld.beleg_text(data.get('beleg'))}:\n"
            + "\n".join(z) + "\n")


FACETTE = geld.Facette(
    name=NAME, methode="entwurf_context", erkennen=recognize, block=block,
    mixin=Store, rang=54, grenze=3600,
    probefrage="Was steht im Haushaltsentwurf?")
