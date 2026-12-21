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
import os
import re
import time
from typing import Any

from council import fakten_abgleich, item_brief, livetracker
from kern import llm

GATE_MODEL = os.environ.get("COUNCIL_CLAIM_GATE_MODEL", "typesafe/jev-1.16")
DETECT_MODEL = os.environ.get("COUNCIL_CLAIM_DETECT_MODEL", livetracker.TRACKER_MODEL)
CHECK_MODEL = os.environ.get("COUNCIL_CLAIM_CHECK_MODEL", "openai/gpt-6-luna")
CONFIRM_MODEL = os.environ.get("COUNCIL_CLAIM_CONFIRM_MODEL", "anthropic/claude-haiku-5.5")

CHECK_EFFORT = os.environ.get("COUNCIL_CLAIM_CHECK_EFFORT", "low")
CONFIRM_EFFORT = os.environ.get("COUNCIL_CLAIM_CONFIRM_EFFORT", "low")

GATE_TIMEOUT_S = 2.0
DETECT_TIMEOUT_S = 20
CHECK_TIMEOUT_S = 30
CONFIRM_TIMEOUT_S = 20
MAX_CLAIMS_PER_WINDOW = 5
MAX_QUOTE_SUBFRAGMENTS = 6
MIN_QUOTE_FRAGMENT_CHARS = 6
QUOTE_MIN_RATIO = 0.9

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

CANDIDATE_RE: re.Pattern[str] = re.compile(
    r"\d"
    r"|(?<![a-zäöüß])(?:null|eins|zwei|drei|vier|fünf|sechs|sieben|acht|neun|zehn|"
    r"elf|zwölf|dreizehn|vierzehn|fünfzehn|sechzehn|siebzehn|achtzehn|neunzehn|"
    r"zwanzig|dreißig|vierzig|fünfzig|sechzig|siebzig|achtzig|neunzig|"
    r"hundert|tausend|drittel|viertel|hälfte)(?![a-zäöüß])"
    r"|million|milliard|prozent|euro"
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
Transkript aus Spracherkennung). Ziehe aus dem aktuellen Transkript-Fenster
prüfbare Tatsachenbehauptungen, die sich anhand der Sitzungsunterlagen bestätigen
oder widerlegen ließen. Antworte NUR mit JSON:
{"claims": [{"quote": "<wörtliches Zitat aus dem Fenster>",
             "statement": "<die Behauptung als ein eigenständiger deutscher Satz>",
             "kind": "amount|share|count|date|decision|vote|other",
             "complete": true|false}]}

Was eine Behauptung IST:
- Eine vollständige, konkrete Tatsachenaussage über Vergangenheit oder Gegenwart,
  die Ratsdokumente tragen können: ein konkreter Geldbetrag (amount), ein
  Prozentsatz oder Anteil (share), eine Anzahl/Stellenzahl (count), ein Datum
  oder eine Frist zu einem benannten Gegenstand (date), ein benannter Beschluss
  (decision), ein Abstimmungsergebnis (vote) oder eine konkret genannte
  Eigenschaft eines benannten Gegenstands aus Vorlage/Anlage/Gutachten (other).

Was KEINE Behauptung ist:
- Meinungen, Bewertungen, Forderungen, Wünsche, Prognosen, rhetorische Fragen.
- Vage Bemerkungen ohne konkreten Wert, benannten Beschluss oder benannten
  Gegenstand mit konkreter Eigenschaft — z. B. „ab 2028 kommt noch mehr dazu“,
  „das ist teurer geworden“, „das stand in der Zeitung“.
- Aussagen über Presseberichte oder darüber, was jemand außerhalb des Rats
  gesagt hat — solche Aussagen lassen sich nicht gegen Ratsunterlagen prüfen.
- Verfahrensführung der Sitzungsleitung: Punkte aufrufen, das Wort erteilen,
  Handzeichen bei der laufenden Abstimmung auszählen („15 Enthaltungen“,
  „einstimmig beschlossen“ während abgestimmt wird — das ist die Abstimmung
  selbst, keine Behauptung über sie).
- Begrüßungen, Dankesworte, allgemeine Floskeln.
- Sichtbar abgebrochene oder lückenhafte Sätze (mitten im Satz beginnend oder
  endend, erkennbar verschluckte Wörter) oder Aussagen mit unklarem Bezug —
  diese sind KEINE prüfbaren Behauptungen.
- Alles, was nur im „KONTEXT DAVOR“ steht — der Kontext dient ausschließlich
  dem Verständnis (z. B. worauf sich „das“ oder „dort“ bezieht).

Strenge Regeln:
- „statement“ darf NUR enthalten, was das wörtliche „quote“ tatsächlich sagt —
  nichts hinzudichten, nichts ergänzen (z. B. KEINEN fehlenden Zeitraum wie
  „monatlich“ oder „jährlich“ und kein fehlendes Subjekt erraten).
- Das Transkript stammt aus automatischer Spracherkennung und kann verhört sein
  oder Wörter verschlucken. Übernimm „quote“ exakt so, wie es im aktuellen
  Fenster steht.
- Setze „complete“ NUR dann auf true, wenn der Satz im Zitat vollständig,
  grammatisch ungebrochen und im Bezug eindeutig ist; sonst false.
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
  andere Jahre oder unklare Bezüge sind KEIN Widerspruch → „not_found“.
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

CONFIRM_SYSTEM = """Du bist eine strenge Zweitprüfung für einen vermeintlichen Widerspruch
(„differs“) im Live-Faktencheck einer Ratssitzung. Eine falsche Korrektur
schadet einer namentlich genannten Person — im geringsten Zweifel lehne ab.

Antworte NUR mit JSON:
{"same_fact": true|false, "reason": "<ein kurzer deutscher Satz>"}

Prüfe anhand von Transkript-Wortlaut, Behauptung und wörtlicher Textstelle aus
den Unterlagen:
1. Ist der Transkript-Wortlaut vollständig und deckt die Behauptung ohne
   Überinterpretation oder ergänzte Wörter?
2. Sprechen beide über EXAKT dieselbe Größe — derselbe Gegenstand, derselbe
   Zeitraum (z. B. pro Monat vs. pro Jahr!), dieselbe Einheit, dasselbe Jahr?
3. Widersprechen sich die Werte wirklich (und nicht nur wegen Rundung, anderer
   Bezugsgröße oder eines anderen Teilpostens)?

Nur wenn ALLE drei Punkte zweifelsfrei erfüllt sind: {"same_fact": true, ...}.
Sonst immer {"same_fact": false, ...}."""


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
) -> list[dict[str, str]]:
    """Extract verifiable factual claims from a single transcript window."""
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
    window_context = window_text.strip()
    out: list[dict[str, str]] = []
    for item in raw_claims:
        if not isinstance(item, dict):
            continue
        if "complete" in item and item.get("complete") is not True:
            continue
        quote = str(item.get("quote") or "").strip()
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
    stmt_nums = [z for z in fakten_abgleich.zahlen(statement or "", woerter=True) if z.art != "jahr"]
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


def _norm_with_map(text: str) -> tuple[str, list[int]]:
    """Lowercase and collapse whitespace runs (incl. tabs/newlines) to single spaces, tracking original indices."""
    chars: list[str] = []
    positions: list[int] = []
    in_space = True  # skip leading whitespace
    for idx, ch in enumerate(text or ""):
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
    text = statement or ""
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
        else [z for z in fakten_abgleich.zahlen(quote_text or "") if z.art != "jahr"]
    )
    unit_reqs = [r for r in reqs if r[3] in ("€", "%")]
    required = unit_reqs if unit_reqs else [r for r in reqs if r[0] != "exact"]
    return all(_req_satisfied(r, q_nums) for r in required)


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
    docs_by_id = {int(d["document_id"]): d for d in brief.get("documents") or [] if d.get("document_id")}
    doc = docs_by_id.get(doc_id) if doc_id is not None else None
    doc_text = (doc.get("text") or "") if doc else ""

    if doc is None or not doc_text or not fragments:
        return {
            "verdict": "not_found",
            "guard": "quote",
            "source": None,
            "note": note,
            "raw": dict(answer),
            "dropped_quotes": len(fragments),
        }

    found: list[tuple[str, int]] = []
    for frag in fragments:
        pos = _find_quote(frag, doc_text, min_len=MIN_QUOTE_FRAGMENT_CHARS)
        if pos is not None:
            found.append((frag, pos))

    dropped_quotes = len(fragments) - len(found)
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

    kind = str(claim.get("kind") or "").strip().lower()
    if kind in NUMERIC_KINDS:
        statement = str(claim.get("statement") or "")
        quote_nums = [
            z for frag in found_frags for z in fakten_abgleich.zahlen(frag) if z.art != "jahr"
        ]
        reqs = _extract_requirements(statement)
        if verdict == "matches":
            if not numbers_confirmed(statement, "", quote_nums=quote_nums):
                return {
                    "verdict": "not_found",
                    "guard": "numbers_missing",
                    "source": None,
                    "note": note,
                    "raw": dict(answer),
                    "dropped_quotes": dropped_quotes,
                }
        elif verdict == "partly":
            if not any(_req_satisfied(r, quote_nums) for r in reqs):
                return {
                    "verdict": "not_found",
                    "guard": "numbers_missing",
                    "source": None,
                    "note": note,
                    "raw": dict(answer),
                    "dropped_quotes": dropped_quotes,
                }
        else:  # differs
            has_mismatch = any(not _req_satisfied(r, quote_nums) for r in reqs)
            if not quote_nums or not has_mismatch:
                return {
                    "verdict": "not_found",
                    "guard": "numbers_agree",
                    "source": None,
                    "note": note,
                    "raw": dict(answer),
                    "dropped_quotes": dropped_quotes,
                }

    page = item_brief.page_of(doc.get("page_offsets"), first_pos)
    return {
        "verdict": verdict,
        "guard": None,
        "source": {
            "document_id": int(doc["document_id"]),
            "label": doc.get("label") or "",
            "scope": doc.get("scope") or "item",
            "url": doc.get("url"),
            "page": page,
            "quote": " … ".join(found_frags),
        },
        "note": note,
        "raw": dict(answer) if dropped_quotes > 0 else None,
        "dropped_quotes": dropped_quotes,
    }


def confirm_differs(
    claim: dict[str, Any],
    source_quote: str,
    note: str,
    *,
    model: str = CONFIRM_MODEL,
    effort: str | None = CONFIRM_EFFORT,
) -> bool:
    """Second-opinion check on ``differs`` by a different model family.

    Sees only the transcript wording, the statement, and the literal source
    passage. Returns ``True`` only on an explicit ``same_fact == True``; any
    uncertainty, error, or timeout returns ``False``.
    """
    _ = note  # kept in signature for callers; intentionally omitted to avoid biasing the judge
    transcript = str(claim.get("context") or claim.get("quote") or "").strip()
    statement = str(claim.get("statement") or "").strip()
    user = (
        f"WORTLAUT IM TRANSKRIPT:\n{transcript}\n\n"
        f"BEHAUPTUNG:\n{statement}\n\n"
        f"WÖRTLICHE TEXTSTELLE AUS DEN UNTERLAGEN:\n{source_quote}"
    )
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
            max_tokens=500,
            timeout=CONFIRM_TIMEOUT_S,
            **_reasoning_extra(effort),
        )
        if not getattr(resp, "choices", None):
            return False
        data = _parse_json_object(resp.choices[0].message.content or "")
        return data.get("same_fact") is True
    except Exception:  # noqa: BLE001 — never keep `differs` on a failed confirmation
        return False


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
            "guard": None,
            "source": None,
            "note": "",
            "raw": None,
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
    resp = llm.chat_complete(
        model=model,
        _feature="live_claim_check",
        _allow_empty_response=True,
        messages=[
            {"role": "system", "content": CHECK_SYSTEM},
            {"role": "user", "content": user},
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
    if guarded["verdict"] == "differs":
        src_quote = (guarded.get("source") or {}).get("quote") or ""
        if not confirm_differs(
            claim,
            src_quote,
            guarded["note"],
            model=confirm_model,
            effort=confirm_effort,
        ):
            guarded = {
                "verdict": "not_found",
                "guard": "not_same_fact",
                "source": None,
                "note": guarded["note"],
                "raw": raw_answer,
                "dropped_quotes": guarded["dropped_quotes"],
            }
    latency_ms = round((time.perf_counter() - t0) * 1000)

    return {
        "verdict": guarded["verdict"],
        "guard": guarded["guard"],
        "source": guarded["source"],
        "note": guarded["note"],
        "raw": guarded["raw"],
        "dropped_quotes": guarded["dropped_quotes"],
        "register": reg,
        "latency_ms": latency_ms,
        "model": model,
    }
