"""Regex-Ernte aus Bestandstexten (Schatzsuche 09.08.2026, Quick-Wins).

Pure Extraktoren über bereits gespeicherte Rohtexte — kein Netz, kein LLM.
Gegen die Prod-Kopie validiert: federführendes Amt in ~97 % der Vorlagen,
Sitzungsort in 838/841 Protokollen, Klima-Check (Oldenburger „Auswirkungen:
b) Klima"-Block, ab 2022 Standard), Beschlussvorschlag↔Beschluss-Vergleich.
"""
from __future__ import annotations

import difflib
import re

# Grußformel und gesperrte Unterschrift („J ü r g e n  K r o g m a n n") am
# Fuß der Vorlage. Vor allem die Vorlagen bis 2021 enden nicht an einer
# Überschrift, sondern hier — ohne diese Marker zog der Finanz-Block die
# halbe Unterschriftszeile mit und war damit keine Floskel mehr, sodass
# „keine" als echte Kostenangabe durchging. Die Trennzeichen sind
# [^\S\n]+ statt eines festen Leerzeichens: die PDF-Extraktion liefert
# „Im  Auftrag" mit zwei Leerzeichen.
_SCHLUSS = (r"(?:In[^\S\n]+Vertretung|Im[^\S\n]+Auftrag|"
            r"(?:[A-Za-zÄÖÜäöüß.][^\S\n]+){4,}[A-Za-zÄÖÜäöüß.])")

# Abschnitts-Überschriften, an denen ein Block sicher endet. Die Wort-
# Alternativen verlangen Doppelpunkt oder Zeilenende dahinter: Ein echter
# Header steht allein auf seiner Zeile („Sachverhalt:", „Anlagen") — ohne den
# Lookahead schnitt schon „…Photovoltaik-\nAnlagen spart CO2…" den Block ab
# (Review-Befund E3: PDF-Umbruch vor großgeschriebenem Substantiv).
#
# Seit 11/2026 (docs/plan-vorlagen-aufbereiten.md, PR 1):
# - „a)"/„b)"/„c)" beenden einen Block nur noch als Punkte des Auswirkungen-
#   Blocks (Finanzen, Klima, Weitere). Die alte Form „[a-c]\)\s" schnitt jeden
#   Beschlussvorschlag mit eigener Aufzählung nach Ziffer a) ab — beim
#   Jahresabschluss 26/0674 fehlte so der Fehlbetrag (122 Vorlagen).
# - Die Überschriften der neueren Vorlagen (Anlass, Bericht, Einordnung,
#   Ausgangslage, Abwägung) beenden den Block. Ohne sie lief der Vorschlag in
#   781 von 2.368 Vorlagen in den „Anlass" hinein.
# - Der Druckkopf („Ausdruck vom: …", „Seite: 2/5") wird vor der Ernte
#   entfernt (``_ohne_druckkopf``) statt als Blockende zu gelten: Er steht
#   mitten im Vorschlag, wo die Seite umbricht (26/0737, rund 76 Vorlagen).
# „c) Klima“/„d) Weitere“ nur allein auf der Zeile: Manche Vorlagen zählen
# anders (24/0412: „b)“ im Finanz-Punkt; 25/0713: „c)“ im Klima-Punkt) und
# schieben die folgenden Punkte einen Buchstaben nach hinten.
_ENDE = (r"(?:a\)[^\S\n]*Finanzen|b\)[^\S\n]*Klima|c\)[^\S\n]*Weitere|"
         r"[cd]\)[^\S\n]*Klima[^\S\n]*(?=\n|$)|[de]\)[^\S\n]*Weitere[^\S\n]*(?=\n|$)|"
         + _SCHLUSS + r"(?=[^\S\n]*\n|[^\S\n]*$)|"
         r"(?:Beschlussvorschlag|Sachverhalt|Begründung|Beratungsfolge|"
         r"Finanzielle[^\S\n]+Auswirkungen|Klimarelevante[^\S\n]+Auswirkungen|"
         r"Auswirkungen|Anlagen?|Anlass|Bericht|Einordnung|Ausgangslage|Abwägung)"
         r"(?=\s*:|[^\S\n]*\n|[^\S\n]*$)|"
         # Mit Zusatz („Abwägung und Bewertung der Verwaltung:", 768-mal;
         # „Anlass und Erläuterung:") — dann nur mit Doppelpunkt am Zeilenende.
         r"(?:Anlass|Bericht|Begründung|Sachverhalt|Erläuterung|Einordnung|Ausgangslage|Abwägung)"
         r"[^\S\n]+(?:und|der|des|für|in|zum|zur)\b[^\n:]{0,45}:[^\S\n]*(?=\n|$))")

# Der Druckkopf jeder Seite der Vorlage. Er steht als eigene Zeile da.
_DRUCKKOPF_RE = re.compile(r"^[^\S\n]*(?:Ausdruck[^\S\n]+vom:.*|Seite:[^\S\n]*\d+[^\S\n]*/[^\S\n]*\d+[^\S\n]*)\n?",
                           re.MULTILINE)


def _ohne_druckkopf(text: str) -> str:
    return _DRUCKKOPF_RE.sub("", text or "")

_FLOSKELN = {"keine", "keine.", "-", "–", "./.", "entfällt", "entfällt.", "nein",
             "keine unmittelbaren"}


def _saeubern(text: str, max_len: int = 800) -> str | None:
    """Abschnitt bereinigen; Floskeln und Leeres → None."""
    zeilen = [z.strip() for z in (text or "").splitlines()]
    inhalt = " ".join(z for z in zeilen if z and not re.match(r"^(?:Seite:\s*\d+|Ausdruck vom:)", z))
    inhalt = re.sub(r"\s+", " ", inhalt).strip()
    if not inhalt or inhalt.lower() in _FLOSKELN:
        return None
    if len(inhalt) > max_len:
        # An der Satzgrenze schneiden statt mitten im Wort („Maastrichter Stra").
        geschnitten = inhalt[:max_len]
        punkt = geschnitten.rfind(". ")
        if punkt >= max_len // 2:
            inhalt = geschnitten[: punkt + 1]
        else:
            inhalt = geschnitten.rsplit(" ", 1)[0] + " …"
    return inhalt


# --- Vorlagen: Auswirkungen a) Finanzen / b) Klima ---------------------------

# Getrennt gesucht (nicht als ein Block): manche Vorlagen führen nur einen der
# beiden Punkte, die Reihenfolge ist aber stabil a) → b).
#
# Zwei Kopfzeilen-Formate, und sie schließen einander aus (gemessen über 5079
# Vorlagen: 1949-mal „a) Finanzen", 2797-mal „Finanzielle Auswirkungen:", kein
# einziges Mal beide). Die Form mit „a)" ist ab 2022 Standard; davor stand der
# Punkt als eigene Überschrift. Ohne die alte Form blieb die Karte „Was kostet
# das?" auf gut der Hälfte des Bestands leer.
#
# re.MULTILINE nur wegen des „^" der alten Form. Es färbt auf das „$" in _ENDE
# ab — dort steht aber neben jedem „[^\S\n]*$" schon ein „[^\S\n]*\n", beide
# Zweige meinen dasselbe Zeilenende. _KLIMA_RE bleibt deshalb ohne das Flag.
# Ein Punkt kann LEER sein: „b) Klima“, darunter nichts, dann „c) Weitere“.
# Der Kopf schluckte früher mit „\s*\n“ alle Leerzeilen bis vor „c) Weitere“;
# danach fand das Ende kein „\n“ mehr davor, und der Klima-Check zeigte den
# Text der weiteren Auswirkungen (26/0681/1, Aktionsplan gegen Gewalt an
# Frauen*: „c) Weitere Die Umsetzung …“, auf dev 18 Vorlagen). Deshalb endet
# der Kopf an SEINEM Zeilenende, und das Ende gilt auch direkt am Anfang des
# Abschnitts (nach dem eben gelesenen Zeilenumbruch).
_ZEILENANFANG = r"(?:\n|(?<=\n))\s*"
_FINANZ_RE = re.compile(
    r"(?:\ba\)[^\S\n]*Finanzen|^[^\S\n]*Finanzielle[^\S\n]+Auswirkungen[^\S\n]*:?)"
    r"[^\S\n]*\n(?P<t>.*?)(?=" + _ZEILENANFANG + r"b\)\s*Klima|" + _ZEILENANFANG + _ENDE + r"|\Z)",
    re.DOTALL | re.MULTILINE)
_KLIMA_RE = re.compile(r"\bb\)\s*Klima[^\S\n]*\n(?P<t>.*?)(?=" + _ZEILENANFANG + _ENDE + r"|\Z)",
                       re.DOTALL)
# Der Klima-Block beginnt fast immer mit dem Prüfvermerk — der ist die Kerninfo.
_RELEVANT_RE = re.compile(r"(?:Prüfungsrelevant:\s*)?\b(Ja|Nein)\b", re.IGNORECASE)


def auswirkungen(vorlagen_text: str) -> dict:
    """{"finanzen": str|None, "klima": str|None} aus dem Auswirkungen-Block.

    „klima" enthält den Prüfvermerk mitsamt Begründung (z. B. „Prüfungsrelevant:
    Nein, … Sachstandsbericht"), „finanzen" die Kostenangabe der Verwaltung."""
    text = _ohne_druckkopf(vorlagen_text)
    fin = _FINANZ_RE.search(text)
    kli = _KLIMA_RE.search(text)
    klima = _saeubern(kli.group("t"), max_len=2500) if kli else None
    # Manche Vorlagen zählen IM Klima-Punkt weiter („b) Klima / c) Prüfungsrelevant:
    # Nein …“, 24/0622, 25/0713, 25/0796). Der Buchstabe ist Satz, kein Inhalt —
    # und verdeckte den Prüfvermerk für ``klima_relevant``.
    if klima:
        klima = re.sub(r"^[a-e]\)\s+", "", klima) or None
    return {"finanzen": _saeubern(fin.group("t")) if fin else None, "klima": klima}


def klima_relevant(klima_text: str | None) -> bool | None:
    """Ja/Nein aus dem Prüfvermerk am Blockanfang; None wenn nicht erkennbar."""
    m = _RELEVANT_RE.match((klima_text or "").strip())
    if not m:
        return None
    return m.group(1).lower() == "ja"


# --- Vorlagen: federführendes Amt --------------------------------------------

# Kopfzeilen-Formate: „Stadtplanungsamt Vorlagen-Nr:" (alt), „<Amt> Datum:"
# (neu), sowie mehrzeilig umbrochene Ämter vor einer eigenen „Vorlagen-Nr:"-
# Zeile. Heuristik statt Whitelist: der Treffer muss nach Verwaltungseinheit
# klingen — sonst fängt man „Ausdruck vom:"-Zeilen.
_AMT_RE = re.compile(r"^\s*([A-ZÄÖÜ][\w äöüßÄÖÜ/,.-]{2,70}?)\s+(?:Vorlagen-?Nr|Datum)\s*:",
                     re.MULTILINE)
_AMT_ANKER_RE = re.compile(r"Vorlagen-?Nr\s*:", re.MULTILINE)
_AMT_WORTE = ("amt", "dezernat", "betrieb", "büro", "feuerwehr", "referat", "stab",
              "gleichstellung", "rechnungsprüfung", "verbraucherschutz", "veterinär")
_KEIN_AMT_RE = re.compile(r"^(?:\d|öffentlich|nichtöffentlich|Ausdruck|Seite)", re.IGNORECASE)


def _klingt_nach_amt(kandidat: str) -> bool:
    return any(w in kandidat.lower() for w in _AMT_WORTE)


def federfuehrendes_amt(vorlagen_text: str) -> str | None:
    kopf = (vorlagen_text or "")[:2500]
    for m in _AMT_RE.finditer(kopf):
        kandidat = re.sub(r"\s+", " ", m.group(1)).strip(" ,.-")
        if _klingt_nach_amt(kandidat):
            return kandidat[:80]
    # Mehrzeilig umbrochene Ämter („Eigenbetrieb Gebäudewirtschaft und\nHochbau\n
    # Vorlagen-Nr:"): die 1–2 nichtleeren Zeilen vor dem Anker zusammensetzen.
    anker = _AMT_ANKER_RE.search(kopf)
    if anker:
        davor = [z.strip() for z in kopf[:anker.start()].splitlines() if z.strip()]
        davor = [z for z in davor if not _KEIN_AMT_RE.match(z)]
        for fenster in (2, 1):
            kandidat = re.sub(r"\s+", " ", " ".join(davor[-fenster:])).strip(" ,.-")
            if 3 <= len(kandidat) <= 80 and _klingt_nach_amt(kandidat):
                return kandidat
    return None


# --- Protokolle: Sitzungsort -------------------------------------------------

# [^\S\n] statt \s: Ein leeres „Sitzungsort:"-Feld darf NICHT über den
# Zeilenumbruch hinweg die Folgezeile („Sitzungsdauer: …") als Ort ernten —
# der location=''-Guard im save_protocol-Hook würde den falschen Wert sonst
# dauerhaft zementieren (Review-Befund E1).
_ORT_RE = re.compile(r"Sitzungsort:[^\S\n]*(.+)")


def sitzungsort(protokoll_text: str) -> str | None:
    m = _ORT_RE.search((protokoll_text or "")[:3000])
    if not m:
        return None
    ort = re.sub(r"\s+", " ", m.group(1)).strip(" ,.-")
    return ort[:120] or None


# --- Vorlagen: Beschlussvorschlag + Abweichung zum Beschluss -----------------

# Dieselbe Blockende-Logik wie bei den Auswirkungen — die alte eigene Liste
# schnitt „…gemäß\nAnlage 1…" mitten im Satz ab (Review-Befund E3).
# Die Überschrift steht am Zeilenanfang. Ohne den Anker galt auch „… der
# eingereichte Beschlussvorschlag beinhaltet die\nfolgenden Punkte:" mitten
# im Bericht als Vorschlag (26/0631, ein Bericht ohne eigenen Vorschlag).
_VORSCHLAG_RE = re.compile(
    r"(?:^|\n)[^\S\n]*Beschluss(?:vorschlag|entwurf)[^\n]{0,60}?:?\s*\n(?P<v>.*?)"
    r"(?=\n\s*" + _ENDE + r"|\Z)",
    re.DOTALL)


def proposed_decision(vorlagen_text: str) -> str | None:
    m = _VORSCHLAG_RE.search(_ohne_druckkopf(vorlagen_text))
    if not m:
        return None
    # 8.000 statt 1.500 Zeichen: Jahresabschlüsse und Satzungen tragen lange
    # Vorschläge, und gekappt fehlte genau der Teil mit den Beträgen (210 Fälle).
    return _saeubern(m.group("v"), max_len=8000)


def join_hyphenated(text: str) -> str:
    """"Olden- burg" → "Oldenburg": hyphens left over from the line breaks of
    the PDF. "Rad- und Fußweg" stays."""
    return re.sub(r"([a-zäöüß])- (?!(?:und|oder|u|bzw|beziehungsweise|sowie|als|bis)\b)(?=[a-zäöüß])", r"\1", text)


def _norm(s: str) -> str:
    return re.sub(r"[^a-zäöüß0-9 ]", "", re.sub(r"\s+", " ", (s or "").lower())).strip()


def deviation(vorschlag: str | None, official_text: str | None) -> str | None:
    """Wie stark weicht der gefasste Beschluss vom Verwaltungsvorschlag ab?

    → "unchanged" | "slight" | None (eine Seite fehlt, ist zu kurz, oder die
    Texte sind nicht vergleichbar). Maß ist Containment, nicht die symmetrische difflib-Ratio: der aus
    dem Protokoll extrahierte Beschluss ist oft eine Kurzfassung des Vorschlags
    — Kürzung allein ist keine inhaltliche Änderung. Gezählt wird, welcher
    Anteil des kürzeren Texts als gemeinsame Blöcke (ab 12 Zeichen, gegen
    Zufallstreffer) im längeren wiederkehrt.

    **Eine Ergänzung ist eine Änderung.** Steht der Vorschlag vollständig im
    Beschluss, der Beschluss ist aber deutlich länger, hat der Rat etwas
    angefügt („… unter Berücksichtigung des Änderungsantrages der SPD",
    ein zusätzlicher Satz zur auflösenden Bedingung beim Stadionneubau) —
    das Containment allein nannte das „unchanged". Gemessen am 14.11.2026:
    24 Beschlüsse im Bestand, zwölf gelesen, alle zwölf echte Ergänzungen.

    **Wenig gemeinsamer Text ist keine Aussage.** Bis 12/2026 hieß das
    „strong“, und die Seite sagte „deutlich anders entschieden“. Von 146
    solchen Beschlüssen, am 23.12.2026 alle gelesen, hatten rund 20 wirklich
    anders entschieden; die übrigen lauteten „Dem Beschlussvorschlag wird
    einstimmig zugestimmt“ oder nannten dieselbe Sache mit anderen Worten."""
    v = _norm(join_hyphenated(vorschlag or ""))[:2000]
    b = _norm(join_hyphenated(official_text or ""))[:2000]
    if len(v) < 25 or len(b) < 25:
        return None
    kurz, lang = (v, b) if len(v) <= len(b) else (b, v)
    sm = difflib.SequenceMatcher(None, kurz, lang, autojunk=False)
    getroffen = sum(bl.size for bl in sm.get_matching_blocks() if bl.size >= 12)
    anteil = getroffen / len(kurz)
    if anteil >= 0.9:
        if len(b) - len(v) >= max(60, 0.2 * len(v)):
            return "slight"
        return "unchanged"
    return "slight" if anteil >= 0.55 else None
