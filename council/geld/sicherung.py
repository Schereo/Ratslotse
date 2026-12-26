"""Haushaltssicherung — reicht die Rücklage, und was folgt, wenn nicht?

Kann eine Stadt ihr geplantes Minus nicht mehr aus der Überschussrücklage
decken, gilt der Haushalt nicht als ausgeglichen, und sie muss nach § 110
NKomVG ein Haushaltssicherungskonzept aufstellen. Mit dem Entwurf 2027 ist das
in Oldenburg erstmals der Fall. Bis 11/2026 wusste die KI-Frage davon nichts:
„Muss Oldenburg in die Haushaltssicherung?" bekam Produktzeilen zur
„Sicherstellung Datenschutz" (das Wort „sicher" traf), „Reicht die Rücklage
der Stadt noch?" bekam gar keinen Baustein.

Der Baustein trägt, was die beiden Dokumente der Einbringungs-Vorlage selbst
sagen (``council/budget_security.py``): den wörtlichen Satz des Vorberichts,
seine Rechnung zur Rücklage und die Tabelle des Sicherungskonzepts — jede
Zahlengruppe nur, wenn sie aufgeht.

WAS JEDE ANTWORT MITFÜHREN MUSS, steht im Baustein-Kopf: Es ist der Stand
der Einbringung. Ob der Rat das Konzept beschließt und ob die
Kommunalaufsicht den Haushalt genehmigt, sagt diese Quelle nicht.

Die Rücklage der STADT ist gemeint. Die Rücklagen der Eigenbetriebe stehen in
deren Abschlüssen (Facette ``companies``).

ZWEI WEGE IN DEN BAUSTEIN. Wer nach der Haushaltssicherung fragt, bekommt
alles: Satz, Rechnung, Tabelle und die größten Maßnahmen. Wer nur fragt, ob
etwas teurer oder gekürzt wird („Wird die Grundsteuer erhöht?", „Werden die
Parkgebühren teurer?"), bekommt die Maßnahmen des Konzepts, die sein
Stichwort nennen — und nichts, wenn keine es tut. Ohne diesen zweiten Weg
wären die 42 Maßnahmen nur für den auffindbar, der das Wort
„Haushaltssicherung" schon kennt; die Volltextsuche reicht nicht bis zu ihnen
(``council/budget_security.py``, Modulkopf).
"""
from __future__ import annotations

import re

from council import budget_draft, geld
from council.store_basis import StoreBasis

NAME = "sicherung"

_HART = re.compile(
    r"haushaltssicherung|sicherungskonzept|konsolidierungskonzept|haushaltskonsolidierung|"
    r"\bhsk\b|haushaltsausgleich|ueberschussruecklage|kommunalaufsicht|"
    r"ungedeckt\w* fehlbetrag|"
    # Die Frage nach dem Sparen im Ganzen — ohne Gegenstand, an dem sich eine
    # einzelne Maßnahme erkennen ließe: Dann ist die ganze Liste die Antwort.
    r"sparmassnahme|sparpaket|sparliste|sparplan|sparkurs|konsolidierungsmassnahme|"
    r"\bwo [^.?!]{0,40}(?:spar|kuerz)|welche [^.?!]{0,30}(?:kuerzung|einsparung)|"
    # Die Rücklage — mit der Frage, ob sie reicht. „Rücklage" allein ist zu
    # breit (Rücklagen der Eigenbetriebe, Sonderrücklagen, Stiftungen).
    r"ruecklage\w*[^.?!]{0,50}(?:reich|aufgebraucht|aufgezehrt|noch|genug|wie lange)|"
    r"(?:reich|aufgebraucht|aufgezehrt|genug)\w*[^.?!]{0,50}ruecklage|"
    r"ersparte\w*[^.?!]{0,40}(?:stadt|reich|aufgebraucht)")


#: Die Frage, ob etwas teurer wird oder wegfällt. Sie allein füllt den
#: Baustein nicht — erst eine Maßnahme, die das Stichwort der Frage nennt.
_WEICH = re.compile(
    r"erhoeh|anheb|angehoben|teurer|verteuer|kuerz|gestrichen|streich|einspar|"
    r"\bspar(?:en|t|massnahme|paket|liste|plan|kurs)|wegfall|wegfaell|faellt [^.?!]{0,30}weg")

#: Wie viele Maßnahmen der volle Baustein nennt (die größten des Entwurfsjahres).
MASSNAHMEN = 10
#: Wörter, die in fast jedem Maßnahmennamen stehen und deshalb nichts finden.
_LEER = frozenset(("anpassung", "erhoehung", "reduzierung", "kuerzung", "streichung",
                   "ansatz", "ansatzes", "bereich", "stadt", "oldenburg", "gebuehr",
                   "haushalt", "massnahme", "massnahmen", "kosten"))


def recognize(text: str, typ: str, facets: set[str]) -> bool:
    """Die Wörter der Haushaltssicherung ziehen immer. „Erhöht", „gestrichen"
    und „teurer" nur, wenn die Frage schon eine Geldfrage ist — „Wurde die
    Fassade gestrichen?" fasst den Haushalt nicht an."""
    if _HART.search(text):
        return True
    return bool(_WEICH.search(text)) and (bool(facets) or typ == "money")


def _stichwoerter(terms: list[str]) -> list[str]:
    """Die Wörter der Frage, an denen eine Maßnahme zu erkennen ist: ab fünf
    Buchstaben, ohne die Auslöser selbst („erhöht") und ohne Allerweltswörter
    der Liste („Anpassung")."""
    aus = []
    for wort in geld.falte(" ".join(terms or [])).split():
        if len(wort) < 5 or wort in _LEER or _WEICH.search(wort) or _HART.search(wort):
            continue
        # Sechs Zeichen: „Zuschüsse" (zuschuesse) muss „Zuschusses" finden,
        # „Parkgebühren" die „Parkgebühr".
        aus.append(wort[:6])
    return aus


def _passend(measures: list[dict], terms: list[str]) -> list[dict]:
    stichwoerter = _stichwoerter(terms)
    return [m for m in measures
            if any(w in geld.falte(m["label"]) for w in stichwoerter)]


class Store(StoreBasis):
    """Mixin für ``CouncilStore`` — die Haushaltssicherung für den Prompt."""

    def sicherung_context(self, terms: list[str], year: int | None = None) -> dict | None:
        """Was der offene Entwurf zur Haushaltssicherung sagt — ``None``,
        wenn es keinen gibt oder sein Vorbericht sie nicht nennt.

        Ein gefragtes Jahr filtert hier NICHT: Die Haushaltssicherung ist
        eine Lage über mehrere Jahre (das Konzept reicht bis 2030), und
        „Ist Oldenburg 2028 noch in der Haushaltssicherung?" meint dieselbe
        Quelle."""
        d = budget_draft.overview(self)  # type: ignore[arg-type]
        s = d.get("security")
        if d["year"] is None or not s:
            return None
        alle = (s["concept"] or {}).get("measures") or []
        passend = _passend(alle, terms)
        # `terms` sind die Wörter der Frage (bzw. ihrer Expansion) — an ihnen
        # entscheidet sich, welcher der beiden Wege gemeint ist.
        voll = bool(_HART.search(geld.falte(" ".join(terms or []))))
        if not voll and not passend:
            # Nur „wird etwas teurer?" — und keine Maßnahme nennt das
            # Stichwort: Dann hat diese Quelle zur Frage nichts zu sagen.
            return None
        # Die passenden zuerst, dann die größten des Entwurfsjahres.
        rest = sorted((m for m in alle if m not in passend),
                      key=lambda m: -m["amounts"][0]["amount"])
        gezeigt = (passend + rest)[:max(MASSNAHMEN, len(passend))] if voll else passend
        return {"year": d["year"], "full": voll, "adopted_on": d.get("adopted_on"),
                "statement": s["statement"], "source": s["source"],
                "reserve": s["reserve"] if voll else None,
                "concept": ({"source": s["concept"]["source"],
                             "years": s["concept"]["years"] if voll else []}
                            if s["concept"] else None),
                "measures": gezeigt[:MASSNAHMEN * 2], "measures_total": len(alle)}


_ART = {"revenue": "Mehrertrag", "expense": "weniger Aufwand",
        "receipts": "mehr Einzahlungen (Investitionen)",
        "payments": "weniger Auszahlungen (Investitionen)"}


def _massnahme(m: dict) -> str:
    """Eine Maßnahme als EIGENE Zeile, nicht eingerückt: Sie trägt vier Jahre,
    und eine eingerückte Zeile läse das Modell als Aufschlüsselung der Zeile
    darüber (``tests/test_geld_gliederung.py``, Regel 4)."""
    werte = ", ".join(f"{a['year']} {geld.de_betrag(a['amount'])}" for a in m["amounts"])
    jahre = f"{m['amounts'][0]['year']} bis {m['amounts'][-1]['year']}" if m["amounts"] else ""
    return (f"- Maßnahme „{m['label']}“ ({m['code']}, {_ART.get(m['kind'], m['kind'])}), "
            f"je Jahr {jahre}: {werte}")


def block(data: dict | None) -> str:
    if not data or not data.get("statement"):
        return ""
    j = data["year"]
    liste = data.get("measures") or []
    # The council adopts the concept together with the budget.
    tag = geld.de_tag(data.get("adopted_on"))
    if not data.get("full"):
        if not liste:
            return ""
        k = data.get("concept") or {}
        return (f"\nMASSNAHMEN AUS DEM HAUSHALTSSICHERUNGSKONZEPT AB {j} — VORSCHLÄGE der "
                "Verwaltung, Stand der Einbringung:\n"
                + (f"Der Rat hat den Haushalt {j} am {tag} beschlossen; ob mit genau diesen "
                   "Maßnahmen, steht hier nicht. " if tag else
                   "Der Rat hat darüber NOCH NICHT beschlossen. ")
                + "Schreibe „die Verwaltung schlägt vor“, nie „wird erhöht“ oder\n"
                "„wird gestrichen“. Der Betrag ist die erwartete Verbesserung je Jahr. Jahr immer "
                "nennen, NIE mit [id]"
                f"{geld.beleg_text({'label': (k.get('source') or {}).get('label')})}:\n"
                f"- Zur Frage passen {len(liste)} von "
                f"{data.get('measures_total') or len(liste)} Maßnahmen des Konzepts.\n"
                + "\n".join(_massnahme(m) for m in liste) + "\n")
    z = [f"- Wörtlich aus dem Vorbericht zum Entwurf {j}: „{data['statement']}“"]
    r = data.get("reserve")
    if r:
        vj = r["forecast_year"]
        stand = r["remaining_as_of"]
        z += [
            f"- Überschussrücklage Ende {vj - 1}: {geld.de_mio(r['amount'])}",
            f"- erwarteter Fehlbedarf {vj} (Prognose der Verwaltung): {geld.de_mio(r['forecast_deficit'])}",
            f"- verbleibende Rücklage am {stand[8:10]}.{stand[5:7]}.{stand[:4]}: "
            f"{geld.de_mio(r['remaining'])}",
            f"- Fehlbedarf {j} im Entwurf (Jahresergebnis, mit außerordentlichem Ergebnis): "
            f"{geld.de_mio(r['draft_deficit'])}",
            f"- ungedeckter Fehlbetrag {j} (NICHT durch die Rücklage gedeckt): "
            f"{geld.de_mio(r['uncovered'])}",
        ]
    k = data.get("concept")
    if k and k.get("years"):
        z.append("- Haushaltssicherungskonzept — die Maßnahmen sind im Entwurf noch NICHT "
                 "eingerechnet:")
        z += [f"  - {y['year']}: Fehlbedarf laut Entwurf {geld.de_mio(-y['deficit'])}, "
              f"Maßnahmen des Konzepts {y['year']} {geld.de_mio(y['relief'])}, "
              f"Fehlbedarf {y['year']} danach {geld.de_mio(-y['deficit_after'])}"
              for y in k["years"]]
    if liste:
        z.append(f"- Es folgen die {len(liste)} größten von "
                 f"{data.get('measures_total') or len(liste)} Maßnahmen des Konzepts — "
                 "VORSCHLÄGE der Verwaltung, der Betrag ist die erwartete Verbesserung je Jahr.")
        z += [_massnahme(m) for m in liste]
    quelle = data.get("source") or {}
    beleg = geld.beleg_text({"label": quelle.get("label")})
    konzept = (f"; Tabelle: {k['source']['label']}" if k and k.get("source", {}).get("label") else "")
    return (f"\nHAUSHALTSSICHERUNG AB {j} — aus dem Vorbericht zum Haushaltsentwurf {j} und dem "
            "Haushaltssicherungskonzept,\nStand der Einbringung: "
            + (f"Der Rat hat den Haushalt am {tag} beschlossen; seine Änderungen stehen hier nicht. "
               if tag else "Der Rat hat weder Haushalt noch Konzept beschlossen. ")
            + "Bedeutung: Reicht die\nÜberschussrücklage nicht mehr, um ein "
            "geplantes Minus zu decken, muss die Stadt nach § 110 NKomVG ein\n"
            "Haushaltssicherungskonzept aufstellen — einen Plan, wie der Haushalt wieder "
            "ausgeglichen wird. Der Rat\nbeschließt es mit dem Haushalt, danach geht beides an "
            "die Kommunalaufsicht. Alle Beträge sind die der\nDokumente; Jahr immer nennen, "
            f"NIE mit [id]{beleg}{konzept}:\n" + "\n".join(z) + "\n")


FACETTE = geld.Facette(
    name=NAME, methode="sicherung_context", erkennen=recognize, block=block,
    mixin=Store, rang=53, grenze=4200,
    probefrage="Muss Oldenburg in die Haushaltssicherung?")
