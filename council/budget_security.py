"""Haushaltssicherung — was Vorbericht und Sicherungskonzept selbst darüber sagen.

Reicht die Überschussrücklage nicht mehr, um das geplante Minus zu decken,
gilt der Haushalt nicht als ausgeglichen, und die Stadt muss nach § 110 NKomVG
ein **Haushaltssicherungskonzept** aufstellen. Mit dem Entwurf 2027 ist das in
Oldenburg zum ersten Mal der Fall (Tim, 24.11.2026: „das ist ein sehr
wichtiger Fakt"; 29.11.2026: „kannst du dazu noch was schreiben?").

Dieses Modul liest die Aussage und ihre Zahlen aus den beiden Dokumenten, die
der Einbringungs-Vorlage beiliegen — ohne Modell, und **ohne eigene Rechnung
an ihre Stelle zu setzen**:

* Der **Vorbericht** rechnet vor, warum die Rücklage nicht reicht: Bestand,
  erwartetes Minus des laufenden Jahres, Rest, ungedeckter Fehlbetrag.
* Das **Haushaltssicherungskonzept** nennt je Jahr das Defizit des Entwurfs,
  die vorgesehenen Maßnahmen und das Defizit danach — und in seiner Anlage 1
  jede einzelne Maßnahme mit ihrem Betrag je Jahr („Erhöhung der Grundsteuer",
  „Anpassung der allgemeinen Parkgebühren").

Warum nicht aus dem eigenen Bestand rechnen
-------------------------------------------
Naheliegend wäre: Rücklage aus der Bilanz (``council_reserves``) minus die
Fehlbeträge. Das ergibt für Ende 2025 aber 170,3 Mio. €, der Vorbericht nennt
197,8 — die Stadt nutzt eine Sonderregelung des Innenministeriums und weist
kriegsbedingte Fehlbeträge 2022–2025 gesondert aus, statt sie von der Rücklage
abzuziehen. Ob ein Haushalt als ausgeglichen gilt, entscheidet die Rechnung
der Stadt, nicht unsere; deshalb steht hier ihre.

Jede Zahlengruppe muss sich selbst bestätigen
---------------------------------------------
Aus Fließtext gelesene Zahlen sind die unsichersten im Bereich. Sie kommen nur
heraus, wenn sie aufgehen:

* **Vorbericht:** Bestand − erwartetes Minus = Rest, und Rest − Minus des
  Entwurfs = −ungedeckter Fehlbetrag (auf 0,15 Mio. €, die Rundung des
  Textes). Das Minus des Entwurfs kommt dabei aus dem Gesamtergebnishaushalt
  im Bestand — eine zweite, unabhängige Quelle.
* **Konzept:** je Jahr Erträge − Aufwand = Defizit, Ertrags- plus
  Aufwandsmaßnahmen = Konsolidierungsbetrag, Defizit + Betrag = Defizit
  danach — auf den Euro. Und das Defizit des Entwurfsjahres ist das des
  Gesamtergebnishaushalts.
* **Maßnahmen:** Die Maßnahmen jedes Abschnitts ergeben in jedem Jahr die
  Summenzeile des Abschnitts, und die beiden Abschnitte des
  Ergebnishaushalts ergeben die Maßnahmen-Zeilen der Tabelle. Gemessen am
  Konzept 2027: 42 Maßnahmen in vier Abschnitten, alle Summen auf den Euro.

Warum die Maßnahmen hier gelesen werden und nicht über die Volltextsuche
kommen: Von einer Anlage sind nur die ersten acht Abschnitte durchsuchbar
(``embeddings.ANLAGE_MAX_CHUNKS``). Die Maßnahmenliste beginnt auf Seite 12
von 73 — „Wird die Grundsteuer erhöht?" fand sie nicht.

Geht eine Gruppe nicht auf oder steht sie im Dokument eines späteren Jahres
anders da, fehlt sie in der Antwort. Der wörtliche Satz bleibt.
"""
from __future__ import annotations

import re

#: Der Satz, der es sagt. Dieselbe Regel wie ``budget_findings.notice`` (der
#: erste ganze Satz mit dem Wort); hier ohne dessen Modell-Abhängigkeiten, weil
#: dieser Weg in einer Web-Anfrage läuft.
_WORD = re.compile(r"Haushaltssicherung", re.I)
_SENTENCE_END = re.compile(r"(?<=[^\d\s][.!?])\s+(?=[A-ZÄÖÜ„])")
#: Eine Seiten- oder Fußnotenzahl zwischen zwei Sätzen („… aufgestellt. 7 Im
#: Haushaltsjahr …"). Der gespeicherte Volltext trägt keine Seitengrenzen; ohne
#: diesen Schnitt klebte der gesuchte Satz am nächsten Absatz und fiele als
#: zu lang durch — genau das passierte am Vorbericht 2027.
_PAGE_NO = re.compile(r"(?<=[^\d\s][.!?])\s+\d{1,3}\s+(?=[A-ZÄÖÜ„])")

#: „197,8 Millionen Euro" — die Schreibweise des Vorberichts.
_MIO = r"(\d{1,4}(?:,\d+)?) Millionen Euro"

_REMAINING = re.compile(
    r"verbleibt eine Überschussrücklage zum Stand (\d{1,2})\.(\d{1,2})\.(\d{4}) "
    r"in Höhe von " + _MIO)
_FORECAST = re.compile(r"prognostizierten Fehlbedarfs (\d{4}) von " + _MIO)
_UNCOVERED = re.compile(r"ungedeckter Fehlbetrag von (?:voraussichtlich )?" + _MIO)

#: Rundung des Fließtexts: eine Nachkommastelle in Mio. €, zweimal gerundet.
TOLERANCE_TEXT = 150_000.0
#: Die Tabelle des Konzepts rechnet auf den Euro.
TOLERANCE_TABLE = 1.0

#: Die Zeilen der Tabelle „Konsolidierungsvolumen" — Schlüssel und der Anfang
#: der Beschriftung im Dokument.
_ROWS = (
    ("revenues", "Erträge gemäß aktueller Haushaltsplanung"),
    ("expenses", "Aufwand gemäß aktueller Haushaltsplanung"),
    ("deficit", "aktuelles Defizit"),
    ("revenue_measures", "Maßnahmen zur Ertragsverbesserung"),
    ("expense_measures", "Maßnahmen zur Aufwandsverbesserung"),
    ("relief", "Konsolidierungsbetrag"),
    ("deficit_after", "Defizit nach Haushaltssicherungskonzept"),
)
_EURO = r"(-?\d{1,3}(?:\.\d{3})+|-?\d+)"

#: Die Abschnitte der Maßnahmenliste (Anlage 1) und was ihre Maßnahmen
#: verbessern: Erträge und Aufwendungen des Ergebnishaushalts, Ein- und
#: Auszahlungen des Finanzhaushalts (Investitionen).
_SECTIONS = {
    "Ertragsverbesserungen": "revenue",
    "Aufwandsverbesserungen": "expense",
    "Verbesserung Einzahlungen": "receipts",
    "Verbesserung Auszahlungen": "payments",
}
#: Eine Maßnahmennummer: „HSK27_20.40", „HSK27_40.4F".
_CODE = re.compile(r"^HSK\d{2}_[\w.]+$")
#: Eine Betragszeile der Liste: ganze Euro, Tausenderpunkte. Die Budget-Nummer
#: „20.3" in der Zeile davor trifft das nicht.
_AMOUNT_LINE = re.compile(r"^-?(?:\d{1,3}(?:\.\d{3})+|\d{1,3})$")
_LIST_START = "Gesamtübersicht - Ergebnishaushalt"
_LIST_END = re.compile(r"^Anlage 2\s*$", re.M)


def _flat(text: str | None) -> str:
    return " ".join((text or "").split())


def _mio(s: str) -> float:
    # Auf den Cent gerundet: 64,9 × 1.000.000 ergibt sonst 64900000.00000001.
    return round(float(s.replace(",", ".")) * 1_000_000, 2)


def statement(text: str | None) -> str | None:
    """Der erste ganze Satz, der die Haushaltssicherung nennt — wörtlich."""
    for sentence in _SENTENCE_END.split(_PAGE_NO.sub(" ", _flat(text))):
        sentence = sentence.strip()
        if _WORD.search(sentence) and 40 <= len(sentence) <= 400:
            return sentence
    return None


def reserve(text: str | None, draft_result: float) -> dict | None:
    """Die Rechnung des Vorberichts, warum die Rücklage nicht reicht.

    ``draft_result`` ist das Jahresergebnis des Entwurfs aus dem
    Gesamtergebnishaushalt (negativ bei einem Fehlbedarf) — die Gegenprobe
    aus einer zweiten Quelle. ``None``, wenn eine Zahl fehlt oder die Rechnung
    nicht aufgeht."""
    flach = _flat(text)
    rest, prognose, offen = (_REMAINING.search(flach), _FORECAST.search(flach),
                             _UNCOVERED.search(flach))
    if not (rest and prognose and offen):
        return None
    remaining, forecast, uncovered = _mio(rest.group(4)), _mio(prognose.group(2)), \
        _mio(offen.group(1))
    # Der Bestand steht im Satz davor („… rund 197,8 Millionen Euro"). Gesucht
    # wird die Zahl, die die Rechnung des Textes verlangt — steht sie nicht da,
    # rechnet der Text anders, als dieses Muster annimmt.
    amount = next((x for x in (_mio(m) for m in re.findall(_MIO, flach[:rest.start()][-900:]))
                   if abs(x - (remaining + forecast)) <= TOLERANCE_TEXT), None)
    if amount is None:
        return None
    if abs(remaining + draft_result + uncovered) > TOLERANCE_TEXT:
        return None
    return {
        "amount": amount,
        "forecast_year": int(prognose.group(1)),
        "forecast_deficit": forecast,
        "remaining": remaining,
        "remaining_as_of": f"{rest.group(3)}-{int(rest.group(2)):02d}-{int(rest.group(1)):02d}",
        "draft_deficit": -draft_result,
        "uncovered": uncovered,
    }


def concept(text: str | None, year: int, draft_result: float) -> list[dict] | None:
    """Die Tabelle des Sicherungskonzepts: je Jahr Defizit, Maßnahmen, Defizit
    danach. ``None``, wenn sie fehlt oder eine ihrer Rechnungen nicht aufgeht."""
    flach = _flat(text)
    kopf = re.search(r"((?:20\d\d ){2,6})" + re.escape(_ROWS[0][1]), flach)
    if not kopf:
        return None
    years = [int(y) for y in kopf.group(1).split()]
    if year not in years:
        return None
    n = len(years)
    rest = flach[kopf.start():]
    werte: dict[str, list[float]] = {}
    for key, label in _ROWS:
        # Zwischen Beschriftung und erster Zahl steht höchstens ihr Rest
        # („aktuelles Defizit - Jahresergebnis").
        m = re.search(re.escape(label) + r".{0,24}?\s" + r"\s+".join([_EURO] * n), rest)
        if not m:
            return None
        werte[key] = [float(g.replace(".", "")) for g in m.groups()]
    aus = []
    for i, y in enumerate(years):
        z = {k: v[i] for k, v in werte.items()}
        if (abs(z["revenues"] - z["expenses"] - z["deficit"]) > TOLERANCE_TABLE
                or abs(z["revenue_measures"] + z["expense_measures"] - z["relief"]) > TOLERANCE_TABLE
                or abs(z["deficit"] + z["relief"] - z["deficit_after"]) > TOLERANCE_TABLE):
            return None
        aus.append({"year": y, "deficit": z["deficit"],
                    "revenue_measures": z["revenue_measures"],
                    "expense_measures": z["expense_measures"],
                    "relief": z["relief"], "deficit_after": z["deficit_after"]})
    eigenes = next(z for z in aus if z["year"] == year)
    if abs(eigenes["deficit"] - draft_result) > TOLERANCE_TABLE:
        return None
    return aus


def measures(text: str | None, years: list[int]) -> tuple[list[dict], dict[str, list[float]]] | None:
    """Die einzelnen Maßnahmen der Anlage 1 und die Summen ihrer Abschnitte.

    Gelesen wird zeilenweise: Jede Maßnahme beginnt mit ihrer Nummer, darunter
    steht ihr Name (auch über mehrere Zeilen), darunter je Jahr ein Betrag.
    Hinter der letzten Maßnahme eines Abschnitts steht dessen Summe.

    ``None``, wenn die Liste fehlt oder ein Abschnitt nicht auf seine Summe
    aufgeht — eine Liste mit einer verlesenen Zeile ist schlechter als keine."""
    text = text or ""
    start = text.find(_LIST_START)
    if start < 0 or not years:
        return None
    ende = _LIST_END.search(text, start)
    lines = [z.strip() for z in text[start:ende.start() if ende else len(text)].split("\n")]
    lines = [z for z in lines if z]
    n = len(years)

    def betraege(ab: int) -> list[float] | None:
        stueck = lines[ab:ab + n]
        if len(stueck) < n or not all(_AMOUNT_LINE.match(z) for z in stueck):
            return None
        return [float(z.replace(".", "")) for z in stueck]

    aus: list[dict] = []
    summen: dict[str, list[float]] = {}
    kind: str | None = None
    i = 0
    while i < len(lines):
        z = lines[i]
        if z in _SECTIONS:
            kind = _SECTIONS[z]
        elif _CODE.match(z) and kind:
            j = i + 1
            label: list[str] = []
            while j < len(lines) and not _AMOUNT_LINE.match(lines[j]):
                label.append(lines[j])
                j += 1
            werte = betraege(j)
            if werte is None or not label:
                return None
            aus.append({"code": z, "label": " ".join(label), "kind": kind,
                        "amounts": [{"year": y, "amount": w} for y, w in zip(years, werte)]})
            i = j + n
            # Die Summe des Abschnitts: n Beträge, denen KEINE Maßnahme folgt —
            # sonst wären die nächsten drei Zeilen Dezernat, Amt und Budget
            # der nächsten Maßnahme.
            if not any(_CODE.match(x) for x in lines[i:i + 4]):
                summe = betraege(i)
                if summe is not None:
                    summen[kind] = summe
                    i += n
            continue
        i += 1
    if not aus:
        return None
    for k in {m["kind"] for m in aus}:
        if k not in summen:
            return None
        for idx in range(n):
            gerechnet = sum(m["amounts"][idx]["amount"] for m in aus if m["kind"] == k)
            if abs(gerechnet - summen[k][idx]) > TOLERANCE_TABLE:
                return None
    return aus, summen


def _quelle(row: dict) -> dict:
    return {"label": row.get("label"), "url": row.get("url"), "as_of": None}


def overview(preface: dict | None, concept_doc: dict | None, year: int,
             draft_result: float) -> dict | None:
    """Der Block für die Übersicht — oder ``None``, wenn der Vorbericht die
    Haushaltssicherung nicht nennt.

    ``preface`` und ``concept_doc`` sind Anlagen-Zeilen (``label``, ``url``,
    ``raw_text``) derselben Einbringungs-Vorlage."""
    satz = statement(preface.get("raw_text")) if preface else None
    if not preface or satz is None:
        return None
    jahre = concept(concept_doc.get("raw_text"), year, draft_result) if concept_doc else None
    liste: list[dict] = []
    if concept_doc and jahre:
        gelesen = measures(concept_doc.get("raw_text"), [z["year"] for z in jahre])
        # Die Liste muss zur Tabelle passen: Ihre beiden Abschnitte des
        # Ergebnishaushalts sind deren Maßnahmen-Zeilen. Sonst stammt sie aus
        # einem anderen Stand als die Tabelle — dann lieber ohne Liste.
        if gelesen and all(
                abs(gelesen[1].get(k, [0.0] * len(jahre))[i] - z[feld]) <= TOLERANCE_TABLE
                for i, z in enumerate(jahre)
                for k, feld in (("revenue", "revenue_measures"), ("expense", "expense_measures"))):
            liste = gelesen[0]
    return {
        "statement": satz,
        "source": _quelle(preface),
        "reserve": reserve(preface.get("raw_text"), draft_result),
        "concept": ({"source": _quelle(concept_doc), "years": jahre, "measures": liste}
                    if concept_doc and jahre else None),
    }
