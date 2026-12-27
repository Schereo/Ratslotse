"""Die Einwohnerzahl — der Nenner hinter jeder Pro-Kopf-Zahl.

``council_einwohner`` (aus dem Open-Data-Datensatz 1102, mit dem die Stadt
ihre Aufwendungen je Einwohner*in rechnet) trägt die Einwohnerzahl je Jahr
seit 2010. Die Facetten ``bilanz`` und ``vergleich`` rechnen damit; gefragt
wird sie auch für sich: „Wie viele Einwohner hat Oldenburg?“ — und die Antwort
kam bis 09/2026 aus dem Sitzungswissen, nicht aus einer Zahl.

Die Reihe ist die der Stadt (Melderegister zum Jahresende), nicht die
Fortschreibung des Landesamts — die beiden liegen ein paar Tausend
auseinander, und der Baustein sagt, welche das hier ist.
"""
from __future__ import annotations

import re
import sqlite3

from council import geld
from kern.dbfehler import tabelle_fehlt
from council.store_basis import StoreBasis

NAME = "population"

#: NICHT „pro Kopf": Die Schulden je Einwohner*in rechnet ``schulden`` selbst,
#: das Vermögen je Kopf ``bilanz`` — dort ist die Einwohnerzahl der Nenner,
#: nicht die Frage. Der Korpus pinnt „Wie viele Schulden hat die Stadt pro
#: Kopf?" auf ``schulden`` allein.
_EINWOHNER = re.compile(
    r"einwohner|einwohnerzahl|bevoelkerung|bevoelkerungszahl|"
    r"wie viele (?:menschen|leute|personen|buerger)[^.?!]{0,30}(?:leb|wohn)")


def _counted(row: dict) -> int:
    """The year at whose end the people were counted."""
    return row["year"] - 1


def recognize(text: str, typ: str, facets: set[str]) -> bool:
    return bool(_EINWOHNER.search(text))


class Store(StoreBasis):
    """Mixin für ``CouncilStore`` — die Reihe, jüngstes Jahr zuerst."""

    def population_context(self, terms: list[str], year: int | None = None) -> dict | None:
        try:
            rows = [dict(r) for r in self._conn.execute(
                "SELECT year, population, herkunft_id FROM council_einwohner ORDER BY year")]
        except sqlite3.OperationalError as fehler:
            if not tabelle_fehlt(fehler):
                raise
            return None
        if not rows:
            return None
        # ``year`` is the budget year; the count is that of 31.12. of the year
        # BEFORE (``haushalt.parse_einwohner``). Until 12/2026 the block called
        # the count of 31.12.2024 "Ende 2025". Asked for a year, the end of that
        # year is meant.
        gefragt = next((r for r in rows if year is not None and _counted(r) == year), None)
        juengst = rows[-1]
        fuenf = next((r for r in rows if r["year"] == juengst["year"] - 5), None)
        return {"latest": juengst, "asked": gefragt, "asked_year": year,
                "five_years_ago": fuenf, "series": rows[-6:], "series_from": _counted(rows[0]),
                "beleg": self._beleg(juengst.get("herkunft_id"))}


def block(data: dict | None) -> str:
    if not data or not data.get("latest"):
        return ""
    j = data["latest"]
    zeilen = [f"- Einwohner*innen am 31.12.{_counted(j)}: {geld.de_zahl(j['population'])} "
              f"(damit rechnet die Stadt im Haushaltsjahr {j['year']})"]
    if data.get("asked") and data["asked"]["year"] != j["year"]:
        a = data["asked"]
        zeilen.append(f"- Für das gefragte Jahr, am 31.12.{_counted(a)}: "
                      f"{geld.de_zahl(a['population'])}")
    elif data.get("asked_year") and not data.get("asked"):
        zeilen.append(f"- Für {data['asked_year']} gibt es keinen Wert in der Reihe "
                      f"({data['series_from']}–{_counted(j)}); sag das dazu.")
    if data.get("five_years_ago"):
        f = data["five_years_ago"]
        plus = j["population"] - f["population"]
        zeilen.append(f"- Fünf Jahre zuvor (31.12.{_counted(f)}): {geld.de_zahl(f['population'])} — "
                      f"{'plus' if plus >= 0 else 'minus'} {geld.de_zahl(abs(plus))} "
                      f"({geld.de_prozent(plus / f['population'] * 100)})")
    zeilen.append("- Reihe, je 31.12.: " + ", ".join(f"{_counted(r)} {geld.de_zahl(r['population'])}"
                                          for r in data["series"]))
    return ("\nEINWOHNERZAHL (Melderegister der Stadt, Stichtag 31.12., Open-Data-Datensatz "
            "1102 — die Zahl, mit der die Stadt ihre Pro-Kopf-Werte rechnet; die "
            "Fortschreibung des Landesamts liegt etwas darunter).\nNutze das für "
            "„wie viele Einwohner“ und als Nenner je Kopf. Nie mit [id] zitieren"
            + geld.beleg_text(data.get("beleg")) + ":\n" + "\n".join(zeilen) + "\n")


FACETTE = geld.Facette(
    name=NAME, methode="population_context", erkennen=recognize, block=block,
    mixin=Store, rang=20,
    # Vier Zeilen und ein Beleg: 824 Zeichen am Abzug vom 26.12.2026 gemessen.
    grenze=900,
    probefrage="Wie viele Einwohner hat Oldenburg?",
)
