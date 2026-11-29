"""Die Schulstatistik — Schüler*innen und Klassen je Schule.

``council_school_stats`` (Statistisches Jahrbuch, Kapitel 05; Quelle laut
Tabelle: Amt für Schule und Bildung, Schulstatistik) trägt je Schule und
Schuljahr die Zahl der Schüler*innen und der Klassen; dazu der Standort aus dem
Open-Data-Datensatz „Schulstandorte". Gefragt wird sie als Zählfrage: „Wie viele
Schüler*innen hat die Grundschule Nadorst?", „Wie haben sich die Schülerzahlen
der IGS Flötenteich entwickelt?".

**Die Auslöser sind eng, und das ist der wichtigere Teil.** „Schule" steht in
sehr vielen Ratsfragen — „Was wurde zur Sanierung der Grundschule X
beschlossen?" darf den Baustein NICHT ziehen: Er kostet Platz im Prompt und
legt dem Modell Zahlen nahe, nach denen niemand gefragt hat. Ausgelöst wird
nur bei einer Zähl- oder Größenfrage (Schülerzahl, „wie viele Schüler",
Klassen, Zügigkeit, „wie groß ist die Schule"). Welche Schule gemeint ist,
entscheidet die Store-Methode an den Begriffen — die Facette selbst kennt
nur den Anlass.

**Was der Baustein ausdrücklich NICHT hergibt:** eine Zügigkeit (die Quelle
nennt Klassen insgesamt, nicht je Jahrgang), eine Prognose, und für ältere
Schuljahre mehr, als das Archiv gesichert hat. Jede Ausgabe des Jahrbuchs führt
je Schule nur das aktuelle Schuljahr — die Reihe je Schule wächst mit den
Ausgaben (s. ``council/schulstatistik.py``). Der Baustein sagt das.
"""
from __future__ import annotations

import re
import sqlite3

from council import geld, schulstatistik as ss
from council.store_basis import StoreBasis
from kern.dbfehler import tabelle_fehlt

NAME = "schools"

# --- Auslöser ---------------------------------------------------------------

#: Zählen: Schülerzahl, „wie viele Schüler“, „Anzahl der Schüler“. Auf dem
#: gefalteten Wortlaut: „Schüler*innen" ist dort „schueler innen".
_ZAEHLEN_SCHUELER = re.compile(
    r"\bschueler(?: ?innen)?zahl\w*|"
    r"\b(?:anzahl|zahl) (?:der|an|von) (?:\w+ ){0,2}?(?:schueler(?: innen)?|"
    r"schuelerinnen|schulkinder|grundschueler\w*)\b|"
    r"\bwie ?viele (?:\w+ ){0,3}?(?:schueler(?: innen)?|schuelerinnen|"
    r"grundschueler\w*|schulkinder|gymnasiasten)\b|"
    r"\bwie ?viele (?:kinder|jugendliche) (?:gehen|besuchen|lernen)\b[^.?!]{0,50}"
    r"\b(?:schule|grundschule|gymnasium|oberschule|gesamtschule|igs)\b")

#: Klassen und Zügigkeit — nur zusammen mit einem Schulwort, sonst ist
#: „wie viele Klassen" auch eine Frage nach dem Musikunterricht.
_KLASSEN = re.compile(
    r"\bklassenzahl\w*|\bklassenstaerke\b|\bklassengroesse\w*|\bzuegig\w*|"
    r"\bwie ?viele (?:\w+ ){0,2}?klassen\b|\bwie ?viele zuege\b")
_SCHULWORT = re.compile(
    r"gymnasi|\b(?:grundschul|oberschul|gesamtschul|berufsschul|foerderschul|"
    r"schule\b|schulen\b|igs\b|bbs\b|obs\b|waldorf|kolleg|bztg|oberstufe)")

#: Größe: „Wie groß ist die Grundschule …?“ — und nicht das Grundstück, das
#: Gebäude oder die Sanierung, die dieselben Wörter tragen.
_GROESSE = re.compile(
    r"\bwie gross (?:ist|sind|war) (?:die|der|das|eine|ein) (?:\w+ ){0,4}?"
    r"(?:schule|grundschule|gymnasium|oberschule|gesamtschule|igs|bbs|berufsschule)\b")
_GROESSE_NICHT = re.compile(
    r"grundstueck|flaeche|gebaeude|sanierung|neubau|turnhalle|sporthalle|mensa|"
    r"schulhof|kosten|investition|bauvorhaben|erweiterung")


def recognize(text: str, typ: str, facets: set[str]) -> bool:
    if _ZAEHLEN_SCHUELER.search(text):
        return True
    if _KLASSEN.search(text) and _SCHULWORT.search(text):
        return True
    return bool(_GROESSE.search(text) and not _GROESSE_NICHT.search(text))


# --- Welche Schule ist gemeint ----------------------------------------------

#: Wortanfänge der Schulform, gefaltet.
_FORMWORT: tuple[tuple[str, str], ...] = (
    ("grundschul", "primary"), ("grundschueler", "primary"),
    ("gymnasi", "academic"), ("oberschul", "lower_secondary"),
    ("gesamtschul", "comprehensive"), ("igs", "comprehensive"),
    ("foerderschul", "special_needs"),
    ("berufsbildend", "vocational"), ("berufsschul", "vocational"), ("bbs", "vocational"),
)

#: Mehr als so viele Schulen auf einmal sind keine Antwort, sondern eine Liste.
_MAX_SCHULEN = 4


def _worte(terms: list[str]) -> list[str]:
    aus: list[str] = []
    for t in terms:
        aus += geld.falte(t).split()
    return aus


def schulen_in(terms: list[str]) -> list[ss.Schule]:
    """Die Schulen der Liste, die in den Begriffen vorkommen — mit der
    Schulform als Weiche, wenn die Frage eine nennt („Grundschule Eversten“
    ist nicht das Gymnasium Eversten)."""
    worte = _worte(terms)
    text = " " + " ".join(worte) + " "
    treffer: list[ss.Schule] = []
    for s in ss.SCHULEN:
        for key in s.schluessel:
            gefunden = f" {key} " in text
            if not gefunden and " " not in key and len(key) >= 6:
                # „Nadorster Grundschule“, „Osternburger Oberschule“.
                gefunden = any(w.startswith(key) and len(w) <= len(key) + 3 for w in worte)
            if gefunden:
                treffer.append(s)
                break
    formen = formen_in(terms)
    if treffer and formen:
        engere = [s for s in treffer if s.form in formen]
        if engere:
            treffer = engere
    return treffer[:_MAX_SCHULEN]


def formen_in(terms: list[str]) -> list[str]:
    aus: list[str] = []
    for w in _worte(terms):
        for anfang, form in _FORMWORT:
            if w.startswith(anfang) and form not in aus:
                aus.append(form)
    return aus


# --- Store ------------------------------------------------------------------

class Store(StoreBasis):
    """Mixin für ``CouncilStore``."""

    def schools_context(self, terms: list[str], year: int | None = None) -> dict | None:
        try:
            stats = [dict(r) for r in self._conn.execute(
                "SELECT slug, year, name, form, pupils, classes, table_no, herkunft_id "
                "FROM council_school_stats ORDER BY slug, year")]
            formen = [dict(r) for r in self._conn.execute(
                "SELECT form, year, pupils, classes, table_no, herkunft_id "
                "FROM council_school_forms ORDER BY form, year")]
        except sqlite3.OperationalError as fehler:
            if not tabelle_fehlt(fehler):
                raise
            return None
        if not stats and not formen:
            return None
        jahre = sorted({s["year"] for s in stats} | {f["year"] for f in formen})
        # Das gefragte Jahr ist ein KALENDERjahr aus der Frage; es zählt als
        # Schuljahresbeginn („2024" = 2024/25). Fehlt es, kommt das jüngste —
        # und der Baustein sagt das.
        aktuell = year if year in jahre else jahre[-1]
        schulen = schulen_in(terms)
        out: dict = {"year": aktuell, "asked_year": year, "years": jahre,
                     "mode": "overview", "schools": [], "forms": []}

        def beleg(hid):
            return self._beleg(hid)

        def form_zeile(form: str, jahr: int | None = None) -> dict | None:
            reihe = [f for f in formen if f["form"] == form]
            if not reihe:
                return None
            jahr = jahr if jahr is not None else aktuell
            return {"form": form, "label": ss.FORMEN_PLURAL[form],
                    "series": [{"year": f["year"], "pupils": f["pupils"],
                                "classes": f["classes"]} for f in reihe],
                    "beleg": beleg(next((f["herkunft_id"] for f in reversed(reihe)
                                         if f["year"] == jahr), reihe[-1]["herkunft_id"]))}

        if schulen:
            out["mode"] = "schools"
            ganztag = {(r["slug"], r["year"]): dict(r) for r in self._conn.execute(
                "SELECT slug, year, pupils, ganztag_pupils, herkunft_id "
                "FROM council_school_ganztag")}
            for s in schulen:
                reihe = [x for x in stats if x["slug"] == s.slug]
                if not reihe:
                    continue
                jahr = aktuell if any(x["year"] == aktuell for x in reihe) else reihe[-1]["year"]
                jetzt = next(x for x in reihe if x["year"] == jahr)
                standorte = [dict(r) for r in self._conn.execute(
                    "SELECT site, address, herkunft_id FROM council_school_locations "
                    "WHERE slug = ? ORDER BY site", (s.slug,))]
                g = ganztag.get((s.slug, jahr))
                out["schools"].append({
                    "slug": s.slug, "name": s.name, "form": s.form,
                    "form_label": ss.FORMEN[s.form],
                    "year": jahr,
                    "asked_missing": bool(year) and not any(x["year"] == year for x in reihe),
                    "pupils": jetzt["pupils"], "classes": jetzt["classes"],
                    "series": [{"year": x["year"], "pupils": x["pupils"],
                                "classes": x["classes"]} for x in reihe],
                    "ganztag": g["ganztag_pupils"] if g else None,
                    "locations": [{"address": o["address"], "site": o["site"]}
                                  for o in standorte if o["address"]],
                    "location_beleg": beleg(standorte[0]["herkunft_id"]) if standorte else None,
                    "beleg": beleg(jetzt["herkunft_id"]),
                    "ganztag_beleg": beleg(g["herkunft_id"]) if g else None,
                })
            if out["schools"]:
                # Die Schulform daneben: Einordnung („von 6.059“) und, bei den
                # Grundschulen, die einzige echte Reihe der Quelle.
                for form in dict.fromkeys(s["form"] for s in out["schools"]):
                    z = form_zeile(form)
                    if z:
                        out["forms"].append(z)
                return out
            out["mode"] = "overview"

        gefragt = formen_in(terms)
        if gefragt:
            out["mode"] = "forms"
            for form in gefragt:
                verfuegbar = sorted({x["year"] for x in stats if x["form"] == form}
                                    | {f["year"] for f in formen if f["form"] == form})
                if not verfuegbar:
                    continue
                fy = year if year in verfuegbar else verfuegbar[-1]
                z = form_zeile(form, fy) or {
                    "form": form, "label": ss.FORMEN_PLURAL[form], "series": [],
                    "beleg": None}
                liste = [x for x in stats if x["form"] == form and x["year"] == fy]
                z["schools"] = [{"name": x["name"], "pupils": x["pupils"],
                                 "classes": x["classes"]} for x in liste]
                z["schools_year"] = fy
                z["years"] = verfuegbar
                z["asked_missing"] = bool(year) and year not in verfuegbar
                if liste:
                    z["pupils_sum"] = sum(x["pupils"] for x in liste)
                    z["classes_sum"] = sum(x["classes"] for x in liste)
                    z["beleg"] = z.get("beleg") or beleg(liste[0]["herkunft_id"])
                out["forms"].append(z)
            if out["forms"]:
                return out
        out["mode"] = "overview"
        # Die Übersicht nimmt ein Schuljahr, in dem ALLE Schulformen der
        # Übersichtstabelle stehen — sonst stünde unter „zusammen“ eine
        # Teilsumme.
        voll = [y for y in jahre
                if all(any(f["form"] == form and f["year"] == y for f in formen)
                       for form in ss.FORMEN_PLURAL if form != "vocational")]
        if voll:
            uebersicht = year if year in voll else voll[-1]
            out["year"] = uebersicht
            out["years"] = voll
            for form in ss.FORMEN_PLURAL:
                z = form_zeile(form, uebersicht)
                if z and any(p["year"] == uebersicht for p in z["series"]):
                    out["forms"].append(z)
        # Die Berufsbildenden Schulen stehen nicht in der Übersicht der
        # allgemeinbildenden Schulen — ihre Summe kommt aus den vier Schulen.
        bbs_jahr = out["year"]
        bbs = [x for x in stats if x["form"] == "vocational" and x["year"] == bbs_jahr]
        if len(bbs) == len(ss.schulen_der_form("vocational")):
            out["vocational"] = {"pupils": sum(x["pupils"] for x in bbs),
                                 "classes": sum(x["classes"] for x in bbs),
                                 "schools": len(bbs), "beleg": beleg(bbs[0]["herkunft_id"])}
        return out if (out["forms"] or out.get("vocational")) else None


# --- Baustein ---------------------------------------------------------------

#: Wo „Klassen“ mehr heißt als Klassen.
_KURSE = {"comprehensive", "academic", "vocational", "nonmunicipal"}


def sj(year: int) -> str:
    return ss.schuljahr_text(year)


def _je_klasse(pupils: int, classes: int) -> str:
    return f", Ø {geld.de_zahl(pupils / classes, 1)} je Klasse" if classes else ""


def _reihe(serie: list[dict], feld: str = "pupils") -> str:
    return ", ".join(f"{sj(p['year'])} {geld.de_zahl(p[feld])}" for p in serie)


def _fussnote(form: str) -> str:
    if form == "primary":
        return " (einschließlich Schulkindergärten)"
    if form in _KURSE:
        return " (in der Oberstufe rechnerische Kurse statt Klassen)"
    return ""


def _name(s: dict) -> str:
    """„Grundschule Nadorst (Grundschule)“ wäre doppelt gesagt."""
    erstes = s["form_label"].split()[0].lower()
    return s["name"] if erstes in s["name"].lower() else f"{s['name']} ({s['form_label']})"


def block(data: dict | None) -> str:
    if not data or not (data.get("schools") or data.get("forms") or data.get("vocational")):
        return ""
    zeilen: list[str] = []
    gezeigt: set[str] = set()

    def beleg(b: dict | None) -> str:
        """Jeder Beleg einmal je Baustein — die Chips unter der Antwort kommen
        ohnehin aus den Daten, und derselbe Satz sechsmal kostet Platz."""
        if not b or b.get("label") in gezeigt:
            return ""
        gezeigt.add(str(b.get("label")))
        return geld.beleg_text(b)

    def fehlt(asked: int | None, jahre: list[int], gezeigt_jahr: int, was: str) -> str:
        if not asked or asked in jahre:
            return ""
        bestand = (f"im Bestand: nur {sj(jahre[0])}" if jahre[0] == jahre[-1]
                   else f"im Bestand: {sj(jahre[0])}–{sj(jahre[-1])}")
        return (f"- Für das Schuljahr {sj(asked)} gibt es {was + ' ' if was else ''}keinen Wert "
                f"({bestand}); gezeigt wird {sj(gezeigt_jahr)} — sag das dazu.")

    if data["mode"] == "schools":
        for s in data["schools"]:
            if s.get("asked_missing"):
                zeilen.append(fehlt(data["asked_year"], [p["year"] for p in s["series"]],
                                    s["year"], f"für {s['name']}"))
            ort = ""
            if s["locations"]:
                ort = " Standort: " + "; ".join(o["address"] for o in s["locations"][:2]) + "."
            gt = (f", {geld.de_zahl(s['ganztag'])} im Ganztag "
                  f"({geld.de_prozent(s['ganztag'] / s['pupils'] * 100)})"
                  if s.get("ganztag") else "")
            zeilen.append(
                f"- {_name(s)}, Schuljahr {sj(s['year'])}: "
                f"{geld.de_zahl(s['pupils'])} Schüler*innen, {geld.de_zahl(s['classes'])} "
                f"Klassen{_je_klasse(s['pupils'], s['classes'])}{gt}"
                f"{_fussnote(s['form'])}.{ort}" + beleg(s.get("beleg")))
            if len(s["series"]) > 1:
                zeilen.append(f"  - Entwicklung (Schüler*innen): {_reihe(s['series'])}")
            else:
                zeilen.append("  - Eine Reihe über mehrere Schuljahre gibt es für diese "
                              "Schule noch nicht: Das Jahrbuch führt je Schule nur das "
                              "aktuelle Schuljahr.")
        for f in data["forms"]:
            letzte = f["series"][-1]
            zeilen.append(f"- {f['label']} zusammen, Schuljahr {sj(letzte['year'])}: "
                          f"{geld.de_zahl(letzte['pupils'])} Schüler*innen, "
                          f"{geld.de_zahl(letzte['classes'])} Klassen"
                          + beleg(f.get("beleg")))
            if len(f["series"]) > 1:
                zeilen.append(f"  - Entwicklung (Schüler*innen, {f['label']} zusammen): "
                              f"{_reihe(f['series'])}")
    elif data["mode"] == "forms":
        for f in data["forms"]:
            if f.get("asked_missing"):
                zeilen.append(fehlt(data["asked_year"], f["years"], f["schools_year"],
                                    f"für {f['label']}"))
            if f.get("pupils_sum") is not None:
                zeilen.append(
                    f"- {f['label']}, Schuljahr {sj(f['schools_year'])}: "
                    f"{geld.de_zahl(f['pupils_sum'])} Schüler*innen, "
                    f"{geld.de_zahl(f['classes_sum'])} Klassen an {len(f['schools'])} "
                    f"Schulen{_fussnote(f['form'])}" + beleg(f.get("beleg")))
                zeilen += [f"  - {x['name']}: {geld.de_zahl(x['pupils'])} Schüler*innen, "
                           f"{geld.de_zahl(x['classes'])} Klassen" for x in f["schools"]]
            if len(f["series"]) > 1:
                zeilen.append(f"  - Entwicklung (Schüler*innen, {f['label']} zusammen): "
                              f"{_reihe(f['series'])}")
    else:
        zeilen.append(fehlt(data["asked_year"], data["years"], data["year"], ""))
        for f in data["forms"]:
            p = next(p for p in f["series"] if p["year"] == data["year"])
            zeilen.append(f"- {f['label']}, Schuljahr {sj(p['year'])}: "
                          f"{geld.de_zahl(p['pupils'])} Schüler*innen, "
                          f"{geld.de_zahl(p['classes'])} Klassen" + beleg(f.get("beleg")))
        if data["forms"]:
            ps = [next(p for p in f["series"] if p["year"] == data["year"])
                  for f in data["forms"]]
            zeilen.append(f"- Allgemeinbildende Schulen zusammen, Schuljahr {sj(data['year'])}: "
                          f"{geld.de_zahl(sum(p['pupils'] for p in ps))} Schüler*innen, "
                          f"{geld.de_zahl(sum(p['classes'] for p in ps))} Klassen")
        v = data.get("vocational")
        if v:
            zeilen.append(f"- Berufsbildende Schulen (nicht in den Zahlen oben), Schuljahr "
                          f"{sj(data['year'])}: {geld.de_zahl(v['pupils'])} Schüler*innen, "
                          f"{geld.de_zahl(v['classes'])} Klassen an {v['schools']} Schulen"
                          + beleg(v.get("beleg")))
    zeilen = [z for z in zeilen if z]
    return ("\nSCHULSTATISTIK DER STADT (Statistisches Jahrbuch der Stadt Oldenburg, Kapitel "
            "05, Amt für Schule und Bildung — Schüler*innen und Klassen je Schule zu Beginn "
            "des Schuljahrs). Nutze das für „wie viele Schüler*innen/Klassen“. Eine "
            "Zügigkeit und eine Prognose nennt die Quelle NICHT — „Klassen“ sind alle "
            "Klassen der Schule, nicht je Jahrgang; sag das, wenn danach gefragt ist. Je "
            "Schule steht nur, was die gesicherten Ausgaben des Jahrbuchs hergeben. Nie mit "
            "[id] zitieren:\n" + "\n".join(zeilen) + "\n")


FACETTE = geld.Facette(
    name=NAME, methode="schools_context", erkennen=recognize, block=block,
    mixin=Store, rang=30,
    # Der größte Baustein ist die Liste aller 28 Grundschulen samt Beleg.
    grenze=3200,
    probefrage="Wie viele Schüler*innen hat die Grundschule Nadorst?",
)
