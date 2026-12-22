"""Live fact check of factual claims from a council transcript against an item brief.

Two-step LLM pipeline modeled after ``council/livetracker.py`` and
``council/live_agenda.py``, with an optional fast Decisions-API gate before
detection and a second-opinion confirmation on ``differs``:

1. ``is_candidate`` filters out transcript windows without numbers or
   document/decision signals (zero cost).
2. ``gate`` (optional) asks OpenRouter's Decisions API whether a candidate
   window actually contains a concrete checkable claim (~0.25 s).
3. ``detect`` extracts complete, concrete factual claims with a literal quote
   from the window.
4. ``check`` verifies each claim against ``item_brief.prompt_text(brief)`` with
   prefix-cache-friendly ordering, ``apply_guards`` enforces strict quote and
   number checks (including ellipsis splitting, ranges, and bounds), and
   ``confirm_differs`` asks a second model family to verify any ``differs``
   verdict before it can pass.
"""
from __future__ import annotations

import difflib
import json
import logging
import os
import re
import time
from concurrent.futures import ThreadPoolExecutor
from typing import Any

from council import fakten_abgleich, item_brief, livetracker
from kern import llm

log = logging.getLogger(__name__)

GATE_MODEL = os.environ.get("COUNCIL_CLAIM_GATE_MODEL", "typesafe/jev-1.16")
DETECT_MODEL = os.environ.get("COUNCIL_CLAIM_DETECT_MODEL", livetracker.TRACKER_MODEL)
CHECK_MODEL = os.environ.get("COUNCIL_CLAIM_CHECK_MODEL", "openai/gpt-6-luna")
CONFIRM_MODEL = os.environ.get("COUNCIL_CLAIM_CONFIRM_MODEL", "anthropic/claude-haiku-5.5")

CHECK_EFFORT = os.environ.get("COUNCIL_CLAIM_CHECK_EFFORT", "low")
CONFIRM_EFFORT = os.environ.get("COUNCIL_CLAIM_CONFIRM_EFFORT", "low")

GATE_TIMEOUT_S = 2.0
GATE_DEFAULT_THRESHOLD = 0.1
MIN_WINDOW_CHARS = 40
DETECT_TIMEOUT_S = 20
CHECK_TIMEOUT_S = 30
CONFIRM_TIMEOUT_S = 20
#: Asked in parallel, the majority decides: over eight votes real contradictions got
#: 7–8 times yes, the disputed ones 2–3 times.
CONFIRM_VOTES = 3
CHECK_ATTEMPTS = 2
MAX_CLAIMS_PER_WINDOW = 5
MAX_QUOTE_SUBFRAGMENTS = 6
#: How much of the source document the second opinion sees around the cited passage.
CONTEXT_HEAD_CHARS = 300
CONTEXT_BEFORE_CHARS = 700
CONTEXT_AFTER_CHARS = 400
MIN_QUOTE_FRAGMENT_CHARS = 6
#: A quote standing in another document than the named one needs at least this length.
MISPLACED_QUOTE_MIN_CHARS = 15
QUOTE_MIN_RATIO = 0.9
#: How many quoted amounts a calculated figure may be worked out from.
DERIVED_MAX_AMOUNTS = 6
# "3,5 Millionen" for 3.389.100 is rounding, "30 Euro" for 35 is not.
ROUNDING_MAX_SHARE = 0.05
MARK_TOLERANCE = 0.005
#: Places in the documents named to the checker before its second try.
HINT_LINES_MAX = 3

CONFIRM_FIELDS: tuple[str, ...] = (
    "satz_vollstaendig",
    "gleicher_gegenstand",
    "gleicher_bezug",
    "werte_verschieden",
)

CLAIM_KINDS: tuple[str, ...] = ("amount", "share", "count", "date", "decision", "vote", "other")
NUMERIC_KINDS: frozenset[str] = frozenset({"amount", "share", "count"})
VERDICTS: frozenset[str] = frozenset({"matches", "partly", "differs", "not_found"})
REGISTER_HITS_MAX = 8

_TIMESTAMP_RE = re.compile(r"\[\d+(?::\d{2})+\]")
_ELLIPSIS_SPLIT_RE = re.compile(r"\.{3,}|…")
_CELL_SPLIT_RE = re.compile(r"[|\t\r\n]+")
_TABLE_FURNITURE_RE = re.compile(r"^[:\-–—\s€]+$")

_RANGE_BETWEEN_RE = re.compile(r"^\s*(?:bis|–|-)\s*$", re.IGNORECASE)
_BETWEEN_PREFIX_RE = re.compile(r"\bzwischen\s+$", re.IGNORECASE)
_AND_BETWEEN_RE = re.compile(r"^\s*und\s*$", re.IGNORECASE)
_LOWER_BOUND_RE = re.compile(r"\b(?:über|mehr\s+als|mindestens)\s+$", re.IGNORECASE)
_UPPER_BOUND_RE = re.compile(r"\b(?:fast|knapp|unter)\s+$", re.IGNORECASE)
_CENT_RANGE_RE = re.compile(
    r"(?<!\d)(\d+(?:,\d+)?)\s*(bis|–|-|und)\s*(\d+(?:,\d+)?)\s*(?:cent|ct\.?)\b",
    re.IGNORECASE,
)
_CENT_SINGLE_RE = re.compile(
    r"(?<!\d)(\d+(?:,\d+)?)\s*(?:cent|ct\.?)\b",
    re.IGNORECASE,
)
_HALF_RE = re.compile(r"\b(?:eine[rn]?\s+)?halben?\s+(?=(?:Million|Milliarde))", re.IGNORECASE)

# "§ 71 Abs. 7": the number of a paragraph is no figure.
_PARAGRAPH_RE = re.compile(r"(?:§+|\b(?:Abs|Nr|Art|Ziff)\.|\b(?:Absatz|Nummer|Artikel|Ziffer|Satz))\s*\d+[a-z]?\b")
# "The figure of more than 700 was greatly exaggerated": the speaker turns the figure down.
_SPEAKER_DISPUTES_RE = re.compile(
    r"\b(?:überzogen|übertrieben|falsch|unzutreffend|unwahr|aus der Luft gegriffen"
    r"|(?:stimm(?:t|en|te|ten)|triff?t|treffen|traf(?:en)?)\b[^.]{0,40}?\bnicht"
    r"|nicht (?:richtig|korrekt|zutreffend|wahr|haltbar))\b",
    re.IGNORECASE,
)
# "At most six members met § 71": what the law allows, not how many there were. Only
# next to a mark of the law, so "at most 991,500 euros loss" stays a figure of its own.
_LEGAL_LIMIT_RE = re.compile(
    r"\b(?:höchstens|maximal|mindestens)\b[^.]{0,120}(?:§|vorschrift|zulässig|gesetzlich)"
    r"|(?:§|vorschrift|zulässig|gesetzlich)[^.]{0,120}\b(?:höchstens|maximal|mindestens)\b",
    re.IGNORECASE,
)
_ABOUT_THE_LAW_RE = re.compile(
    r"§|gesetz|vorschrift|vorgeschrieb|zulässig|erlaub|dürf|darf|höchstens|maximal|mindestens", re.IGNORECASE)
# A "matches" whose own note says the document does not say so.
_NOTE_DENIES_RE = re.compile(
    r"\baber (?:nicht|kein\w*)\b|\bnicht (?:ausdrücklich )?(?:bestätigt|belegt|genannt|erwähnt)\b", re.IGNORECASE,
)
#: "The transcript says so" confirms nothing: on 21.12.2026 a birthday was "confirmed" that way.
_NOTE_CITES_SPEECH_RE = re.compile(r"\bTranskript|\bkeine (?:wörtliche )?Bestätigung\b", re.IGNORECASE)


def _format_euro_from_cent(raw_num: str) -> str:
    val = float(raw_num.replace(",", ".")) / 100.0
    s = f"{val:.4f}".rstrip("0")
    int_part, _, dec_part = s.partition(".")
    if len(dec_part) < 2:
        dec_part = dec_part.ljust(2, "0")
    return f"{int_part},{dec_part}"


def _normalize_cents(text: str) -> str:
    """Convert Cent amounts (e.g. ``10 Cent`` → ``0,10 Euro``) and spoken halves
    (``eine halbe Million`` → ``0,5 Million``) before number guards."""
    if not text:
        return ""
    text = _HALF_RE.sub("0,5 ", text)
    out = _CENT_RANGE_RE.sub(
        lambda m: (
            f"{_format_euro_from_cent(m.group(1))} {m.group(2)} "
            f"{_format_euro_from_cent(m.group(3))} Euro"
        ),
        text,
    )
    return _CENT_SINGLE_RE.sub(
        lambda m: f"{_format_euro_from_cent(m.group(1))} Euro",
        out,
    )

CANDIDATE_RE: re.Pattern[str] = re.compile(
    r"\d"
    r"|(?<![a-zäöüß])(?:null|eins|zwei|drei|vier|fünf|sechs|sieben|acht|neun|zehn|"
    r"elf|zwölf|dreizehn|vierzehn|fünfzehn|sechzehn|siebzehn|achtzehn|neunzehn|"
    r"zwanzig|dreißig|vierzig|fünfzig|sechzig|siebzig|achtzig|neunzig|"
    r"hundert|tausend|drittel|viertel|hälfte)(?![a-zäöüß])"
    r"|million|milliard|prozent|euro|cent\b"
    r"|beschlossen|abgelehnt|zugestimmt|einstimmig|beschluss|vorlage|"
    r"mehrheit|minderheit|enthaltung|gegenstimme|vertagt|abgesetzt|zurückgezogen|"
    r"protokoll|satzung|haushalt|wirtschaftsplan|finanzplan|gutachten|"
    r"festgelegt|festgesetzt|verabschiedet|abgestimmt|verdoppelt|halbiert|"
    r"(?<![a-zäöüß])laut(?![a-zäöüß])|steht\s+(?:in|da|dort)\b|heißt\s+es\b",
    re.IGNORECASE,
)

GATE_INSTRUCTIONS = (
    "Enthält dieser Transkript-Ausschnitt einer Stadtratssitzung mindestens eine "
    "konkrete, anhand von Ratsunterlagen prüfbare Tatsachenbehauptung — also "
    "einen genannten Geldbetrag, Prozentsatz, eine Anzahl, ein Datum oder eine "
    "Frist zu einem benannten Gegenstand, oder eine konkrete Aussage darüber, was "
    "beschlossen wurde oder wie eine Abstimmung ausging? "
    "Nein bei Meinungen, Forderungen, Prognosen, Verfahrensführung der "
    "Sitzungsleitung (Aufruf, Worterteilung, laufendes Auszählen), Begrüßungen, "
    "Aussagen über Presseberichte sowie vagen Bemerkungen ohne konkreten Wert und "
    "Gegenstand (etwa „da kommt noch mehr dazu“, „das ist teurer geworden“)."
)

DETECT_SYSTEM = """Du hörst live eine Sitzung des Oldenburger Stadtrats mit (automatisches
Transkript aus Spracherkennung). Ziehe aus dem aktuellen Transkript-Fenster alle
prüfbaren Tatsachenbehauptungen, die sich anhand der Sitzungsunterlagen
bestätigen oder widerlegen ließen. Antworte NUR mit JSON:
{"claims": [{"quote": "<wörtliches Zitat aus dem Fenster>",
             "statement": "<die Behauptung als ein eigenständiger deutscher Satz>",
             "kind": "amount|share|count|date|decision|vote|other",
             "complete": true|false}]}

Gehe das Fenster Satz für Satz durch und entscheide bei jedem Satz neu. Mehrere
Behauptungen in einem Fenster sind normal.

Was eine Behauptung IST:
- Eine konkrete Tatsachenaussage über Vergangenheit, Gegenwart oder das, worüber
  gerade beraten wird: ein Geldbetrag (amount), ein Prozentsatz oder Anteil
  (share), eine Anzahl (count), ein Datum, Jahr oder eine Frist zu einem
  benannten Gegenstand (date), ein benannter Beschluss (decision), ein
  Abstimmungsergebnis (vote).
- Auch ohne Zahl (other), wenn sie etwas Bestimmtes über einen benannten
  Gegenstand sagt: dass es etwas gibt, gab oder nicht gab, wer zuständig ist,
  was in Vorlage, Vertrag oder Haushalt steht („Bislang gab es solche Anträge in
  Oldenburg nicht“, „Im Budget des Amtes ist dafür eine feste Summe vorgesehen“).
- Steckt in einer Meinung oder Forderung eine konkrete Zahl zur Sache, ist die
  Zahl die Behauptung: „Eine Erhöhung um 10 Prozent ist moderat“ → „Die Erhöhung
  beträgt 10 Prozent.“

Was KEINE Behauptung ist:
- Reine Meinungen, Bewertungen, Forderungen, Wünsche, Prognosen, rhetorische Fragen.
- Vage Bemerkungen: „ab 2028 kommt noch mehr dazu“, „das ist teurer geworden“.
- Aussagen über Presseberichte oder darüber, was jemand außerhalb des Rats gesagt hat.
- Was Fraktionen oder Redner heute wollen, beantragen, ablehnen oder vorhin
  gesagt haben („Wir stimmen zu“, „Frau X sagte eben“).
- Persönliches: Lebenslauf, Wohnort, eigene Erlebnisse, Angaben über einzelne
  Privatpersonen.
- Verfahrensführung der Sitzungsleitung: Punkte aufrufen, das Wort erteilen,
  Stimmen auszählen, Pausen; Begrüßungen, Dank, Floskeln.
- Alles, was nur im „KONTEXT DAVOR“ steht.

Strenge Regeln:
- „quote“ steht exakt so im aktuellen Fenster, auch wenn die Spracherkennung
  sich verhört hat.
- „statement“ sagt nur, was „quote“ sagt. Fürwörter („das“, „dort“, „dabei“)
  darfst du mit dem Kontext auflösen, wenn eindeutig ist, was gemeint ist; sonst
  nichts ergänzen, keinen Zeitraum („monatlich“, „jährlich“) und kein Subjekt raten.
- „complete“ ist nur dann true, wenn der Satz im Zitat zu Ende gesprochen und im
  Bezug eindeutig ist. Bricht er ab oder geht er erkennbar weiter: false.
- Höchstens 5 Behauptungen je Fenster. Keine prüfbare Behauptung → {"claims": []}."""

CHECK_SYSTEM = """Du prüfst eine einzelne Tatsachenbehauptung aus einer Sitzung des
Oldenburger Stadtrats ausschließlich anhand der mitgelieferten Unterlagen des
Tagesordnungspunkts. Antworte NUR mit JSON:
{"verdict": "matches|partly|differs|not_found",
 "document_id": <Ganzzahl aus [D<id>] oder null>,
 "quotes": ["<wörtliches Textstück 1>", "..."],
 "note": "<ein nüchterner deutscher Satz: was in den Unterlagen steht>"}

Aufbau der Unterlagen:
- Die Dokumente sind in vier Gruppen gegliedert: „Unterlagen dieses Punkts“,
  „Nachbarpunkte derselben Beratung“, „Verwiesene Vorlagen“ und „Vorgänger
  (Vorjahr)“.
- Zeitbezüge wie „bisher“, „derzeit“, „aktuell“ oder „im letzten Jahr“ in
  einer Behauptung beziehen sich meist auf den Vorgänger (Vorjahr); prüfe die
  Vorlagennummer und das Jahr in der Dokument-Überschrift.

Regeln:
- Nutze NIEMALS Weltwissen oder Annahmen außerhalb der Unterlagen.
- Prüfe zusätzlich „WORTLAUT IM TRANSKRIPT“: Überinterpretiert „BEHAUPTUNG“ den
  Transkript-Wortlaut (z. B. abgebrochener Satz, verschluckte Wörter, falscher
  Zeitraum monatlich/jährlich oder unklarer Bezug), antworte „not_found“.
- „matches“: Die Unterlagen belegen die gesamte Aussage (gerundete Angaben wie
  „rund 2,4 Millionen“ für „2.412.000 €“ sowie zutreffende Spannen wie „30 bis
  38 Millionen“ für „32.811.840 €“ gelten als übereinstimmend).
- „partly“: NUR wenn ein konkreter Teil der Behauptung wörtlich in den
  Unterlagen bestätigt wird und die Unterlagen zum übrigen Teil nichts sagen.
  Dann nennt „note“ klar, welcher Teil belegt ist und welcher nicht in den
  Unterlagen steht.
- „differs“: NUR wenn die Unterlagen ausdrücklich DENSELBEN Sachverhalt mit
  einem ANDEREN Wert oder gegenteiligem Inhalt nennen (gleicher Gegenstand,
  gleicher Zeitraum, gleiche Einheit, gleiches Jahr). Verschiedene Posten,
  andere Jahre oder unklare Bezüge sind KEIN Widerspruch → „not_found“. Ebenso
  wenig eine Teilgruppe gegen eine Gesamtzahl oder ein Entwurf („hat der Rat …
  beschlossen“) gegen eine Aussage über frühere Entscheidungen.
- „not_found“: Wenn die Unterlagen dazu nichts sagen oder es sich nicht sicher
  zuordnen lässt (dann document_id null und quotes []).
- Bei „matches“, „partly“ oder „differs“ MUSS „quotes“ eine Liste aus 1 bis 3
  wörtlichen Textstücken aus GENAU EINEM Dokument („document_id“) sein (jedes
  Stück mindestens 6 Zeichen, z. B. Tabellenzeile oder getrennt Bezeichnung und
  Wert), die die Zahl oder Tatsache tragen. KEINE Auslassungspunkte („…“ oder
  „...“) innerhalb eines Textstücks — für mehrere Stellen jeweils ein eigenes
  Textstück angeben. Bei Tabellen die Zeile so zitieren, wie sie dasteht;
  keine Zeilen oder Dokumente vermischen — alle Textstücke müssen aus genau
  dem Dokument mit „document_id“ stammen.
- „note“ ist sachlich, knapp und neutral, z. B.:
  „In der Vorlage stehen 2,4 Mio. € für 2027.“"""

CONFIRM_SYSTEM = """Eine Aussage aus einer Ratssitzung wurde mit einer Textstelle aus den Unterlagen verglichen. Beantworte vier getrennte Fragen. Ob die Aussage stimmt, ist NICHT gefragt. Antworte NUR mit JSON:
{"grund":"<ein kurzer Satz>","satz_vollstaendig":true|false,"gleicher_gegenstand":true|false,"gleicher_bezug":true|false,"werte_verschieden":true|false}
- satz_vollstaendig: Der Wortlaut im Transkript ist ein verständlicher Satz und sagt das, was die Behauptung sagt; nichts wurde ergänzt.
- gleicher_gegenstand: Beide sprechen über dieselbe Sache (dieselbe Gebühr, Tonne, Zahl, Entscheidung), nicht über einen Teilposten, eine andere Größe oder ein anderes Gremium. Nennt die eine Seite eine Gesamtzahl und die andere nur eine Teilgruppe (nur Einzelpersonen, nur Frauen, nur ein Standort): false. Andere Wörter für dieselbe Sache sind in Ordnung; auch ein Vorschlag oder Entwurf, über den gerade beraten wird, zählt als dieselbe Sache.
- gleicher_bezug: Zeitraum (pro Monat ist nicht pro Jahr), Jahr und Einheit passen zusammen. Lies sie an Textstelle, Dokumenttitel und UMGEBUNG ab. false nur, wenn sie verschieden sind oder sich auch daraus nicht ergeben. Der Entwurf einer Satzung oder Verordnung („hat der Rat … beschlossen“) ist noch nicht beschlossen und sagt nichts über frühere Entscheidungen: Spricht die Behauptung über diese, false.
- werte_verschieden: true, wenn die Werte oder Ergebnisse nicht vereinbar sind; false, wenn sie gleich sind, nur gerundet abweichen oder die UMGEBUNG den Wert der Behauptung für dieselbe Sache bestätigt. Nennt das Dokument mehrere Fälle (Größen, Zonen, Varianten) und die Behauptung keinen bestimmten, genügt es, dass sie für einen davon stimmt."""


def _reasoning_extra(effort: str | None) -> dict[str, Any]:
    val = (effort or "").strip().lower()
    if not val or val == "default":
        return {}
    return {"extra_body": {"reasoning": {"effort": val}}}


def is_candidate(text: str) -> bool:
    """Cheap gate before calling a model: true if the window carries a number or document/decision signal."""
    cleaned = _TIMESTAMP_RE.sub(" ", text or "")
    return bool(CANDIDATE_RE.search(cleaned))


def gate(
    window_text: str,
    *,
    item_title: str | None = None,
    model: str = GATE_MODEL,
) -> float | None:
    """Fast Decisions-API gate before ``detect``.

    Returns a ``noul`` score in ``[0, 1]`` estimating whether the window
    contains at least one concrete checkable factual assertion, or ``None`` on
    any failure so the caller falls through to detection.
    """
    cleaned = _TIMESTAMP_RE.sub(" ", window_text or "").strip()
    if not cleaned:
        return None
    state: dict[str, Any] = {"transkript": cleaned}
    if item_title:
        state["tagesordnungspunkt"] = item_title[:300]
    questions: dict[str, dict[str, Any]] = {
        "hat_behauptung": {
            "type": "noul",
            "instructions": GATE_INSTRUCTIONS,
        },
    }
    try:
        answers = llm.decide(
            model=model,
            state=state,
            questions=questions,
            _feature="live_claim_gate",
            timeout=GATE_TIMEOUT_S,
        )
    except Exception:  # noqa: BLE001 — a failed gate must never block detection
        return None
    raw = (answers.get("hat_behauptung") or {}).get("noul")
    if isinstance(raw, (int, float)) and not isinstance(raw, bool):
        return float(raw)
    return None


def _parse_json_object(raw: str) -> dict[str, Any]:
    cleaned = re.sub(r"^```(?:json)?|```$", "", (raw or "").strip(), flags=re.M).strip()
    inner = re.search(r"\{.*\}", cleaned, re.S)
    for candidate in (cleaned, inner.group(0) if inner else ""):
        if not candidate:
            continue
        try:
            data = json.loads(candidate)
        except (json.JSONDecodeError, TypeError):
            continue
        if isinstance(data, dict):
            return data
    return {}


def detect(
    window_text: str,
    *,
    context_before: str = "",
    item_title: str | None = None,
    model: str = DETECT_MODEL,
    cut_off: list[str] | None = None,
) -> list[dict[str, str]]:
    """Extract verifiable factual claims from a single transcript window.

    ``cut_off`` collects the quotes of sentences that go on after the window.
    """
    if not (window_text or "").strip():
        return []
    parts: list[str] = []
    if item_title:
        parts.append(f"TAGESORDNUNGSPUNKT: {item_title}")
    if (context_before or "").strip():
        parts.append(
            "KONTEXT DAVOR (nur zum Verständnis, daraus keine Behauptungen ziehen):\n"
            + context_before.strip()
        )
    parts.append("TRANSKRIPT-FENSTER:\n" + window_text.strip())
    user = "\n\n".join(parts)

    resp = llm.chat_complete(
        model=model,
        _feature="live_claim_detect",
        _allow_empty_response=True,
        messages=[
            {"role": "system", "content": DETECT_SYSTEM},
            {"role": "user", "content": user},
        ],
        temperature=0,
        response_format={"type": "json_object"},
        max_tokens=1500,
        timeout=DETECT_TIMEOUT_S,
    )
    if not getattr(resp, "choices", None):
        return []
    data = _parse_json_object(resp.choices[0].message.content or "")
    raw_claims = data.get("claims")
    if not isinstance(raw_claims, list):
        return []

    clean_window = _TIMESTAMP_RE.sub(" ", window_text)
    # What was said just before goes along: "Also 93 Prozent der Kosten" means nothing alone.
    window_context = "\n".join(t for t in (context_before.strip(), window_text.strip()) if t)
    out: list[dict[str, str]] = []
    for item in raw_claims:
        if not isinstance(item, dict):
            continue
        quote = str(item.get("quote") or "").strip()
        if "complete" in item and item.get("complete") is not True:
            if cut_off is not None and quote:
                cut_off.append(quote)
            continue
        statement = str(item.get("statement") or "").strip()
        kind = str(item.get("kind") or "").strip().lower()
        if not quote or not statement or kind not in CLAIM_KINDS:
            continue
        if not livetracker.quoted(quote, clean_window):
            continue
        out.append({
            "quote": quote,
            "statement": statement,
            "kind": kind,
            "context": window_context,
        })
        if len(out) >= MAX_CLAIMS_PER_WINDOW:
            break
    return out


def register_hits(statement: str, brief: dict[str, Any]) -> list[dict[str, Any]]:
    """Look up numbers from ``statement`` in ``brief['numbers']`` without calling a model."""
    stmt_nums = [
        z for z in fakten_abgleich.zahlen(_normalize_cents(statement or ""), woerter=True)
        if z.art != "jahr"
    ]
    if not stmt_nums:
        return []
    hits: list[dict[str, Any]] = []
    for entry in brief.get("numbers") or []:
        entry_kind = str(entry.get("kind") or "")
        entry_val = float(entry["value"])
        entry_res = float(entry.get("resolution") or 1.0)
        entry_z = fakten_abgleich.Zahl(entry_val, entry_kind, entry_res, 0, 0, "")
        matched = False
        for z in stmt_nums:
            if z.art and entry_kind != z.art:
                continue
            if fakten_abgleich.passt(z, entry_val) or fakten_abgleich.passt(entry_z, z.wert):
                matched = True
                break
        if matched:
            hits.append(entry)
    hits.sort(key=lambda e: 0 if e.get("kind") in ("€", "%") else 1)
    return hits[:REGISTER_HITS_MAX]


#: Footer, letterhead and page number between the halves of a sentence.
PAGE_BREAK_CHARS = 600
#: Only sentences: what is shorter is mostly a table row, and there every cell counts.
PAGE_BREAK_MIN_CHARS = 60
_DIVIDED_WORD_RE = re.compile(r"(?<=[A-Za-zÄÖÜäöüß])(-\s+)(?=([A-Za-zÄÖÜäöüß]))")


def _norm_with_map(text: str) -> tuple[str, list[int]]:
    """Lowercase and collapse whitespace runs (incl. tabs/newlines) to single spaces, tracking original indices.

    A word divided at the end of a line is one word again: the PDF has "ver- traglich"
    and "EU- Beihilfe", the checker quotes "vertraglich" and "EU-Beihilfe". That alone
    dropped the 18.96 million of the stadium from the results on 21.12.2026.
    """
    chars: list[str] = []
    positions: list[int] = []
    in_space = True  # skip leading whitespace
    text = text or ""
    skip = {i for m in _DIVIDED_WORD_RE.finditer(text)
            for i in range(m.start() + (not m.group(2).islower()), m.end(1))}
    for idx, ch in enumerate(text):
        if idx in skip:
            continue
        if ch.isspace():
            if not in_space:
                chars.append(" ")
                positions.append(idx)
                in_space = True
        else:
            chars.append(ch.lower())
            positions.append(idx)
            in_space = False
    if chars and chars[-1] == " ":
        chars.pop()
        positions.pop()
    return "".join(chars), positions


def _norm_ws(text: str) -> str:
    return " ".join((text or "").lower().split())


def _cell_pattern(cell: str) -> re.Pattern[str]:
    """Regex matching ``cell`` as a whole token sequence (never inside a longer number or word)."""
    pre = ""
    if cell[0].isdigit():
        pre = r"(?<![0-9a-zäöüß.,])"
    elif cell[0].isalpha():
        pre = r"(?<![0-9a-zäöüß])"
    post = ""
    if cell[-1].isdigit():
        post = r"(?![0-9a-zäöüß]|[.,]\d)"
    elif cell[-1].isalpha():
        post = r"(?![0-9a-zäöüß])"
    return re.compile(pre + re.escape(cell) + post)


def _find_cells_in_doc(fragment: str, doc_text: str) -> int | None:
    """Fallback for table fragments: split into cells and match all cells on one
    physical line, or in order within a window of at most 3 consecutive non-empty lines."""
    raw_cells = _CELL_SPLIT_RE.split(fragment or "")
    cells = [
        norm
        for c in raw_cells
        if (norm := _norm_ws(c)) and not _TABLE_FURNITURE_RE.fullmatch(norm)
    ]
    if len(cells) < 2:
        return None
    patterns = [_cell_pattern(c) for c in cells]

    non_empty: list[tuple[int, str]] = []
    pos = 0
    for raw_line in (doc_text or "").splitlines(keepends=True):
        norm_line = _norm_ws(raw_line)
        if norm_line:
            if all(p.search(norm_line) for p in patterns):
                return pos
            non_empty.append((pos, norm_line))
        pos += len(raw_line)

    # One-cell-per-line layout: accept all cells in order within at most 3 consecutive non-empty lines.
    first_pat = patterns[0]
    for i, (line_pos, line_norm) in enumerate(non_empty):
        if not first_pat.search(line_norm):
            continue
        window = " ".join(ln for _, ln in non_empty[i:i + 3])
        cursor = 0
        matched_all = True
        for pat in patterns:
            m = pat.search(window, cursor)
            if not m:
                matched_all = False
                break
            cursor = m.end()
        if matched_all:
            return line_pos
    return None


def _words_at(words: str, hay: str, start: int, end: int) -> int | None:
    """Where ``words`` stand in this stretch as whole words ("5,40" is not in "15,40")."""
    m = re.compile(rf"(?<![\w.,]){re.escape(words)}(?![\w]|[.,]\d)").search(hay, start, end)
    return m.start() if m else None


def _find_quote(
    quote: str,
    doc_text: str,
    threshold: float = QUOTE_MIN_RATIO,
    min_len: int = MIN_QUOTE_FRAGMENT_CHARS,
) -> int | None:
    """Return the start offset of ``quote`` in ``doc_text``, or ``None`` if not quoted."""
    needle, _ = _norm_with_map(quote)
    if len(needle) < min_len:
        return None
    hay, hay_map = _norm_with_map(doc_text)
    if not hay:
        return None
    idx = hay.find(needle)
    if idx >= 0:
        return hay_map[idx]
    match = difflib.SequenceMatcher(None, hay, needle, autojunk=False).find_longest_match(
        0, len(hay), 0, len(needle)
    )
    if match.size >= threshold * len(needle):
        return hay_map[match.a]
    # A sentence across a page break: the footer and the page number stand between its
    # halves. Both have to be there word for word, in order and close together.
    if len(needle) >= PAGE_BREAK_MIN_CHARS:
        head, tail = needle[:match.b].strip(), needle[match.b + match.size:].strip()
        end = match.a + match.size
        before = _words_at(head, hay, max(0, match.a - PAGE_BREAK_CHARS), match.a) if head else match.a
        after = _words_at(tail, hay, end, end + PAGE_BREAK_CHARS) if tail else end
        if before is not None and after is not None:
            return hay_map[before]
    return _find_cells_in_doc(quote, doc_text)


def _parse_doc_id(raw: Any) -> int | None:
    if isinstance(raw, bool) or raw is None:
        return None
    if isinstance(raw, int):
        return raw
    s = str(raw).strip()
    if s.startswith(("D", "d")):
        s = s[1:].strip()
    return int(s) if s.isdigit() else None


def _extract_quote_fragments(answer: dict[str, Any]) -> list[str]:
    """Extract literal quote sub-fragments, splitting on ``...`` / ``…`` and dropping short scraps."""
    raw_list = answer.get("quotes")
    raw_frags: list[str] = []
    if isinstance(raw_list, list):
        raw_frags = [str(q).strip() for q in raw_list if isinstance(q, str) and str(q).strip()]
    if not raw_frags:
        single = str(answer.get("quote") or "").strip()
        if single:
            raw_frags = [single]

    subfrags: list[str] = []
    for frag in raw_frags:
        for part in _ELLIPSIS_SPLIT_RE.split(frag):
            cleaned = part.strip()
            if len(_norm_with_map(cleaned)[0]) < MIN_QUOTE_FRAGMENT_CHARS:
                continue
            subfrags.append(cleaned)
            if len(subfrags) >= MAX_QUOTE_SUBFRAGMENTS:
                return subfrags
    return subfrags


def _numbers_match(s: fakten_abgleich.Zahl, q: fakten_abgleich.Zahl) -> bool:
    if s.art and q.art and s.art != q.art:
        return False
    return fakten_abgleich.passt(s, q.wert) or fakten_abgleich.passt(q, s.wert)


_NumReq = tuple[str, float, float, str, fakten_abgleich.Zahl | None]


def _extract_requirements(statement: str) -> list[_NumReq]:
    """Parse statement numbers into exact, range, lower-bound or upper-bound requirements."""
    text = _normalize_cents(statement or "")
    stmt_nums = [z for z in fakten_abgleich.zahlen(text, woerter=True) if z.art != "jahr"]
    reqs: list[_NumReq] = []
    i = 0
    while i < len(stmt_nums):
        a = stmt_nums[i]
        if i + 1 < len(stmt_nums):
            b = stmt_nums[i + 1]
            between = text[a.ende:b.pos]
            before = text[max(0, a.pos - 20):a.pos]
            kinds_ok = not (a.art and b.art and a.art != b.art)
            is_range = kinds_ok and (
                bool(_RANGE_BETWEEN_RE.fullmatch(between))
                or (bool(_BETWEEN_PREFIX_RE.search(before)) and bool(_AND_BETWEEN_RE.fullmatch(between)))
            )
            if is_range:
                lo, hi = sorted((abs(a.wert), abs(b.wert)))
                reqs.append(("range", lo, hi, a.art or b.art, None))
                i += 2
                continue

        before = text[max(0, a.pos - 24):a.pos]
        val = abs(a.wert)
        if _LOWER_BOUND_RE.search(before):
            reqs.append(("lower", val, val * 1.5, a.art, a))
        elif _UPPER_BOUND_RE.search(before):
            reqs.append(("upper", val * 0.8, val, a.art, a))
        else:
            reqs.append(("exact", val, val, a.art, a))
        i += 1
    return reqs


def _req_satisfied(req: _NumReq, quote_nums: list[fakten_abgleich.Zahl]) -> bool:
    mode, lo, hi, kind, zahl_obj = req
    for q in quote_nums:
        if kind and q.art and kind != q.art:
            continue
        qv = abs(q.wert)
        if mode == "range":
            if lo <= qv <= hi:
                return True
        elif mode == "lower":
            if lo <= qv <= hi:
                return True
        elif mode == "upper":
            if lo <= qv < hi:
                return True
        elif zahl_obj is not None and _numbers_match(zahl_obj, q):
            return True
    return False


def _figures(quote: str) -> list[fakten_abgleich.Zahl]:
    """The figures of a quoted passage ("rund sieben Minuten" too), without years and paragraph numbers."""
    text = _PARAGRAPH_RE.sub(lambda m: " " * len(m.group()), _normalize_cents(quote))
    return [z for z in fakten_abgleich.zahlen(text, woerter=True) if z.art != "jahr"]


def _same_figure(req: _NumReq, quote_nums: list[fakten_abgleich.Zahl]) -> bool:
    """Whether the claimed figure stands in the quote — stricter than ``_req_satisfied``.

    Used to take a correction back. ``fakten_abgleich.passt`` reads "30 Euro" as
    rounded to tens, so the 35 euros of the document counted as agreement and a
    real mistake was shown as a mere note (session of 02.11.2026).
    """
    if _req_derived(req, quote_nums):
        return True
    claimed = req[4]
    if req[0] != "exact" or claimed is None:
        return _req_satisfied(req, quote_nums)
    near = [q for q in quote_nums
            if abs(abs(q.wert) - abs(claimed.wert)) <= ROUNDING_MAX_SHARE * abs(claimed.wert)]
    return _req_satisfied(req, near)


def _years(text: str) -> set[int]:
    return {int(z.wert) for z in fakten_abgleich.zahlen(text) if z.art == "jahr"}


def _derived(kind: str, quote_nums: list[fakten_abgleich.Zahl]) -> list[float]:
    """Figures that follow from two quoted amounts, in the unit ``kind``.

    Speakers calculate: "93 Prozent" for 50 of 54 euros, "10 Cent mehr" for
    0,70 → 0,80. Only amounts quoted next to each other count: with enough of
    them, some pair gives any percentage.
    """
    amounts = [abs(z.wert) for z in quote_nums if z.art == "€" and z.wert][:DERIVED_MAX_AMOUNTS]
    pairs = [(min(p), max(p)) for p in zip(amounts, amounts[1:], strict=False) if p[0] != p[1]]
    if kind == "€":
        return [b - a for a, b in pairs]
    if kind == "%":
        return [100 * x for a, b in pairs
                for x in (a / b, 1 - a / b, (b - a) / a, a / (a + b), b / (a + b))]
    return []


def _req_derived(req: _NumReq, quote_nums: list[fakten_abgleich.Zahl]) -> bool:
    """Whether the claimed figure can be worked out from the quoted amounts."""
    mode, lo, hi, kind, claimed = req
    figures = _derived(kind, quote_nums)
    if mode == "exact" and claimed is not None:
        return any(fakten_abgleich.passt(claimed, x) for x in figures)
    return any(lo <= x <= hi for x in figures)


def numbers_confirmed(
    statement: str,
    quote_text: str,
    *,
    quote_nums: list[fakten_abgleich.Zahl] | None = None,
) -> bool:
    """Return whether all required numbers (including ranges and bounds) in ``statement``
    are confirmed by ``quote_text``."""
    reqs = _extract_requirements(statement)
    q_nums = (
        quote_nums
        if quote_nums is not None
        else _figures(quote_text or "")
    )
    unit_reqs = [r for r in reqs if r[3] in ("€", "%")]
    required = unit_reqs if unit_reqs else [r for r in reqs if r[0] != "exact"]
    return all(_req_satisfied(r, q_nums) or _req_derived(r, q_nums) for r in required)


def _cited_document(
    doc_id: int | None, fragments: list[str], documents: list[dict[str, Any]],
) -> tuple[dict[str, Any] | None, list[tuple[str, int]]]:
    """Return the document the quotes really stand in, with the found fragments.

    The checker sometimes quotes word for word but names the neighbouring
    document. The quote decides: if the named document holds none of the
    fragments, the one holding ALL of them is the source. Last year's documents
    never step in — the same line there is another year's fact.
    """
    def found_in(doc: dict[str, Any]) -> list[tuple[str, int]]:
        text = str(doc.get("text") or "")
        hits: list[tuple[str, int]] = []
        for fragment in fragments if text else []:
            pos = _find_quote(fragment, text, min_len=MIN_QUOTE_FRAGMENT_CHARS)
            if pos is not None:
                hits.append((fragment, pos))
                continue
            # A table header and a row further down, quoted as one piece: take the lines.
            lines = [ln.strip() for ln in fragment.splitlines() if ln.strip()]
            for line in lines if len(lines) > 1 else []:
                pos = _find_quote(line, text, min_len=MISPLACED_QUOTE_MIN_CHARS)
                if pos is not None:
                    hits.append((line, pos))
        return hits

    named = next((d for d in documents if doc_id is not None and d.get("document_id") == doc_id), None)
    if named is None:
        return None, []
    found = found_in(named)
    if found or max((len(f) for f in fragments), default=0) < MISPLACED_QUOTE_MIN_CHARS:
        return named, found
    for doc in documents:
        if doc is named or doc.get("scope") == "predecessor":
            continue
        elsewhere = found_in(doc)
        if elsewhere and len(elsewhere) >= len(fragments):
            return doc, elsewhere
    return named, []


def apply_guards(claim: dict[str, Any], answer: dict[str, Any], brief: dict[str, Any]) -> dict[str, Any]:
    """Verify a model verdict mechanically against the brief's document texts and numbers.

    Pure function with no model call. Unfound quote fragments are dropped rather
    than immediately fatal; number guards then run exclusively over the verified
    fragments. Keeps ``raw`` whenever a guard fired or a fragment was dropped.
    """
    verdict = str(answer.get("verdict") or "").strip().lower()
    note = str(answer.get("note") or "").strip()
    if verdict not in ("matches", "partly", "differs"):
        return {
            "verdict": "not_found",
            "guard": None,
            "source": None,
            "note": note,
            "raw": None,
            "dropped_quotes": 0,
        }

    doc_id = _parse_doc_id(answer.get("document_id"))
    fragments = _extract_quote_fragments(answer)
    doc, found = _cited_document(doc_id, fragments, brief.get("documents") or [])

    if doc is None or not fragments:
        return {
            "verdict": "not_found",
            "guard": "quote",
            "source": None,
            "note": note,
            "raw": dict(answer),
            "dropped_quotes": len(fragments),
        }

    dropped_quotes = max(0, len(fragments) - len(found))
    if not found:
        return {
            "verdict": "not_found",
            "guard": "quote",
            "source": None,
            "note": note,
            "raw": dict(answer),
            "dropped_quotes": dropped_quotes,
        }

    found_frags = [frag for frag, _ in found]
    first_pos = found[0][1]
    guard: str | None = None

    def rejected(reason: str) -> dict[str, Any]:
        return {
            "verdict": "not_found",
            "guard": reason,
            "source": None,
            "note": note,
            "raw": dict(answer),
            "dropped_quotes": dropped_quotes,
        }

    kind = str(claim.get("kind") or "").strip().lower()
    statement = str(claim.get("statement") or "")
    quote_nums = [z for frag in found_frags for z in _figures(frag)]
    reqs = _extract_requirements(statement)
    numeric = kind in NUMERIC_KINDS
    if verdict == "matches":
        if numeric and not numbers_confirmed(statement, "", quote_nums=quote_nums):
            return rejected("numbers_missing")
        if _NOTE_DENIES_RE.search(note) or (_NOTE_CITES_SPEECH_RE.search(note) and not reqs):
            return rejected("note_denies")
    elif verdict == "partly":
        if numeric and not any(_req_satisfied(r, quote_nums) or _req_derived(r, quote_nums) for r in reqs):
            return rejected("numbers_missing")
    else:  # differs
        if numeric and (not quote_nums or not reqs):
            return rejected("numbers_missing")
        years = _years(statement)
        if not reqs and not years:
            # Without a figure a contradiction is a matter of wording, a legal view or
            # a name the speech recognition misheard ("Behrens" for "Berends"): every
            # such correction in the replayed debates was a false alarm. So: a note.
            verdict, guard = "partly", "no_figure"
        elif _SPEAKER_DISPUTES_RE.search(statement):
            # Somebody else's figure, quoted to contradict it: the documents side with the speaker.
            verdict, guard = "partly", "speaker_disputes"
        elif kind == "count" and _LEGAL_LIMIT_RE.search(" ".join(found_frags)) and not _ABOUT_THE_LAW_RE.search(statement):
            verdict, guard = "partly", "legal_limit"
        elif all(_same_figure(r, quote_nums) for r in reqs) and (
            numeric or years <= _years(" ".join(found_frags))
        ):
            # The figure is right, something around it is not ("the city STILL
            # pays 50 euros"). No correction, but the note is worth reading.
            verdict, guard = "partly", "numbers_agree"

    page = item_brief.page_of(doc.get("page_offsets"), first_pos)
    return {
        "verdict": verdict,
        "guard": guard,
        "source": {
            "document_id": int(doc["document_id"]),
            "label": doc.get("label") or "",
            "scope": doc.get("scope") or "item",
            "url": doc.get("url"),
            "page": page,
            "quote": " … ".join(found_frags),
        },
        "note": note,
        "raw": dict(answer) if guard or dropped_quotes > 0 else None,
        "dropped_quotes": dropped_quotes,
    }


def passage_text(quote: str) -> str:
    """A cited passage as one readable line: table cells separated by a dot, no table frame."""
    lines = []
    for line in (quote or "").splitlines():
        cells = [" ".join(c.split()) for c in re.split(r"[|\t]", line)]
        cells = [c for c in cells if c and not _TABLE_FURNITURE_RE.fullmatch(c)]
        if cells:
            lines.append(" · ".join(cells))
    return " ".join(lines)


def figure_marks(verdict: str, said: str, passage: str, note: str = "") -> tuple[list[list[int]], list[list[int]]]:
    """The figures that decide a verdict, as ``[start, end]`` in what was said and in the passage.

    For a correction these are the figure nobody finds in the documents and the
    one the note names instead; for a confirmed claim the figures found in both.
    """
    def figures(text: str, words: bool = False) -> list[fakten_abgleich.Zahl]:
        masked = _PARAGRAPH_RE.sub(lambda m: " " * len(m.group()), text or "")
        return [z for z in fakten_abgleich.zahlen(masked, woerter=words) if z.art != "jahr"]

    def same(a: fakten_abgleich.Zahl, b: fakten_abgleich.Zahl) -> bool:
        x, y = abs(a.wert), abs(b.wert)
        if not a.art and b.art == "€" and abs(x / 100 - y) <= MARK_TOLERANCE * y:
            return True  # "10 Cent" is read as a bare 10, the document writes 0,10 €
        return not (a.art and b.art and a.art != b.art) and abs(x - y) <= MARK_TOLERANCE * max(x, y)

    spoken, written, noted = figures(said, words=True), figures(passage), figures(note)
    if verdict == "matches":
        left = [z for z in spoken if any(same(z, w) for w in written)]
        right = [w for w in written if any(same(z, w) for z in left)]
    else:
        left = [z for z in spoken if not any(same(z, w) for w in written)]
        # "for 35 euros, and that for ten years": the euros are the point.
        left = [z for z in left if z.art] or left
        left = [z for z in left if any(same(z, n) for n in noted)] or left
        units = {z.art for z in left}
        right = [w for w in written if w.art in units and any(same(n, w) for n in noted)
                 and not any(same(z, w) for z in spoken)]
    first = {round(w.wert, 4): w for w in reversed(right)}  # a table repeats the same value over years
    return ([[z.pos, z.ende] for z in left],
            [[w.pos, w.ende] for w in sorted(first.values(), key=lambda w: w.pos)])


_DATA_ROW_VALUE_RE = re.compile(r"€|\d+,\d+")


def _is_pipe_row(line: str) -> bool:
    s = line.strip()
    return s.startswith("|") and s.count("|") >= 2


def _is_tab_row(line: str) -> bool:
    return "\t" in line and bool(line.strip())


def _is_table_separator(line: str) -> bool:
    cells = [c.strip() for c in line.strip().strip("|").split("|")]
    return all(not c or bool(_TABLE_FURNITURE_RE.fullmatch(c)) for c in cells)


def table_header_above(doc_text: str, pos: int) -> str:
    """Return the table header line(s) above character offset ``pos``, or ``""``.

    Handles pipe-delimited Markdown tables and tab-separated tables extracted
    from council PDFs so the second-opinion checker sees column years and
    labels that stand above the matched data row.
    """
    if not doc_text or pos < 0 or pos >= len(doc_text):
        return ""
    lines = doc_text.splitlines(keepends=True)
    if not lines:
        return ""
    offset = 0
    row_idx = len(lines) - 1
    for i, raw in enumerate(lines):
        if offset <= pos < offset + len(raw):
            row_idx = i
            break
        offset += len(raw)

    cur = lines[row_idx].rstrip("\r\n")
    if _is_pipe_row(cur):
        same_table = _is_pipe_row
    elif _is_tab_row(cur):
        same_table = _is_tab_row
    else:
        return ""

    top = row_idx
    while top > 0 and (row_idx - top) < 60:
        prev = lines[top - 1].rstrip("\r\n")
        if not same_table(prev):
            break
        top -= 1
    if top == row_idx:
        return ""

    headers: list[str] = []
    for i in range(top, min(row_idx, top + 4)):
        line = lines[i].rstrip("\r\n")
        if _is_pipe_row(line) and _is_table_separator(line):
            continue
        if _DATA_ROW_VALUE_RE.search(line):
            break
        cleaned = line.strip()
        if cleaned:
            headers.append(cleaned)
        if len(headers) >= 3:
            break
    return "\n".join(headers)


def passage_context(doc_text: str, positions: list[int]) -> str:
    """Return the start of the document and the text around the cited positions.

    A cited line often carries the value but not the year: that stands in the
    subject line or two sentences earlier. Without it the second opinion turned
    down real contradictions ("the year does not follow from the passage" —
    every planted error lost on 22.12.2026 was lost this way).
    """
    text = doc_text or ""
    if not text.strip() or not positions:
        return ""
    spans = [(0, min(len(text), CONTEXT_HEAD_CHARS))]
    for pos in positions[:MAX_QUOTE_SUBFRAGMENTS]:
        start = max(0, pos - CONTEXT_BEFORE_CHARS)
        spans.append((start, min(len(text), pos + CONTEXT_AFTER_CHARS)))
    merged: list[tuple[int, int]] = []
    for start, end in sorted(spans):
        if merged and start <= merged[-1][1]:
            merged[-1] = (merged[-1][0], max(merged[-1][1], end))
        else:
            merged.append((start, end))
    parts = (re.sub(r"[ \t]*\n\s*", "\n", text[a:b]).strip() for a, b in merged)
    return "\n[…]\n".join(p for p in parts if p)


def _document_label_for_confirm(doc: dict[str, Any] | None) -> str:
    if not doc:
        return ""
    label = str(doc.get("label") or "").strip()
    tn = str(doc.get("template_number") or "").strip()
    if tn and tn not in label:
        return f"Vorlage {tn} {label}".strip()
    return label


def _source_setting(brief: dict[str, Any], source: dict[str, Any] | None) -> tuple[str, str, str]:
    """Return ``(document_label, header_lines, context)`` for a verified source dict."""
    if not source:
        return "", "", ""
    doc_id = source.get("document_id")
    doc = next(
        (d for d in brief.get("documents") or [] if d.get("document_id") == doc_id),
        None,
    )
    if not doc:
        return str(source.get("label") or ""), "", ""
    doc_label = _document_label_for_confirm(doc)
    doc_text = str(doc.get("text") or "")
    fragments = [f.strip() for f in str(source.get("quote") or "").split(" … ") if f.strip()]
    positions = [
        pos for f in fragments
        if (pos := _find_quote(f, doc_text, min_len=MIN_QUOTE_FRAGMENT_CHARS)) is not None
    ]
    if not positions:
        return doc_label, "", ""
    return doc_label, table_header_above(doc_text, positions[0]), passage_context(doc_text, positions)


def _parse_confirm_answer(data: dict[str, Any]) -> tuple[bool, dict[str, Any]]:
    """Evaluate the four independent boolean questions from ``confirm_differs``."""
    info: dict[str, Any] = {
        field: (data.get(field) if isinstance(data.get(field), bool) else None)
        for field in CONFIRM_FIELDS
    }
    info["grund"] = str(data.get("grund") or "").strip()
    passed = all(info[field] is True for field in CONFIRM_FIELDS)
    return passed, info


def confirm_differs(
    claim: dict[str, Any],
    source_quote: str,
    note: str = "",
    *,
    document_label: str = "",
    table_header: str = "",
    context: str = "",
    model: str = CONFIRM_MODEL,
    effort: str | None = CONFIRM_EFFORT,
) -> tuple[bool, dict[str, Any]]:
    """Second-opinion check on ``differs`` by a different model family.

    Asks four separate boolean questions (``satz_vollstaendig``,
    ``gleicher_gegenstand``, ``gleicher_bezug``, ``werte_verschieden``) plus
    ``grund``. A vote counts as yes only when all four are ``True``, and
    ``differs`` survives only with the majority of ``CONFIRM_VOTES``. If missing
    answers decided it, the info carries ``failed: True`` — an outage must not
    look like a considered "no".
    """
    _ = note  # kept in signature for callers; intentionally omitted to avoid biasing the judge
    transcript = str(claim.get("context") or claim.get("quote") or "").strip()
    statement = str(claim.get("statement") or "").strip()
    passage = f"{table_header}\n{source_quote}" if table_header else source_quote
    user = (
        f"TRANSKRIPT: {transcript}\n"
        f"BEHAUPTUNG: {statement}\n"
        f"DOKUMENT: {document_label or '(ohne Angabe)'}\n"
        f"TEXTSTELLE: {passage}"
    )
    if context:
        user += f"\nUMGEBUNG DER TEXTSTELLE (Anfang des Dokuments und Text um die Stelle):\n{context}"
    def vote(_: int) -> tuple[bool, dict[str, Any]] | None:
        try:
            resp = llm.chat_complete(
                model=model,
                _feature="live_claim_confirm",
                _allow_empty_response=True,
                messages=[
                    {"role": "system", "content": CONFIRM_SYSTEM},
                    {"role": "user", "content": user},
                ],
                temperature=0,
                response_format={"type": "json_object"},
                max_tokens=600,
                timeout=CONFIRM_TIMEOUT_S,
                **_reasoning_extra(effort),
            )
            data = (
                _parse_json_object(resp.choices[0].message.content or "")
                if getattr(resp, "choices", None)
                else {}
            )
        except Exception as exc:  # noqa: BLE001 — never keep `differs` on a failed confirmation
            log.warning("Second opinion failed: %s", exc)
            return None
        return _parse_confirm_answer(data) if data else None

    with ThreadPoolExecutor(max_workers=CONFIRM_VOTES) as pool:
        votes = [v for v in pool.map(vote, range(CONFIRM_VOTES)) if v is not None]
    yes = sum(ok for ok, _ in votes)
    passed = yes * 2 > CONFIRM_VOTES
    if not passed and (yes + CONFIRM_VOTES - len(votes)) * 2 > CONFIRM_VOTES:
        # The missing votes would have decided it: an outage, not a "no".
        return False, {**{f: None for f in CONFIRM_FIELDS}, "grund": "", "failed": True,
                       "votes": f"{yes}/{len(votes)}"}
    info = next((i for ok, i in votes if ok == passed), votes[0][1])
    return passed, {**info, "votes": f"{yes}/{len(votes)}"}


def _retry_hint(
    guarded: dict[str, Any], kind: str, statement: str, register: list[dict[str, Any]],
) -> str | None:
    """What to tell the checker before a second try, or ``None`` if the answer stands.

    An empty string means: ask again as is. Three outcomes say little about the
    claim: a quote that stands nowhere, a "matches" whose quote does not carry
    the figure, and a hasty "not found" on a figure the documents do carry.
    """
    guard = guarded["guard"]
    if guard == "quote":
        return ("Deine letzte Antwort zitierte ein Textstück, das so in keinem Dokument steht. "
                "Zitiere zeichengenau oder antworte „not_found“.")
    if guard == "numbers_missing":
        return ("Deine letzte Antwort zitierte ein Textstück ohne die Zahl der Behauptung. Zitiere "
                "die Stelle mit der Zahl; ist sie aus Beträgen berechnet, zitiere genau diese "
                "Beträge. Steht sie nicht da, antworte „not_found“.")
    if guarded["verdict"] != "not_found" or guard is not None or kind not in NUMERIC_KINDS:
        return None
    wanted = [z for z in fakten_abgleich.zahlen(_normalize_cents(statement), woerter=True)
              if z.art in ("€", "%")]
    kinds = {z.art for z in wanted}
    note = guarded["note"]
    if kinds & {z.art for z in fakten_abgleich.zahlen(_normalize_cents(note))}:
        # "Not found — the documents say 2.2 to 5.4 percent" is a contradiction
        # the checker saw and did not dare to name.
        return (f"Deine letzte Antwort war „not_found“ mit der Notiz: „{note}“ Ist dort dieselbe "
                "Sache gemeint wie in der Behauptung, ist das „differs“ — zitiere dann die Stelle. "
                "Ist es eine andere Sache, bleibt es bei „not_found“.")
    lines = [
        f"- [D{h['document_id']}] {h['excerpt']}" for h in register
        if h.get("scope") != "predecessor"
        and any(z.art == h["kind"] and fakten_abgleich.passt(z, float(h["value"])) for z in wanted)
    ][:HINT_LINES_MAX]
    if not lines:
        return ""
    return ("Die Zahl der Behauptung kommt in den Unterlagen vor:\n" + "\n".join(lines)
            + "\nPrüfe, ob dort dieselbe Sache gemeint ist. Wenn nicht, bleibt es bei „not_found“.")


def check(
    claim: dict[str, Any],
    brief: dict[str, Any] | None,
    *,
    model: str = CHECK_MODEL,
    confirm_model: str = CONFIRM_MODEL,
    effort: str | None = CHECK_EFFORT,
    confirm_effort: str | None = CONFIRM_EFFORT,
) -> dict[str, Any]:
    """Check one extracted claim against the prepared brief of the running agenda item."""
    if not brief or not any((d.get("text") or "").strip() for d in brief.get("documents") or []):
        return {
            "verdict": "not_found",
            "guard": "no_documents",
            "source": None,
            "note": "",
            "raw": None,
            "confirm": None,
            "dropped_quotes": 0,
            "register": [],
            "latency_ms": 0,
            "model": model,
        }

    statement = str(claim.get("statement") or "").strip()
    kind = str(claim.get("kind") or "other").strip().lower()
    reg = register_hits(statement, brief)
    if not statement:
        return {
            "verdict": "not_found",
            "guard": None,
            "source": None,
            "note": "",
            "raw": None,
            "confirm": None,
            "dropped_quotes": 0,
            "register": reg,
            "latency_ms": 0,
            "model": model,
        }

    context = str(claim.get("context") or claim.get("quote") or "").strip()
    claim_block = f"BEHAUPTUNG ({kind}):\n{statement}"
    if context:
        claim_block += f"\n\nWORTLAUT IM TRANSKRIPT:\n{context}"

    # Brief first, claim last: every claim of an item shares the exact same prefix
    # so the provider can cache the document block across claims.
    user = (
        f"UNTERLAGEN DES TAGESORDNUNGSPUNKTS:\n{item_brief.prompt_text(brief)}\n\n"
        f"{claim_block}"
    )
    t0 = time.perf_counter()
    raw_answer: dict[str, Any] = {}
    guarded: dict[str, Any] = {}
    # One more try where the answer says little about the claim, with a word on
    # what was wrong. The hint stands last, so the documents stay cached.
    hint: str | None = ""
    for _attempt in range(CHECK_ATTEMPTS):
        resp = llm.chat_complete(
            model=model,
            _feature="live_claim_check",
            _allow_empty_response=True,
            messages=[
                {"role": "system", "content": CHECK_SYSTEM},
                {"role": "user", "content": f"{user}\n\nHINWEIS:\n{hint}" if hint else user},
            ],
            temperature=0,
            response_format={"type": "json_object"},
            max_tokens=1500,
            timeout=CHECK_TIMEOUT_S,
            **_reasoning_extra(effort),
        )
        raw_answer = (
            _parse_json_object(resp.choices[0].message.content or "")
            if getattr(resp, "choices", None)
            else {}
        )
        guarded = apply_guards(claim, raw_answer, brief)
        hint = _retry_hint(guarded, kind, statement, reg)
        if hint is None:
            break
    confirm_info: dict[str, Any] | None = None
    if guarded["verdict"] == "differs":
        src = guarded.get("source")
        src_quote = (src or {}).get("quote") or ""
        doc_label, header, setting = _source_setting(brief, src)
        ok, confirm_info = confirm_differs(
            claim,
            src_quote,
            guarded["note"],
            document_label=doc_label,
            table_header=header,
            context=setting,
            model=confirm_model,
            effort=confirm_effort,
        )
        if not ok:
            # Without the second opinion it is no correction. What was found stays
            # visible as a note: "30 euros" against "35 euros from 1 November" was
            # turned down for the missing date, and is still worth a look.
            guarded = {
                **guarded,
                "verdict": "partly",
                "guard": "confirm_failed" if confirm_info.get("failed") else "not_same_fact",
                "raw": raw_answer,
            }
    latency_ms = round((time.perf_counter() - t0) * 1000)

    return {
        "verdict": guarded["verdict"],
        "guard": guarded["guard"],
        "source": guarded["source"],
        "note": guarded["note"],
        "raw": guarded["raw"],
        "confirm": confirm_info,
        "dropped_quotes": guarded["dropped_quotes"],
        "register": reg,
        "latency_ms": latency_ms,
        "model": model,
    }
