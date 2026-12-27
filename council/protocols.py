"""Extract structured data from public council session protocols (Niederschriften).

A past session carries a "Protokoll (öffentlich)" PDF. We download it, pull the
text (PyMuPDF, ``council/anlagentext.py``) and ask an LLM to return structured decisions + attendance in one
call. Topic-matching is NOT done here — that is per-owner and lives in a later
phase; this module produces owner-agnostic facts only.
"""
from __future__ import annotations

import json
import logging
import os
import re
from types import SimpleNamespace

import requests
from bs4 import BeautifulSoup

from council import anlagentext, decision_text, ris
from kern import llm

BASE = ris.BASE  # die Adresse steht in council/ris.py
MODEL = os.environ.get("COUNCIL_PROTOCOL_MODEL", "deepseek/deepseek-v4-pro")
# Protocols run long; cap the input we feed the model (chars ≈ 0.3 tokens).
MAX_INPUT_CHARS = int(os.environ.get("COUNCIL_PROTOCOL_MAX_CHARS", "60000"))

logger = logging.getLogger("council.protocols")

_session = requests.Session()
_session.headers["User-Agent"] = "Mozilla/5.0"


#: „nichtöffentlich" in allen Schreibweisen, die im Ratsinfo vorkommen —
#: zusammen, mit Bindestrich, mit Leerzeichen. Ein solches Protokoll wollen wir
#: nicht: Es steht öffentlich gar nicht zum Abruf, und was daraus zitiert würde,
#: gehörte nicht auf die Seite.
_NICHTOEFFENTLICH = re.compile(r"nicht[-\s]?öffentlich")
#: A protocol's annexes carry the word too: "Anlage 1 zur Niederschrift",
#: "Protokollanlage 1 IBIS-Präsentation", "Protokoll 04/16 Anlage 2". Measured
#: on 04.12.2026: 14 sessions 2007–2021 had an annex (a letter, a fax, slides)
#: read as their protocol, each with zero decisions. "Protokoll mit Anlagen"
#: is the protocol itself.
_ANNEX = re.compile(r"anlage")
_WITH_ANNEX = re.compile(r"(mit|inkl\.?|inklusive|einschl\.?|einschließlich|samt|nebst|und)\s+anlage")
#: The word itself, with the typos the city makes: "Protkoll öffentlicher Teil"
#: (Rat 27.04.2015), "Protokol 05/16" (Rat 22.08.2016). Measured on 23.12.2026
#: on every session without minutes: five published minutes were never read.
_PROTOCOL_WORD = re.compile(r"proto?ko?ll?|niederschrift")
#: "zu TOP 3 Protokoll 15/15 vom 21.12.15" is the minutes of ANOTHER session,
#: put up for approval under item 3.
_ITEM_FILE = re.compile(r"^\s*zu\s+top\b")


def is_public_protocol_label(label: str) -> bool:
    """Ist diese Datei-Beschriftung das öffentliche Protokoll einer Sitzung?

    Bis 09/2026 verlangte die Prüfung **beides**: das Wort „Protokoll"/
    „Niederschrift" UND das Wort „öffentlich". Das ist die übliche Oldenburger
    Beschriftung („Protokoll Rat 29.06.2026 öffentlich", „Protokoll KulturA
    16.06.2026 öffentlich") — aber eben nur die übliche.

    Der Ausschuss für Allgemeine Angelegenheiten beschriftet seine Dateien
    „Protokoll AAA 17.08.2026", ohne den Zusatz. Damit fiel jedes seiner
    Protokolle durch, ``find_protocol`` meldete „noch keins veröffentlicht",
    und der Ausschuss stand seit seiner ersten Sitzung (01.06.2026) dauerhaft
    auf null Beschlüssen — sichtbar auf der Abo-Seite als Gremium ohne jede
    Zahl. Kein Fehler schlug an: „kein Protokoll" ist der Normalfall für eine
    frische Sitzung, es sieht also nie nach einem Ausfall aus.

    Die Regel ist deshalb umgedreht: Ein Protokoll gilt als öffentlich, solange
    es sich nicht ausdrücklich als nichtöffentlich ausweist. Auf der
    öffentlichen Seite steht ohnehin nur, was die Stadt dort zeigen will; der
    Zusatz ist eine Beschriftung, keine Zugangskontrolle.
    """
    l = label.lower()
    if not _PROTOCOL_WORD.search(l) or _ITEM_FILE.match(l):
        return False
    if _NICHTOEFFENTLICH.search(l):
        return False
    # „Genehmigung des Protokolls Nr. 07/26" ist eine Vorlage ÜBER ein
    # Protokoll, kein Protokoll — der Genitiv ist das Erkennungszeichen. Ohne
    # diese Schranke zöge die gelockerte Regel eine fremde Sitzung als
    # Niederschrift dieser Sitzung herein, und die Beschlüsse landeten am
    # falschen Tag. (Vorher hielt die Pflicht zum Wort „öffentlich" das ab.)
    if "genehmigung" in l or "protokolls" in l:
        return False
    if _ANNEX.search(l) and not _WITH_ANNEX.search(l):
        return False
    return True


def find_protocol(ksinr: int) -> dict | None:
    """Return {url, document_id, label} for the public protocol PDF of a session,
    or None if none is published yet.

    Steht auf einer Seite mehr als ein Protokoll (Sitzungen, die die Fortsetzung
    einer vertagten Sitzung protokollieren), gewinnt das ausdrücklich als
    „öffentlich" beschriftete — sonst das erste, das ``is_public_protocol_label``
    durchlässt.
    """
    r = ris.get(_session, "si0057", __ksinr=ksinr)
    soup = BeautifulSoup(r.text, "html.parser")
    treffer: list[dict] = []
    for a in soup.find_all("a", href=True):
        if not ris.GETFILE_ID.search(str(a["href"])):
            continue
        # Nur Dateien der SITZUNG, nicht die Anlagen ihrer Tagesordnungspunkte.
        # SessionNet stellt die Sitzungsdateien (Aushang, Protokoll) über die
        # Tagesordnung; die Anlagen jedes TOP hängen in der Tabelle darunter,
        # also in einer Zelle. Ohne diese Trennung zog die gelockerte Regel
        # „Protokoll Bürgerinformationsveranstaltung" — die Anlage einer
        # Bauleitplan-Vorlage — als Niederschrift der Ratssitzung herein und
        # hätte deren Beschlüsse aus einem fremden Papier gelesen (gemessen am
        # Prod-Bestand, 03.09.2026: 5 solcher Fehlgriffe in 20 Sitzungen).
        if a.find_parent("td") is not None:
            continue
        text = a.get_text(" ", strip=True)
        label = text + " " + a.get("title", "")
        if not is_public_protocol_label(label):
            continue
        href = a["href"] if a["href"].startswith("http") else f"{BASE}/{a['href'].lstrip('/')}"
        m = re.search(r"id=(\d+)", href)
        treffer.append({
            "url": href,
            "document_id": int(m.group(1)) if m else None,
            "label": text,
            "_ausdruecklich": "öffentlich" in label.lower(),
        })
    if not treffer:
        return None
    gewaehlt = next((t for t in treffer if t["_ausdruecklich"]), treffer[0])
    return {k: v for k, v in gewaehlt.items() if not k.startswith("_")}


def page_offsets(seiten: list[str]) -> list[int]:
    """Zeichen-Offsets der Seitenanfänge im mit ``"\\n"`` verklebten Text —
    die Grundlage, um eine Fundstelle im ``raw_text`` einer PDF-Seite
    zuzuordnen (seitengenaue Protokoll-Links, Tims Wunsch 18.08.)."""
    offsets, pos = [], 0
    for s in seiten:
        offsets.append(pos)
        pos += len(s) + 1  # +1 für das "\n" des join
    return offsets


#: Below this many characters per page on average, a protocol PDF is a scan.
#: Measured on 04.12.2026: 33 scanned protocols (2014–2020, mostly the
#: Ausschuss für Allgemeine Angelegenheiten) held one character per page, and
#: the extraction found no decision in any of them — silently, status "ok".
SCAN_CHARS_PER_PAGE = 100


def is_scan(pages: list[str]) -> bool:
    """True if the PDF has (almost) no text layer."""
    return bool(pages) and sum(len(p.strip()) for p in pages) < SCAN_CHARS_PER_PAGE * len(pages)


def _ocr_pages(data: bytes) -> list[str]:
    """Read a scanned PDF page by page (``council.ocr``, about 0.2 ct a page)."""
    import io

    import pypdf

    from council import ocr
    pages: list[str] = []
    for page in pypdf.PdfReader(io.BytesIO(data)).pages:
        try:
            pages.append(ocr.lies_seite(ocr.aufrichten(ocr.seite_als_bild(page))))
        except ocr.OcrFehler:
            pages.append("")
    return pages


# [^\S\n]: any blank within the line, a no-break space too. A PDF may also write
# "ö" as two characters and number the heading ("II. Nichtöffentlicher Teil").
_NUMBERING = r"^[^\S\n]*(?:(?:[IVX]+|[A-Z]|\d{1,2})[.)][^\S\n]*)?"
_CLOSED_HEADING = re.compile(
    _NUMBERING + r"nicht[-\s\u00ad\u2010\u2011]*(?:ö|o\u0308)ffentlicher[^\S\n]+teil\b", re.I | re.M)
_OPEN_HEADING = re.compile(
    _NUMBERING + r"(?:ö|o\u0308)ffentlicher[^\S\n]+teil[^\S\n]*:?[^\S\n]*$", re.I | re.M)
_ITEM_START = re.compile(r"^\s*(?:zu|TOP)\s+(?:TOP\s+)?(?:[ÖN]\s*)?\d", re.I | re.M)


def closed_parts(text: str) -> list[tuple[int, int]]:
    """Where the closed parts of the minutes lie in ``text``.

    A closed heading counts once an item follows before the next open heading.
    Without one it is only the agenda list on page one or the "gesperrter
    Bereich" at the end; both stay.
    """
    parts: list[tuple[int, int]] = []
    for heading in _CLOSED_HEADING.finditer(text):
        if parts and heading.start() < parts[-1][1]:
            continue
        reopened = _OPEN_HEADING.search(text, heading.end())
        end = reopened.start() if reopened else len(text)
        if _ITEM_START.search(text, heading.end(), end):
            parts.append((heading.start(), end))
    return parts


def public_part(text: str, offsets: list[int]) -> tuple[str, list[int]]:
    """Minutes without their closed parts, page offsets moved along. The label
    says "öffentlich", the file can hold more than that."""
    for start, end in reversed(closed_parts(text)):
        logger.warning("Protokoll enthält einen nichtöffentlichen Teil (%d Zeichen), abgeschnitten", end - start)
        text = text[:start] + text[end:]
        offsets = [o if o <= start else max(start, o - (end - start)) for o in offsets]
    return text, offsets


def extract_pdf_text(url: str) -> tuple[str, int, list[int]]:
    """Download a PDF and return (text, n_pages, page_offsets) of its public part."""
    r = ris.fetch(_session, url, timeout=45)
    # PyMuPDF: pypdf riss hier Wörter auf („R atsherr“, „S eite“, 519 Fälle in
    # 25 Protokollen), der TOP-Schnitt trifft mit beiden gleich oft
    # (``council/anlagentext.py``).
    seiten = anlagentext.pdf_seiten(r.content)
    if is_scan(seiten):
        gelesen = _ocr_pages(r.content)
        if not is_scan(gelesen):
            logger.info("Protokoll ohne Textebene per OCR gelesen (%d Seiten): %s", len(gelesen), url)
            seiten = gelesen
    text, offsets = public_part("\n".join(seiten), page_offsets(seiten))
    return text, len(seiten), offsets


_SYSTEM = """Du extrahierst strukturierte Daten aus dem Protokoll einer Stadtrats- oder \
Ausschusssitzung in Oldenburg. Antworte mit NUR JSON in genau dieser Form:

{
  "protocol_nr": "z.B. AFB 01/26 oder null",
  "session_start": "HH:MM oder null",
  "session_end": "HH:MM oder null",
  "attendance": [
    {"name": "Vor- und Nachname", "party": "Fraktion oder Gruppe (z.B. SPD, CDU, Verwaltung)", "role": "chair|member|administration|minutes|guest", "note": "z.B. 'bis TOP 20.2' oder null"}
  ],
  "decisions": [
    {
      "item_number": "TOP-Nummer wie '9.4'",
      "title": "TOP-Titel",
      "official_text": "Wortlaut des gefassten Beschlusses (Endergebnis), sinngemäß gekürzt",
      "outcome": "accepted|rejected|postponed|noted|no_decision|settled",
      "vote": "unanimous|majority oder null",
      "no_votes": Zahl oder null,
      "abstentions": Zahl oder null,
      "factions": ["Fraktionen, die zu diesem TOP Anträge/Änderungslisten stellten, sonst leer"],
      "template_number": "Vorlagennummer wie '26/0042' oder null",
      "raw_result": "der Original-Abstimmungssatz des Endergebnisses",
      "sub_votes": [
        {
          "description": "WAS beantragt wurde — Antragsart, Fraktion UND inhaltliches Anliegen, \
z.B. 'Änderungsantrag der BSW-Fraktion: Streichung des Punktes 8 (Umweltzone)'",
          "outcome": "accepted|rejected|postponed",
          "vote": "unanimous|majority oder null",
          "no_votes": Zahl oder null,
          "factions": ["antragstellende Fraktion(en)"],
          "raw_result": "der Original-Abstimmungssatz dieser Teilabstimmung"
        }
      ]
    }
  ]
}

Regeln:
- Nur Tagesordnungspunkte mit echtem Inhalt/Beschluss/Bericht aufnehmen. Reine \
Formalia (Feststellung der Beschlussfähigkeit, Genehmigung der Tagesordnung, \
Genehmigung von Protokollen) WEGLASSEN.
- "outcome" = "noted", wenn nur ein Bericht zur Kenntnis genommen wurde.
- "outcome" = "settled", wenn das Protokoll den Punkt als behandelt erklärt („gilt als \
behandelt", „wird als behandelt gelten gelassen", auf Antrag zur Geschäftsordnung): Der \
Ausschuss hat über den INHALT nicht abgestimmt. Ein „einstimmig" im selben Satz gehört zum \
Verfahrensantrag — der Inhalt ist NICHT "accepted". Wird der Punkt stattdessen in ein anderes \
Gremium verwiesen oder vertagt, ist es "postponed".
- "sub_votes": JEDE einzelne Teilabstimmung (z.B. über Änderungslisten/Anträge \
einzelner Fraktionen) als eigenen Eintrag. Wenn es keine Teilabstimmungen gab: leere Liste.
- "description" der sub_votes: Nenne das inhaltliche Anliegen, nicht nur die Antragsart. \
Steht im Protokoll, WAS der Antrag ändern/erreichen sollte, gehört das hinein (sinngemäß \
gekürzt). Nur wenn das Protokoll den Inhalt wirklich nicht nennt, reicht \
'Änderungsantrag der X-Fraktion'.
- Das Haupt-"outcome"/"vote"/"official_text" beschreibt das ENDergebnis des TOP, die \
sub_votes die einzelnen Abstimmungen davor.
- "vote": Enthaltungen sind keine Gegenstimmen. "einstimmig bei neun Enthaltungen" \
ist "unanimous"; "majority" nur bei Gegenstimmen oder wenn das Protokoll \
"mehrheitlich" sagt.
- Zahlen als Zahl ausschreiben (z.B. "fünf" -> 5).
- Erfinde nichts; fehlende Werte = null."""


def _strip_fences(content: str) -> str:
    """Strip a ```json … ``` markdown fence the model sometimes adds."""
    c = content.strip()
    if c.startswith("```"):
        c = c.strip("`").strip()
        if c.lower().startswith("json"):
            c = c[4:].strip()
    return c


# TOP-Kopfzeilen („TOP 9.4 …", „Ö 6.1 …", „14. …") — die sauberen Schnittstellen,
# wenn ein langes Protokoll für die Extraktion zerlegt werden muss.
_TOP_LINE_RE = re.compile(r"^[ \t]*(?:TOP\s+)?(?:Ö\s?|N\s?)?\d{1,2}(?:\.\d{1,2}){0,2}[.)]?\s+\S",
                          re.MULTILINE)


# The heading Oldenburg's minutes really print above every item: "zu 14.3", the
# title on the same or the next line. Lower case only: "Zu 3: Der Antrag …" is
# an answer inside an item, and "zu 50 Prozent" is running text. The pattern
# above misses this form and matches any line that starts with a number —
# measured on 22.12.2026, all 197 cuts in the 176 long minutes lay inside an
# item ("1. Stellvertreter für …"). The half without a heading lost its
# number, or the item was not stored at all (Rat 30.06.2025, item 14.3,
# Universitätsmedizin).
_ITEM_HEADING_RE = re.compile(
    r"^[ \t]*zu[ \t]+(?:TOP[ \t]+)?(?:Ö[ \t]*)?\d{1,2}(?:\.\d{1,2}){0,3}[ \t]*"
    r"(?:$|(?!Prozent|Euro|Uhr|Jahr|Tage|Meter|Stunde|Person|Mi[ol])(?=[A-ZÄÖÜ„\"(]))",
    re.MULTILINE)


def _split_protocol(text: str, max_chars: int | None = None) -> list[str]:
    """Langen Protokolltext in extrahierbare Teile zerlegen, geschnitten vor
    der Überschrift eines Punkts (``_ITEM_HEADING_RE``). Ohne eine solche im
    Fenster an einer TOP-Zeile, als Notnagel hart. Ersetzt die frühere stille
    Kappung bei MAX_INPUT_CHARS, die alle späteren TOPs verschluckte —
    Rats-Niederschriften überschreiten die Grenze regelmäßig."""
    max_chars = max_chars or MAX_INPUT_CHARS
    if len(text) <= max_chars:
        return [text]
    headings = [m.start() for m in _ITEM_HEADING_RE.finditer(text)]
    breaks = [m.start() for m in _TOP_LINE_RE.finditer(text)]
    parts, start = [], 0
    while start < len(text):
        end = start + max_chars
        if end >= len(text):
            parts.append(text[start:])
            break
        # Letzte Überschrift im Fenster. Eine im ersten Drittel macht einen
        # kleinen Teil, zerschneidet aber keinen Punkt; eine TOP-Zeile zählt
        # dort nicht, sonst entstehen Mini-Teile ohne Gewinn.
        cut = max((h for h in headings if start < h <= end), default=0) or max(
            (b for b in breaks if start + max_chars // 3 <= b <= end), default=end)
        parts.append(text[start:cut])
        start = cut
    return parts


def _merge_parts(results: list[dict]) -> dict:
    """Teil-Extraktionen zu einem Protokoll zusammenführen: Kopfdaten aus dem
    ersten Teil, der sie kennt (Anwesenheit steht immer vorn), Sitzungsende aus
    dem letzten, Beschlüsse aneinandergereiht (Dubletten an den Schnittkanten
    über TOP-Nummer+Titel verworfen)."""
    merged = {
        "protocol_nr": next((r.get("protocol_nr") for r in results if r.get("protocol_nr")), None),
        "session_start": next((r.get("session_start") for r in results if r.get("session_start")), None),
        "session_end": next((r.get("session_end") for r in reversed(results) if r.get("session_end")), None),
        "attendance": next((r.get("attendance") for r in results if r.get("attendance")), []),
        "decisions": [],
    }
    seen: set[tuple] = set()
    for r in results:
        for d in r.get("decisions") or []:
            key = ((d.get("item_number") or "").strip(),
                   (d.get("title") or "").strip().lower()[:60])
            if key in seen:
                continue
            seen.add(key)
            merged["decisions"].append(d)
    return merged


# ---- Beleg-Wächter: Ein Beschluss muss im Protokoll vorkommen ---------------
#
# Am 29.11.2026 gefunden: An der Sitzung des Kulturausschusses vom 18.11.2025
# hingen hinter den elf echten Punkten 25 Beschlüsse, die es nie gab — ein
# ganzer „Schulausschuss" mit einer „Schulentwicklungsplanung 2025 – 2035" und
# einem Dutzend abgelehnter Fraktionsanträge. Das Protokoll hat 16 Seiten und
# 36 Seiten Anlagen; in einem der hinteren Teile hat das Modell eine
# Tagesordnung erfunden. Die Zeilen standen drei Monate öffentlich auf der
# Seite, samt erfundenen Anträgen echter Fraktionen.
#
# Die Regel ist gemessen, nicht geschätzt (8.591 Beschlüsse, 1.004 Protokolle):
# Bei 8.560 steht eine Dreiwortfolge des Titels wörtlich im Protokolltext —
# Protokolle drucken ihre Tagesordnungspunkte. Ohne solchen Beleg blieben 31:
# die 25 erfundenen in EINER Sitzung und sechs einzelne in sechs anderen
# (umformulierte Titel echter Punkte). Deshalb greift der Wächter erst ab
# einem BLOCK: Ein einzelner unbelegter Titel bleibt stehen, drei in einem
# Protokoll sind keine Umformulierung mehr.

#: Ab so vielen unbelegten Beschlüssen in EINEM Protokoll gelten sie als
#: erfunden und werden nicht gespeichert.
UNSUPPORTED_BLOCK = 3


def _norm_support(text: str | None) -> str:
    """Klein, Umlaute ausgeschrieben, Silbentrennung am Zeilenende geheilt,
    alles außer Buchstaben und Ziffern zu einem Leerzeichen."""
    t = re.sub(r"-\s*\n\s*", "", text or "").lower()
    for a, b in (("ä", "ae"), ("ö", "oe"), ("ü", "ue"), ("ß", "ss")):
        t = t.replace(a, b)
    return " ".join(re.sub(r"[^a-z0-9]+", " ", t).split())


def decision_supported(decision: dict, norm_text: str) -> bool:
    """Kommt dieser Beschluss im (normalisierten) Protokolltext vor?

    Belegt ist er, wenn eine Dreiwortfolge seines Titels wörtlich dort steht
    — oder, wo der Titel umformuliert ist, ein 40-Zeichen-Stück seines
    Beschlusstexts. Ein Titel aus weniger als zwei Wörtern lässt sich nicht
    prüfen und gilt als belegt: Der Wächter soll Erfundenes fangen, nicht
    Kurzes verdächtigen."""
    worte = _norm_support(decision.get("title")).split()
    if len(worte) < 2:
        return True
    if len(worte) < 3:
        if " ".join(worte) in norm_text:
            return True
    elif any(" ".join(worte[i:i + 3]) in norm_text for i in range(len(worte) - 2)):
        return True
    wortlaut = _norm_support(decision.get("official_text"))
    if len(wortlaut) < 60:
        return False
    return any(wortlaut[i:i + 40] in norm_text for i in range(0, len(wortlaut) - 40, 20))


def split_unsupported(decisions: list[dict], text: str) -> tuple[list[dict], list[dict]]:
    """``(behalten, verworfen)`` — verworfen wird nur ein BLOCK.

    Unter :data:`UNSUPPORTED_BLOCK` unbelegten Beschlüssen bleibt alles
    stehen (s. Abschnittskopf). Teilabstimmungen hängen am Beschluss
    (``sub_votes``) und gehen mit ihm."""
    norm_text = _norm_support(text)
    lose = [d for d in decisions if not decision_supported(d, norm_text)]
    if len(lose) < UNSUPPORTED_BLOCK:
        return list(decisions), []
    lose_ids = {id(d) for d in lose}
    return [d for d in decisions if id(d) not in lose_ids], lose


#: Unter so vielen Zeichen ist ein „Protokoll“ kein Text, sondern ein Scan
#: ohne Textebene, bei dem auch die Texterkennung nichts lieferte. Das Modell
#: bekommt ihn nicht: Aus elf Zeichen (ein Seitenumbruch je Seite) schrieb es
#: am 01.06.2015 einen „Antrag der BSW-Fraktion: Einführung einer Umweltzone“
#: samt acht Anwesenden, am 30.01.2018 zwölf Verkehrsthemen in den
#: Sozialausschuss — der Beleg-Wächter greift erst ab drei Hauptpunkten und
#: prüft die Anwesenheit gar nicht (Bestandsprüfung 06.12.2026). Echte
#: Protokolle sind länger: das kürzeste im Bestand hat 2.046 Zeichen.
MIN_PROTOCOL_CHARS = 400

_SESSION_DATE = re.compile(
    r"Sitzungsdatum:\s*(?:\w+,?\s*)?(?:den\s*)?(\d{1,2})\.(\d{1,2})\.(\d{4})")


def foreign_session_date(text: str, session_date: str) -> str | None:
    """Das Sitzungsdatum aus dem Kopf des Protokolls (``YYYY-MM-DD``), wenn es
    NICHT das der Sitzung ist — dann hängt im Ratsinfo das Protokoll einer
    anderen Sitzung an dieser. ``None``, wenn es passt oder keins dasteht.

    Fünf Fälle im Bestand (06.12.2026): Bahnausschuss 30.10.2013 trug das
    Protokoll vom 27.11.2013, der Allgemeine Ausschuss am 03.02.2014 das vom
    13.01., am 08.02.2016 das vom 21.12.2015, am 30.09.2013 das vom 12.08.,
    der Jugendhilfeausschuss am 16.02.2022 das vom 15.12.2021. Beschlüsse,
    Anwesenheit und Wortbeiträge standen dadurch doppelt und unter dem
    falschen Datum."""
    m = _SESSION_DATE.search((text or "")[:4000])
    if not m:
        return None
    printed = f"{m.group(3)}-{int(m.group(2)):02d}-{int(m.group(1)):02d}"
    return printed if printed != session_date else None


def _rank(d: dict, norm_text: str | None) -> tuple:
    """Welcher von zwei Einträgen zum selben Punkt der echte ist: der im
    Protokoll belegte, dann der mit Ergebnis, dann der mit Abstimmung, dann
    der mit dem längeren Wortlaut."""
    belegt = decision_supported(d, norm_text) if norm_text is not None else True
    return (belegt, bool(d.get("outcome")), bool(d.get("vote")), len(d.get("official_text") or ""))


def drop_repeated_items(decisions: list[dict], text: str | None = None) -> list[dict]:
    """Je Punktnummer steht nur ein Hauptbeschluss da.

    Lange Protokolle werden in Teilen gelesen. Steht ein Punkt in zweien —
    vorn in der Übersicht, hinten in der Aussprache, oder noch einmal in einer
    Anlage —, kam er doppelt: im Bestand 69-mal (06.12.2026), 20-mal mit
    gleichem Titel, 49-mal mit verschiedenem („Verkehrssituation in Krusenbusch
    (SPD-Fraktion vom 20.03.2012)“ ohne Abstimmung und „Verkehrssituation in
    Krusenbusch“ einstimmig angenommen).

    Gemessen gegen die Ergebnisse im Ratsinfo: Es stimmt der Eintrag mit
    Ergebnis, Abstimmung und dem längeren Wortlaut (:func:`_rank`), bei
    Gleichstand der spätere — dort steht die Abstimmung. Den TITEL trägt in 46
    von 49 Fällen der erste richtig (er nennt den Antragsteller); ihn behält
    der Punkt. Teilabstimmungen beider werden zusammengelegt. Einträge ohne
    Punktnummer bleiben, wie sie sind.

    Läuft NACH dem Beleg-Wächter und lässt mit ``text`` den belegten Eintrag
    gewinnen: Sonst überlebte ein erfundener Beschluss unter dem Titel des
    echten Punkts mit derselben Nummer."""
    norm_text = _norm_support(text) if text is not None else None
    out: list[dict] = []
    stelle: dict[str, int] = {}
    for d in decisions:
        nr = d.get("item_number")
        if not nr or nr not in stelle:
            if nr:
                stelle[nr] = len(out)
            out.append(d)
            continue
        alt = out[stelle[nr]]
        bleibt, geht = (d, alt) if _rank(d, norm_text) >= _rank(alt, norm_text) else (alt, d)
        subs = list(bleibt.get("sub_votes") or [])
        schon = {_norm_support(s.get("description")) for s in subs}
        subs += [s for s in geht.get("sub_votes") or []
                 if _norm_support(s.get("description")) not in schon]
        neu = {**bleibt, "title": alt.get("title") or d.get("title")}
        if subs:
            neu["sub_votes"] = subs
        out[stelle[nr]] = neu
    return out


def extract_protocol(text: str, model: str = MODEL):
    """Run the LLM extraction. Returns (data_dict, usage). Lange Protokolle
    werden an TOP-Grenzen zerlegt, je Teil extrahiert und zusammengeführt —
    vorher fielen alle TOPs jenseits von MAX_INPUT_CHARS stillschweigend weg.

    Beschlüsse ohne Beleg im Protokolltext werden nicht zurückgegeben, wenn
    sie als Block auftreten (:func:`split_unsupported`); wie viele das waren,
    steht in ``data["unsupported_dropped"]``."""
    if len((text or "").strip()) < MIN_PROTOCOL_CHARS:
        logger.warning("Protokoll ohne lesbaren Text (%d Zeichen) — nicht ans Modell gegeben",
                       len((text or "").strip()))
        return ({"protocol_nr": None, "session_start": None, "session_end": None,
                 "decisions": [], "attendance": [], "unsupported_dropped": [], "empty_text": True},
                SimpleNamespace(prompt_tokens=0, completion_tokens=0))
    parts = _split_protocol(text)
    if len(parts) > 1:
        logger.info("Protokoll (%d Zeichen) in %d Teile zerlegt", len(text), len(parts))
    results, tok_in, tok_out = [], 0, 0
    for part in parts:
        data, usage = _extract_one(part, model)
        results.append(data)
        tok_in += getattr(usage, "prompt_tokens", 0) or 0
        tok_out += getattr(usage, "completion_tokens", 0) or 0
    data = results[0] if len(results) == 1 else _merge_parts(results)
    behalten, verworfen = split_unsupported(data.get("decisions") or [], text)
    if verworfen:
        logger.warning(
            "Protokoll: %d Beschlüsse ohne Beleg im Text verworfen (z. B. „%s“) — "
            "vom Modell erfunden?", len(verworfen), (verworfen[0].get("title") or "")[:80])
    data["decisions"] = decision_text.exact(drop_repeated_items(behalten, text), text)
    data["unsupported_dropped"] = [
        {"item_number": d.get("item_number"), "title": d.get("title")} for d in verworfen]
    return data, SimpleNamespace(prompt_tokens=tok_in, completion_tokens=tok_out)


def _extract_one(text: str, model: str = MODEL):
    """Ein LLM-Durchlauf über einen (Teil-)Text. Retries once on an
    empty/unparseable response (deepseek occasionally returns null content);
    raises if it still fails so the caller can mark the protocol failed."""
    extra: dict = {}
    if "deepseek" in model:
        # Reasoning tokens can starve the output budget and yield null content.
        extra = {"extra_body": {"reasoning": {"enabled": False}}}
    messages = [{"role": "system", "content": _SYSTEM},
                {"role": "user", "content": f"PROTOKOLL:\n{text[:MAX_INPUT_CHARS]}"}]
    last_err: Exception = ValueError("no response")
    for _ in range(2):
        resp = llm.chat_complete(
            model=model, _feature="minutes_extraction", temperature=0, response_format={"type": "json_object"},
            max_tokens=8000, messages=messages, _tarif="flex", _geduld=True,
            _ersatz=llm.ersatz_fuer(model, lange_ausgabe=True), **extra,
        )
        content = _strip_fences(resp.choices[0].message.content or "")
        if content:
            try:
                return json.loads(content), resp.usage
            except json.JSONDecodeError as exc:
                last_err = exc
        else:
            last_err = ValueError("empty LLM response")
    raise last_err
