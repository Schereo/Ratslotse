"""Look things up before answering — the tool loop of "Frag den Rat".

**Why.** The quick answer was one shot: analyse, search, put about 30 excerpts
into one prompt, write. Nothing held the question against what was found.
Where the first search missed (a budget figure in the preface of the draft,
the committees of one councillor, the newest station of a matter), the answer
said "dazu habe ich nichts gefunden" although the holdings carry it. Measured
on 22.12.2026 (``docs/gold-messbuch.md``, "Nachschlagen als Produktweg"): 63
and 64 of 85 reader cases passed instead of 58 and 56, for 0.29 instead of
0.18 cents per answer.

**What it does.** The same first context and the same answer prompt as the one
shot (``qa._answer_messages``), plus tools and one paragraph of rules
(:data:`RULE`). The model answers at once when the context is enough;
otherwise it looks things up and then writes the answer itself — who reads,
writes (the notes of a second model hurt the deep report, 29.11.2026).

**The tools** are the ones the house already has: the searches of the deep
research loop (``research_agent.Tools``), the budget lookups of ``mcp_tools``,
one decision, one template or one attachment in full, the committee seats —
and two for what the first search does not reach:

- ``search_open_templates``: templates of recent and coming sessions that have
  no minuted decision yet, searched in title AND text;
- ``search_attachments``: passages in the whole text of the attachments, only
  where the index is built (``attachment_passages``, flag ``anlagen-stellen``).

**What the caller gets** (:func:`lookup` → a generator of strings and events):
:class:`Step` frames for the search trail, one :class:`Found` with the new
sources before the first word of the answer, then the answer as it is
written. :class:`Discard` takes back text that turned out to be a remark
before another tool call. If a model call fails, the exception goes to the
caller — the router then writes the one-shot answer, as it always did.
"""
from __future__ import annotations

import json
import logging
import math
import re
import time
from collections.abc import Callable, Iterator
from dataclasses import dataclass, field
from datetime import date, timedelta
from typing import Any

from council import mcp_tools, research_agent, ris
from council import search_trail as trail
from council.kontaktdaten import maskieren
from kern import features, llm
from kern.foreign_text import defuse

_log = logging.getLogger(__name__)

#: Model calls including the one that writes the answer, and tool calls in
#: total. The last round offers no tools — the loop always ends in an answer.
MAX_ROUNDS = 5
MAX_CALLS = 8
#: Seconds after which no further tool call is offered: someone is waiting.
#: On the server half of the answers with look-ups need about 6 s and nine in
#: ten 12 s (22.12.2026); this only cuts the stragglers.
LOOKUP_S = 15.0
#: Characters of one tool result the model gets to read.
RESULT_MAX = 6000
READ_MAX = 9000
#: What a search hands over in full along with its list, so that the model
#: does not need another round to read what it reads anyway. In the runs of
#: 22.12.2026 two of three press searches and four of ten template searches
#: were followed by reading.
PRESS_READ = 2
#: Characters of a press release. The 600 of the deep research ended before
#: the figures, and the model read the same release twice.
PRESS_TEXT = 2400
#: How long after a session its press release comes.
REPORT_DAYS = 14
DECISION_READ = 1200
TEMPLATE_READ = 2500
#: Characters held back per round before they count as the answer. A remark
#: before a tool call ("Ich sehe im Haushalt nach.") is shorter and never shows.
HOLD = 160
#: The first round holds more: :func:`_unfounded` has to see it before anyone reads it.
HOLD_FIRST = 320
#: How far back an unminuted session may lie. Minutes take one to two months;
#: before the summer break and at the turn of the year longer.
OPEN_DAYS_BACK = 120
OPEN_HITS = 6
#: Closeness of meaning that counts as a hit without a single common word.
OPEN_SIMILAR = 0.62
#: Passages from attachments per search, and how far below the best a newer
#: document may score and still go first.
PASSAGES = 5
PASSAGE_SLACK = 1.5

RULE = """

NACHSCHLAGEN VOR DER ANTWORT
Du hast Werkzeuge, mit denen du im Ratsarchiv und im Haushalt nachsehen kannst. Geh so vor:
1. Halte die FRAGE gegen die Unterlagen oben: Verlangt sie eine Zahl, ein Datum, einen Namen, den aktuellen Stand oder eine Liste, und steht genau das in den Unterlagen?
2. Reichen die Unterlagen, antworte sofort und ohne Werkzeug.
3. Fehlt etwas, passen die Unterlagen nicht zur Frage, oder würdest du sonst schreiben, dass du dazu nichts gefunden hast: Sieh nach. Suche mit anderen Wörtern als die Frage (in der Sprache der Vorlagen und des Haushalts). Lies den einen Beschluss, die eine Vorlage oder die eine Anlage ganz, statt viele anzulesen. Folge einem Vorgang bis zu seiner jüngsten Station. Für Geld, Haushalt, Personal, Schulden und Zuschüsse gibt es `budget_search`, `budget_series` und `budget_document`.
   Bei diesen Fragen reichen die Unterlagen oben oft NICHT, auch wenn sie passend aussehen. Sieh dort immer mit mindestens einem Aufruf nach:
   - Was in einer Sitzung dran war: `read_session` zeigt die ganze Tagesordnung. Nur wenn die Sitzung oben unter ZUR GEFRAGTEN SITZUNG steht, ist sie schon vollständig da.
   - Wer dafür und wer dagegen gestimmt hat: Oben steht oft nur eine Seite oder die Zahl der Stimmen. Die Fraktionen nennt die Pressemitteilung nach der Sitzung (`search_press`) oder die Aussprache (`read_debate`). Nenne beide Seiten.
   - Listen und Aufzählungen („welche …“, „was hat … bisher …“, „alle …“): Suche mit zwei verschiedenen Formulierungen, die Liste oben ist selten vollständig. Sagen die Unterlagen oben nur, WIE VIELE es sind („auf neun Straßen“), oder stammt die Aufzählung aus einem älteren Beschluss, lies den jüngsten mit `read_decision`.
   - Geld im Haushalt (Personal, Zuschüsse, Schulden, Zinsen, Steuern, Gebühren): Sieh im jüngsten Haushaltsentwurf nach, nicht nur im letzten Jahresabschluss — `budget_document` mit `kind="preface_figures"` (Eckdaten des Vorberichts über die Jahre) und `budget_search`.
   - Was gerade ansteht oder sich ändern soll (Preise und Gebühren ab dem nächsten Jahr, Kürzungen, Anträge der Fraktionen, neue Vorhaben): `search_open_templates` — was in den letzten Wochen beraten wurde, steht noch in keinem Beschluss oben.
   - Der aktuelle Stand eines Vorhabens: die jüngsten Pressemitteilungen (`search_press`) und `follow_matter`.
   - Was die Leute im Alltag betrifft (Abfuhr, Säcke und Tonnen, Sperrungen, Öffnungszeiten, Anmeldung, Zuständigkeit): `search_press` — das teilt die Stadt mit, oft ohne einen Beschluss.
   - Wer in welchem Gremium sitzt: `committee_seats`.
{attachments}4. Höchstens {max_calls} Aufrufe. Rufe voneinander unabhängige Werkzeuge zusammen in EINER Runde auf, nicht nacheinander. Die Suchen geben den nächstliegenden Treffer gleich zum Lesen mit; passt ein anderer aus der Liste besser, lies den.
5. Schreibe dann die Antwort nach allen Regeln oben, in derselben Form und Länge wie ohne Werkzeuge. In die Antwort kommt nur, was in den Unterlagen oben oder im Ergebnis eines Werkzeugs steht — nie dein eigenes Wissen, auch wenn du die Antwort kennst. Nimm vom Nachgeschlagenen nur auf, was die FRAGE beantwortet; was die Unterlagen oben schon beantworten, bleibt der Kern. Ändert sich ein Preis, eine Gebühr oder eine Regel, nenne bisher, künftig und ab wann. Findest du trotz Suche nichts zur Sache, sage genau das in einem Satz und zähle keine verwandten Treffer auf.
6. Was du nachgeschlagen hast, belegst du mit dem Marker aus dem Ergebnis des Werkzeugs: Beschlüsse mit [Zahl]; Vorlagen ohne Beschluss, Anlagen, Haushaltsunterlagen und Gremienseiten mit ihrem [A1], [A2] …. Eine Pressemitteilung nennst du im Satz mit ihrem Datum, ohne Klammern und ohne Link. Kennungen von Anlagen, Wortbeiträgen und Meldungen schreibst du nie in die Antwort. Schreibe nicht, dass oder wie du gesucht hast.
"""

#: The line of :data:`RULE` for the passage search — only where it is offered.
RULE_ATTACHMENTS = (
    "   - Zuschüsse an einzelne Betriebe, Vereine und Träger, Entgelte, Entschädigungen, Regeln aus "
    "Satzungen, Zahlen und Begründungen aus Gutachten: `search_attachments`, mit dem Jahr der "
    "jüngsten Fassung oder des jüngsten Entwurfs — bei Geld zusätzlich zu `budget_search`.\n")

#: Asked about an agenda item, after :data:`RULE`: "for debts always look into
#: the budget" replaced the 40.8 million of the annual accounts on the page by
#: 337 million of the whole city (24.12.2026).
RULE_OWN = """
7. Die FRAGE kommt von der Seite eines Tagesordnungspunkts, seine Unterlagen stehen oben ([A1] …). Steht die gefragte Angabe dort, ist sie die Antwort: Antworte sofort und ohne Werkzeug, auch bei Geld, Schulden und Listen. Nachgeschlagenes füllt nur Lücken. Eine Zahl, die mehr oder etwas anderes umfasst als gefragt, ersetzt die Zahl aus den Unterlagen nie.
"""

#: An answer that opens with a gap. Missing minutes are a fact, not a gap.
_MISS = re.compile(
    r"\b(?:nicht|nichts|keine?[nrs]?\b[^.\n]{0,80}) gefunden\b"
    r"|\bnenn(?:t|en)\b[^.\n]{0,60}\b(?:nicht|keine?[nrs]?)\b"
    # "In den Unterlagen ist kein Beschluss über Tempo 30 … zu sehen" went out
    # without a look-up, and the nine streets stood in an attachment
    # (24.12.2026). "Bürgschaften sind darin nicht enthalten" is no gap: it
    # says what a figure covers, not what the documents lack.
    r"|\b(?:Unterlagen|Kontext|Akten?|Auszug|hier)\b[^.\n]{0,120}\b(?:nichts?|keine?[nrs]?)\b[^.\n]{0,120}"
    r"\b(?:zu sehen|enthalten|ersichtlich|erkennbar|belegt|aufgeführt)\b"
    r"|\bgeht\b[^.\n]{0,80}\bnicht hervor\b", re.I)
#: A marker of a source: ``[20929]`` or ``[A1]``.
_MARKER = re.compile(r"\[A?\d+\]")
_LOOK_FIRST = (
    "Deine Antwort nennt eine Lücke oder hat keinen Beleg, und du hast noch nicht nachgesehen. "
    "Sieh jetzt mit den Werkzeugen nach. Schreibe die Antwort erst danach und nur aus dem, was "
    "du belegen kannst. Findest du nichts, sage, dass du dazu nichts gefunden hast.")


def _unfounded(text: str) -> bool:
    """A first answer that must not go out before anything was looked up: it
    names a gap, or it is short and carries no source at all (on 22.12.2026
    the model gave the population of Bremen from memory). The text is dropped
    unseen, and the next round has to use a tool."""
    return bool(_MISS.search(text)) or (len(text) < HOLD_FIRST and not _MARKER.search(text))

#: The searches of the deep research loop that the quick answer may use too.
_FROM_RESEARCH = ("search_decisions", "search_speeches", "search_press", "read_press",
                  "read_session", "follow_matter", "read_debate")
#: Budget lookups, taken as they are from ``mcp_tools``.
_FROM_MCP = ("budget_search", "budget_series", "budget_document")

_OWN: dict[str, tuple[str, dict, list[str]]] = {
    "read_decision": (
        "Liest EINEN Beschluss ganz: Beschlusstext, Ergebnis und Abstimmung, dazu die Vorlage "
        "(Beschlussvorschlag, finanzielle Auswirkungen, Sachverhalt) und die Liste ihrer Anlagen "
        "mit Kennung. Das richtige Werkzeug, wenn die Liste oben nur den Titel oder einen "
        "Ausschnitt zeigt.",
        {"decision_id": {"type": "integer",
                         "description": "Die Kennung des Beschlusses in eckigen Klammern."}},
        ["decision_id"]),
    "search_open_templates": (
        "Sucht in den Vorlagen und Anträgen der letzten vier Monate und der kommenden Sitzungen, "
        "zu denen noch KEIN Beschluss vorliegt — in Titel und ganzem Text. Diese Vorlagen findet "
        "`search_decisions` nicht. Das richtige Werkzeug für alles, was gerade beraten wird: neue "
        "Preise und Gebühren, der nächste Haushalt, Anträge der Fraktionen, laufende Vorhaben. "
        "`question`: eine eigenständige Suchfrage; `terms`: 3–8 Begriffe in der Sprache der "
        "Vorlagen, auch das Gremium.",
        {"question": {"type": "string"}, "terms": {"type": "string"}},
        ["question", "terms"]),
    "read_template": (
        "Liest EINE Vorlage ganz (Beschlussvorschlag, finanzielle Auswirkungen, Sachverhalt, "
        "Beratungsfolge, Liste der Anlagen mit Kennung) — auch ohne Beschluss. "
        "`template_number`: z. B. „26/0871“. Mit `keywords` kommen bei langen Vorlagen die "
        "Stellen, an denen die Stichwörter stehen.",
        {"template_number": {"type": "string"}, "keywords": {"type": "string"}},
        ["template_number"]),
    "search_attachments": (
        "Sucht Stellen im ganzen Text aller Anlagen (Gutachten, Berichte zum Haushaltsentwurf, "
        "Änderungslisten, Satzungen, Tabellen) — für Zahlen, Begründungen und Einzelheiten, die "
        "nur dort stehen. `question`: eine eigenständige Suchfrage in der Sprache der Unterlagen, "
        "mit Jahr, wenn es darauf ankommt.",
        {"question": {"type": "string"}},
        ["question"]),
    "read_attachment": (
        "Liest eine Anlage (Gutachten, Bericht, Tabelle, Satzung, Vorbericht). `attachment_id`: "
        "die Kennung aus der Anlagenliste oder einer gefundenen Stelle. Mit `keywords` kommen die "
        "Stellen, an denen die Stichwörter stehen; ohne sie der Anfang, mit `offset` der Text ab "
        "dieser Stelle.",
        {"attachment_id": {"type": "integer"}, "keywords": {"type": "string"},
         "offset": {"type": "integer", "minimum": 0}},
        ["attachment_id"]),
    "committee_seats": (
        "Die Besetzung der Gremien aus dem Ratsinformationssystem: wer in welchem Ausschuss sitzt, "
        "mit Fraktion, Rolle (Vorsitz, Mitglied, beratend) und Stimmrecht. `person`: Teil eines "
        "Namens — dann alle Gremien dieser Person; `committee`: Teil eines Gremiennamens — dann "
        "alle Mitglieder. Mindestens eines von beiden.",
        {"person": {"type": "string"}, "committee": {"type": "string"}},
        []),
}

#: What the person waiting reads per call — infinitives like the rest of the
#: search trail, built here and not by the model. The second value names the
#: argument quoted behind it.
_STEPS: dict[str, tuple[str, str]] = {
    "search_decisions": ("Beschlüsse nachsuchen", "terms"),
    "search_speeches": ("Wortbeiträge nachsuchen", "terms"),
    "search_press": ("Pressemitteilungen nachsuchen", "terms"),
    "read_press": ("Pressemitteilungen lesen", ""),
    "read_session": ("Tagesordnung nachschlagen", "session"),
    "follow_matter": ("Den Vorgang bis heute verfolgen", ""),
    "read_debate": ("Die Aussprache nachlesen", ""),
    "read_decision": ("Beschluss und Vorlage lesen", ""),
    "search_open_templates": ("Neue Vorlagen durchsuchen", "terms"),
    "read_template": ("Vorlage lesen", "template_number"),
    "search_attachments": ("In Anlagen nachsuchen", "question"),
    "read_attachment": ("In einer Anlage nachlesen", "keywords"),
    "committee_seats": ("Besetzung der Gremien nachsehen", ""),
    "budget_search": ("Im Haushalt nachsehen", "query"),
    "budget_series": ("Haushaltszahlen über die Jahre ansehen", ""),
    "budget_document": ("Haushaltsunterlagen lesen", ""),
}


# --------------------------------------------------------------------------- #
# Events
# --------------------------------------------------------------------------- #

@dataclass(frozen=True)
class Step:
    """One frame of the search trail (``search_trail.start`` / ``result``)."""

    frame: dict[str, Any]


@dataclass(frozen=True)
class Found:
    """The sources the tools brought in — sent once, before the answer.

    ``attachments`` are finished source rows with their marker number ``nr``:
    attachments, templates without a decision, budget documents. ``direct``: a document was
    read or a figure looked up, not just another list searched."""

    decisions: list[dict]
    speeches: list[dict]
    press: list[dict]
    attachments: list[dict]
    direct: bool


@dataclass(frozen=True)
class Discard:
    """The text sent so far was a remark before another tool call."""


def active(*, simplify: bool = False, latest_place: bool = False, outside: bool = False) -> bool:
    """Does this question get the loop? Not when an existing answer is only
    reworded, when the answer is built without a model ("zuletzt beschlossen"
    at a place), or when the question is not one for the council archive."""
    return features.an("frag-nachschlagen") and not (simplify or latest_place or outside)


# --------------------------------------------------------------------------- #
# Tools
# --------------------------------------------------------------------------- #

def schemas(attachment_search: bool = False) -> list[dict]:
    out = []
    for w in research_agent.schemas():
        fn = w["function"]
        if fn["name"] not in _FROM_RESEARCH:
            continue
        # ``why`` is the research's sentence for the person waiting; here the
        # step text is built from the call itself.
        params = fn["parameters"]
        out.append({"type": "function", "function": {**fn, "parameters": {
            **params, "properties": {k: v for k, v in params["properties"].items() if k != "why"},
            "required": [k for k in params["required"] if k != "why"]}}})
    for name, (text, props, required) in _OWN.items():
        if name == "search_attachments" and not attachment_search:
            continue
        out.append({"type": "function", "function": {
            "name": name, "description": text,
            "parameters": {"type": "object", "properties": props, "required": required}}})
    for name in _FROM_MCP:
        tool = mcp_tools.TOOLS[name]
        out.append({"type": "function", "function": {
            "name": name, "description": tool.description, "parameters": tool.input_schema}})
    return out


def _dense(text: str) -> str:
    """The ``mcp_tools`` answer in indented JSON — a third of it is white space."""
    try:
        return json.dumps(json.loads(text), ensure_ascii=False, separators=(",", ":"))
    except ValueError:
        return text


def _step_text(name: str, args: dict) -> str:
    text, key = _STEPS.get(name, (name, ""))
    value = str(args.get("speaker") or args.get(key) or "") if key else ""
    value = trail._short(value.replace("„", "").replace("“", "").strip(" ?"))  # noqa: SLF001
    if not value:
        return text
    return f"{text}: {value}" if name in ("read_session", "read_template") else f"{text}: „{value}“"


class Tools(research_agent.Tools):
    """The research tools, plus reading in full, templates without a decision,
    passages of the attachments, the committees and the budget."""

    def __init__(self, store: Any, pool: research_agent.Pool, question: str,
                 attachments: list[dict] | None = None, templates: list[dict] | None = None,
                 emb: Any = None) -> None:
        super().__init__(store, pool, question, emb)
        #: Source rows with a marker that came in through the tools.
        self.sources: list[dict] = []
        self.direct = False
        #: Has the caller heard of ``direct``?
        self.told = False
        # Markers that already stand in the prompt keep their number.
        self._marks: dict[tuple[str, str], int] = {}
        for a in attachments or []:
            if a.get("nr") and a.get("document_id"):
                self._marks[("attachment", str(a["document_id"]))] = int(a["nr"])
        for v in templates or []:
            if v.get("nr") and v.get("template_number"):
                self._marks[("template", str(v["template_number"]))] = int(v["nr"])
        self._next = max([0, *(int(x.get("nr") or 0) for x in [*(attachments or []), *(templates or [])])]) + 1
        self._open: dict[str, dict] | None = None
        #: Press releases of the days after a session, per session day.
        self._reports: dict[date, list[dict]] = {}
        #: Press releases the model has the text of.
        self._read: set[int] = set()
        #: Marker number → attachment, for a model that names the marker
        #: where the tool wants the document number.
        self._documents: dict[int, int] = {
            int(a["nr"]): int(a["document_id"]) for a in attachments or []
            if a.get("nr") and a.get("document_id")}

    # ---- markers ------------------------------------------------------------

    def _mark(self, kind: str, key: Any, row: dict) -> int:
        """The marker number of a source; a new one is added to the sources.
        One marker per document: two passages of one report are one card."""
        slot = (kind, str(key))
        if slot not in self._marks:
            self._marks[slot] = self._next
            self.sources.append({**row, "nr": self._next})
            self._next += 1
        return self._marks[slot]

    def _mark_template(self, v: dict) -> int:
        nr = str(v["template_number"])
        where = " · ".join(x for x in (
            str(v.get("committee") or ""),
            f"Sitzung am {research_agent._de(v['session_date'])}" if v.get("session_date") else "",  # noqa: SLF001
        ) if x)
        return self._mark("template", nr, {
            "label": " ".join(str(v.get("title") or f"Vorlage {nr}").split())[:200],
            "url": ris.template_url(int(v["kvonr"])) if v.get("kvonr") else None,
            "template_number": nr, "template_title": None,
            "citation": f"{where} — noch ohne Protokoll" if where else "Vorlage, noch ohne Beschluss"})

    # ---- searches that hand over their best hit -------------------------------

    def _find_decisions(self, question: str, terms: str) -> list[dict]:
        """Up to three decisions whose title names the search go first, the
        newest station of each. The cross-encoder has scored them anyway, but
        it put "Informationen zur Verpackungssteuer" behind eight by-laws
        about other taxes."""
        from council import qa

        hits = self.emb.hybrid_search(self.store, question or self.question, terms or question,
                                      top_k=40, pool=30)
        rows = self.store.get_decisions_by_ids([did for did, _s in hits])
        stems = qa.subject_stems(terms or question)
        named: dict[str, dict] = {}   # one station per item
        newest = sorted(rows, key=lambda c: str(c.get("session_date") or ""), reverse=True)
        for c in sorted(newest, key=lambda c: -len(qa.shared_stems(stems, str(c.get("title") or "")))):
            if _names_it(stems, str(c.get("title") or "")):
                named.setdefault(str(c.get("template_number") or c.get("title")), c)
        first = list(named.values())[:3]
        return (first + [c for c in rows if c not in first])[:8]

    def search_decisions(self, question: str = "", terms: str = "", **_: Any) -> tuple[str, str]:
        from council import qa

        self.decisions_found = []
        text, line = super().search_decisions(question=question, terms=terms)
        if not self.decisions_found:
            return text, line
        # The best of ALL hits, not of the new ones: the report on fly-tipping
        # of 2026 stood in the prompt with its title only, and the best new hit
        # was a decision of 2011 — the answer followed that one.
        best = self.decisions_found[0]
        parts = [" ".join(maskieren(best.get("official_text") or "").split())[:DECISION_READ]]
        nr = str(best.get("template_number") or "").strip()
        full = maskieren(self.store.vorlage_texts_for([nr]).get(nr)) if nr else ""
        if full:
            passage = qa.fundstelle(full, question or self.question, terms,
                                    breite=TEMPLATE_READ, saetze=8) or full[:TEMPLATE_READ]
            parts.append(f"Aus der Vorlage {nr}: {passage}")
        body = "\n".join(p for p in parts if p)
        return (f"{text}\n\nDER SUCHE AM NÄCHSTEN, IM WORTLAUT:\n{research_agent.decision_line(best)}\n{body}"
                if body else text), line

    def search_press(self, question: str = "", terms: str = "", **_: Any) -> tuple[str, str]:
        from council import qa

        self.press_listed = []
        text, line = super().search_press(question=question, terms=terms)
        # What is read becomes a source, so only a title that carries the
        # search words counts. The cross-encoder alone let a bottle bank
        # through for "Drogenkonsumraum". A release the prompt shows the
        # opening of counts too: the research's list leaves it out, and the
        # model took 280 characters for the whole release ("zur Coupon-Ausgabe
        # nennt sie keine Angaben" — it did, 22.12.2026).
        stems = qa.subject_stems(terms or question)
        opened = [p for p in self.pool.press if p["id"] not in self._read and not p.get("reading")]
        best = sorted((p for p in [*self.press_listed, *opened]
                       if _names_it(stems, str(p.get("title") or ""))),
                      key=lambda p: str(p.get("date") or ""), reverse=True)[:PRESS_READ]
        if not best:
            return text, line
        full, read = self.read_press([p["id"] for p in best])
        return f"SCHON {full}\n\n{text}", line if self.press_listed else read

    def read_press(self, press_ids: Any = None, **_: Any) -> tuple[str, str]:
        """Like the research's, with more of each text."""
        text, line = super().read_press(press_ids)
        ids = [int(i) for i in (press_ids if isinstance(press_ids, list) else [])
               if str(i).isdigit()][:4]
        rows = self.store.presse_full_by_ids(ids)
        if not rows:
            return text, line
        self.direct = True
        self._read.update(int(p["id"]) for p in rows)
        return "GELESEN (alle stehen jetzt im Material):\n" + "\n".join(
            self._press_text(p, min(PRESS_TEXT, 8000 // len(rows))) for p in rows), line

    @staticmethod
    def _press_text(p: dict, limit: int) -> str:
        return (f"{research_agent.press_line(p)} — "
                f"{research_agent._one_line(maskieren(p.get('text')), limit)}")  # noqa: SLF001

    def _report_after(self, v: dict) -> dict | None:
        """The press release about an item in the days after its session: it
        names the session and one longer word of the item's title, or two
        different nouns of it stand in the release's title."""
        from council import qa

        day = date.fromisoformat(str(v["session_date"])[:10])
        if about := qa.session_releases(self.store, day.isoformat(), [v]):
            return about[0]
        if day not in self._reports:
            self._reports[day] = [
                p for p in self.store.presse_between(
                    day.isoformat(), (day + timedelta(days=REPORT_DAYS)).isoformat())
                if not qa.AGENDA_NOTICE.search(str(p.get("title") or ""))]
        stems = qa.subject_stems(" ".join(re.findall(r"\b[A-ZÄÖÜ][\wäöüß-]{3,}", str(v.get("title") or ""))))
        best = max(((len(qa.shared_stems(stems, str(p.get("title") or ""))), p) for p in self._reports[day]),
                   key=lambda h: h[0], default=(0, None))
        return best[1] if best[0] >= 2 else None

    # ---- decisions ----------------------------------------------------------

    def read_decision(self, decision_id: Any = None, **_: Any) -> tuple[str, str]:
        c = research_agent._candidate(self.store, self.pool, decision_id)  # noqa: SLF001
        if c is None:
            return (f"Den Beschluss {decision_id} gibt es nicht.", "nichts gefunden")
        parts = ["BESCHLUSS:\n" + _dense(mcp_tools.get_decision(self.store, {"decision_id": c["id"]}, ""))]
        nr = str(c.get("template_number") or "").strip()
        if nr:
            template = self._template_json(nr)
            if template:
                parts.append("VORLAGE:\n" + template)
        if all(c["id"] != x["id"] for x in self.pool.candidates):
            self.pool.candidates.append(c)
        self.direct = True
        return "\n\n".join(parts), trail._short(str(c.get("title") or ""), 90)  # noqa: SLF001

    # ---- templates without a decision -----------------------------------------

    def _open_templates(self) -> dict[str, dict]:
        if self._open is None:
            self._open = {r["template_number"].strip(): r for r in
                          self.store.aktuelle_vorlagen_ohne_beschluss(days_back=OPEN_DAYS_BACK)
                          if (r.get("template_number") or "").strip()}
        return self._open

    def _outcome(self, v: dict) -> str:
        """What is known about the outcome of an unminuted item. "Nicht
        bekannt" for all of them was wrong: the broadcast of the council
        session often has it, a press release sometimes (the waste fees of
        30.11.2026 were decided, and the answer said they were not)."""
        from council import livetracker, qa

        day = str(v.get("session_date") or "")
        if not day:
            return "kein ausgewerteter Beschluss im Bestand, das Ergebnis ist offen"
        if day > date.today().isoformat():
            return "steht erst zur Beratung an, noch nicht entschieden"
        item = livetracker.norm_top(v.get("item_number"))
        # Looked up here: told that a press release may know it, the model
        # spent two rounds on finding none.
        report = self._report_after(v)
        if report:
            research_agent._add(self.pool, "press", [report], self.pool.press)  # noqa: SLF001
        # Also next to the broadcast: that one says "accepted as amended", the
        # release says that the council made 75 cents out of the 80 (21.12.2026).
        told = ("Die Pressemitteilung danach (ihre Zahlen gelten, die der Vorlage waren der Vorschlag): "
                + self._press_text(report, 900)) if report else ""
        for r in self.store.get_video_results(int(v["ksinr"])) if v.get("ksinr") and item else []:
            if livetracker.norm_top(r.get("item_number")) == item:
                return (f"ERGEBNIS laut Übertragung der Sitzung: {qa.video_outcome_text(r)} "
                        "(vorläufig, das Protokoll fehlt noch)" + (f". {told}" if told else ""))
        if told:
            return "Sitzung war schon, das Protokoll fehlt noch. " + told
        return ("Sitzung war schon, Protokoll und Pressemitteilung dazu fehlen noch: Ob und wie "
                "entschieden wurde, steht noch nicht in den Unterlagen — schreibe nicht, es sei "
                "noch nicht beschlossen")

    def search_open_templates(self, question: str = "", terms: str = "", **_: Any) -> tuple[str, str]:
        from council import qa, vorlagen

        rows = self._open_templates()
        texts = self.store.vorlage_texts_for(list(rows)) if rows else {}
        ranked = rank_open_templates(rows, texts, question or self.question, terms,
                                     self._similar_templates(question or self.question))[:OPEN_HITS]
        if not ranked:
            return ("Dazu gibt es keine neue Vorlage.", "nichts gefunden")
        # The first one follows in full below the list — if its title says so.
        # A question no template answers still gets six rows, and nine
        # thousand characters about something else would drown the rest.
        about = _names_it(qa.subject_stems(f"{terms} {question}"),
                          str(rows[ranked[0]].get("title") or ""))
        full = self._template_json(ranked[0], f"{question or self.question} {terms}") if about else ""
        lines = []
        for i, nr in enumerate(ranked):
            v = rows[nr]
            long = i < 2 and not (full and i == 0)
            plain = vorlagen.excerpt(maskieren(texts.get(nr)), None)
            passage = qa.fundstelle(plain, question or self.question, terms,
                                    breite=1100 if long else 420, saetze=6 if long else 2)
            lines.append(f"[A{self._mark_template(v)}] Vorlage {nr} · {v.get('committee') or '?'}, "
                         f"Sitzung am {research_agent._de(v.get('session_date'))} · "  # noqa: SLF001
                         f"{v.get('kind') or 'Vorlage'} · {' '.join(str(v.get('title') or '').split())[:200]}"
                         f"\n  STAND: {self._outcome(v)}\n  {passage or plain[:350]}")
        self.direct = True
        return ("NEUE VORLAGEN, ZU DENEN DAS PROTOKOLL FEHLT (was über das Ergebnis bekannt ist, sagt "
                "STAND; weitere ganz lesen mit `read_template`):\n" + "\n".join(lines)
                + (f"\n\nDIE ERSTE, VORLAGE {ranked[0]}, GANZ:\n{full}" if full else ""),
                f"{research_agent._plural(len(ranked), 'Vorlage', 'Vorlagen')}: "  # noqa: SLF001
                + " · ".join(trail._short(str(rows[nr].get("title") or "")) for nr in ranked[:2]))  # noqa: SLF001

    def _similar_templates(self, question: str) -> dict[str, float]:
        """Closeness in meaning, for a question that uses none of the
        template's words. Empty where the index is not built."""
        try:
            hits = self.emb.search_vorlagen(self.store, self.emb.embed([question])[0],
                                            top_k=400, min_score=0.45)
        except Exception:  # noqa: BLE001 — the words alone still find most of it
            _log.warning("qa_agent: template vectors failed", exc_info=True)
            return {}
        return {nr: score for nr, score, _text in hits}

    def _template_json(self, number: str, keywords: str = "") -> str:
        from council import qa

        try:
            v = json.loads(mcp_tools.get_template(self.store, {"template_number": number}, ""))
        except mcp_tools.ToolError:
            return ""
        v.pop("dossier", None)
        full = maskieren(v.get("full_text"))
        room = READ_MAX - 2500
        if len(full) > room:
            passage = qa.fundstelle(full, keywords, keywords, breite=room, saetze=14) if keywords else ""
            full = passage or full[:room] + " …"
        v["full_text"] = full or None
        return json.dumps(v, ensure_ascii=False, separators=(",", ":"))

    def read_template(self, template_number: str = "", keywords: str = "", **_: Any) -> tuple[str, str]:
        found = re.search(r"\d{2}/\d{3,4}(?:/\d{1,2})?", str(template_number or ""))
        text = self._template_json(found.group(0), keywords) if found else ""
        if not found or not text:
            return (f"Keine Vorlage „{template_number}“ im Bestand.", "nichts gefunden")
        nr = str(json.loads(text).get("template_number") or found.group(0))
        self.direct = True
        parts = []
        ids = self.store.find_decision_ids(template_number=nr)[:6]
        if ids:
            rows = self.store.get_decisions_by_ids(ids)
            have = {c["id"] for c in self.pool.candidates}
            self.pool.candidates.extend(c for c in rows if c["id"] not in have)
            parts.append("BESCHLÜSSE ZU DIESER VORLAGE:\n"
                         + "\n".join(research_agent.decision_line(c) for c in rows))
        if not ids or nr in self._open_templates():
            v = self._open_templates().get(nr) or self.store.get_vorlage_by_nr(nr) or {}
            mark = self._mark_template({**v, "template_number": nr})
            where = (f"{v.get('committee') or '?'} am {research_agent._de(v['session_date'])}: "  # noqa: SLF001
                     if v.get("session_date") else "")
            parts.append(f"MARKER DIESER VORLAGE: [A{mark}]. STAND: {where}{self._outcome(v)}.")
        parts.append("BERATUNGSFOLGE:\n" + _dense(
            mcp_tools.get_template_history(self.store, {"template_number": nr}, "")))
        parts.append("VORLAGE:\n" + text)
        return "\n\n".join(parts), trail._short(str(json.loads(text).get("title") or ""), 90)  # noqa: SLF001

    # ---- attachments ----------------------------------------------------------

    def search_attachments(self, question: str = "", **_: Any) -> tuple[str, str]:
        from council import attachment_passages as ap

        wanted = question or self.question
        rows = ap.attachment_rows(self.store, newest_first(
            ap.search(self.store, wanted, k=12, docs=16, min_relevance=ap.MIN_RELEVANCE), wanted))
        if not rows:
            return ("Dazu steht in den Anlagen nichts.", "nichts gefunden")
        self.direct = True
        lines = []
        for r in rows:
            label = str(r["label"]).split(" | ")[-1]
            mark = self._mark("attachment", r["document_id"], {**r, "label": label})
            self._documents[mark] = int(r["document_id"])
            lines.append(f"[A{mark}] Anlage {r['document_id']} zur Vorlage {r.get('template_number')} "
                         f"„{r.get('template_title') or ''}“ · {r['label']}:\n{r['citation']}")
        documents = list(dict.fromkeys(str(r["label"]).split(" | ")[-1] for r in rows))
        return ("STELLEN AUS ANLAGEN (neueste Vorlage zuerst — die ersten zwei Ziffern der Nummer sind "
                "das Jahr, eine ältere Fassung gilt meist nicht mehr; weiterlesen mit "
                "`read_attachment` und der Zahl hinter „Anlage“):\n" + "\n\n".join(lines),
                f"{research_agent._plural(len(rows), 'Stelle', 'Stellen')}: "  # noqa: SLF001
                + " · ".join(trail._short(d) for d in documents[:2]))  # noqa: SLF001

    def read_attachment(self, attachment_id: Any = None, keywords: str = "", offset: Any = 0,
                        **_: Any) -> tuple[str, str]:
        from council import qa

        try:
            did = int(str(attachment_id).strip("[]A "))
        except ValueError:
            return ("attachment_id fehlt.", "nichts gefunden")
        did = self._documents.get(did, did)
        # Only what the holdings already carry — nobody waits for a download.
        a = self.store.readable_attachment(did)
        text = mcp_tools._sauber(mcp_tools._volltext(maskieren((a or {}).get("raw_text"))))  # noqa: SLF001
        if not a or not text:
            return (f"Zur Kennung {did} gibt es keinen lesbaren Text.", "kein Text")
        label, nr = str(a.get("label") or "Anlage"), a.get("template_number")
        self.direct = True
        start = 0
        passage = ""
        if keywords.strip():
            passage = qa.fundstelle(text, keywords, keywords, breite=READ_MAX - 500, saetze=14)
        if not passage:
            try:
                start = max(0, int(offset or 0))
            except (TypeError, ValueError):
                start = 0
        piece = passage or text[start:start + READ_MAX - 500]
        mark = self._mark("attachment", did, {
            "document_id": did, "label": label, "url": a.get("url") or ris.file_url(did),
            "template_number": nr, "template_title": a.get("template_title"), "citation": piece[:400]})
        head = (f"[A{mark}] ANLAGE {did} „{label}“ (Vorlage {nr}, {a.get('n_pages') or '?'} Seiten, "
                f"{len(text)} Zeichen)")
        if passage:
            return f"{head} — die Stellen zu „{keywords}“:\n{passage}", trail._short(label, 90)  # noqa: SLF001
        if keywords.strip():
            head += f" — zu „{keywords}“ steht dort nichts; der Anfang"
        rest = len(text) - start - len(piece)
        return (f"{head}:\n{piece}" + (f"\n(… noch {rest} Zeichen, weiter mit offset={start + len(piece)} "
                                       "oder gezielt mit keywords)" if rest > 0 else ""),
                trail._short(label, 90))  # noqa: SLF001

    # ---- committees and budget --------------------------------------------------

    def committee_seats(self, person: str = "", committee: str = "", **_: Any) -> tuple[str, str]:
        who, where = person.strip().lower(), committee.strip().lower()
        if not (who or where):
            return ("Nenne `person` oder `committee`.", "nichts gefunden")
        # The last word of a name: the council information system writes the
        # first name before or after it, depending on the page.
        last = who.split()[-1] if who else ""
        rows = [r for r in self.store.committee_seats()
                if (not last or last in str(r.get("name") or "").lower())
                and (not where or where in str(r.get("committee") or "").lower())]
        if not rows:
            return ("Dazu steht in der Besetzung der Gremien nichts.", "nichts gefunden")
        self.direct = True
        as_of = max(str(r.get("fetched_at") or "")[:10] for r in rows)
        # The page the seats stand on: the person's, or the committee's.
        marks = {}
        for r in rows:
            page, key, number = (("kp0050", "__kpenr", r.get("kpenr")) if last
                                 else ("kp0040", "__kgrnr", r.get("kgrnr")))
            subject = str(r["name"] if last else r["committee"])
            if number and subject not in marks and len(marks) < 3:
                marks[subject] = self._mark("page", f"{page}:{number}", {
                    "label": f"Mitarbeit in Gremien: {subject}" if last else f"Mitglieder: {subject}",
                    "url": ris.page_url(page, **{key: number}), "template_number": None,
                    "template_title": None, "citation": f"Ratsinformationssystem, Stand {trail._german_date(as_of)}"})  # noqa: SLF001
        head = " ".join(f"[A{n}] = {subject}." for subject, n in marks.items())
        lines = [f"- {r['committee']}: {r['name']}"
                 + (f" ({r['faction']})" if r.get("faction") else "")
                 + (f", {r['role']}" if r.get("role") else "")
                 + ("" if r.get("voting") in (None, 1) else ", ohne Stimmrecht")
                 for r in rows[:80]]
        return (f"BESETZUNG DER GREMIEN (Ratsinformationssystem, Stand {as_of}; Marker {head}):\n"
                + "\n".join(lines),
                research_agent._plural(len(rows), "Sitz", "Sitze"))  # noqa: SLF001

    def _budget(self, name: str, args: dict) -> tuple[str, str]:
        try:
            text = mcp_tools.TOOLS[name].run(self.store, args, "")
        except mcp_tools.ToolError as exc:
            return str(exc), "nichts gefunden"
        data = json.loads(text)
        if not (data.get("text") or data.get("values") or data.get("rows")):
            return _dense(text), "nichts gefunden"
        self.direct = True
        # Every figure names its document, so the document becomes a source
        # with a marker: a number from the budget without a link to it is the
        # one the reader cannot check.
        for s in data.get("sources") or []:
            if s.get("url"):
                in_ris = re.search(r"[?&]id=(\d+)", s["url"]) if ris.is_ris(s["url"]) else None
                kind, key = ("attachment", in_ris.group(1)) if in_ris else ("document", s["url"])
                s["marker"] = "[A{}]".format(self._mark(kind, key, {
                    "label": s.get("label"), "url": s["url"], "template_number": None,
                    "template_title": None, "citation": s.get("citation") or s.get("as_of") or ""}))
        labels = [str(data.get("label") or "")] if data.get("label") else [
            str(s.get("label") or "") for s in data.get("sources") or []]
        labels = list(dict.fromkeys(x for x in labels if x))
        return (json.dumps(data, ensure_ascii=False, separators=(",", ":")),
                " · ".join(trail._short(x) for x in labels[:2]) or "Zahlen gefunden")  # noqa: SLF001

    def budget_search(self, **args: Any) -> tuple[str, str]:
        return self._budget("budget_search", args)

    def budget_series(self, **args: Any) -> tuple[str, str]:
        return self._budget("budget_series", args)

    def budget_document(self, **args: Any) -> tuple[str, str]:
        return self._budget("budget_document", args)


def _names_it(stems: set[str], title: str) -> bool:
    """Is this title about the search? Two of its words, or one long
    compound: "Parkgebühren" says as much as "Gelber Sack"."""
    from council import qa

    shared = qa.shared_stems(stems, title)
    return len(shared) >= 2 or any(len(s) >= 11 for s in shared)


def newest_first(passages: list[dict], question: str) -> list[dict]:
    """The passages for the model: the newest documents that fit nearly as
    well as the best, then the best of the rest — newest template first.

    The search knows relevance only. "Was bekommen die Ratsmitglieder?" found
    four versions of the same by-law, and the one of 2010 stood above the one
    in force. A question about a past year keeps the order of relevance."""
    def year(p: dict) -> int:
        m = re.match(r"(\d{2})/", str(p.get("template_number") or ""))
        return 2000 + int(m.group(1)) if m else 0

    asked = [int(y) for y in re.findall(r"\b(?:19|20)\d{2}\b", question)]
    if not passages or (asked and max(asked) < date.today().year - 1):
        return passages[:PASSAGES]
    floor = max(p.get("relevance", 0.0) for p in passages) - PASSAGE_SLACK
    near = sorted((p for p in passages if p.get("relevance", 0.0) >= floor), key=year, reverse=True)
    chosen = near[:3]
    chosen += [p for p in passages if all(p["id"] != c["id"] for c in chosen)][:PASSAGES - len(chosen)]
    return sorted(chosen, key=year, reverse=True)


def rank_open_templates(rows: dict[str, dict], texts: dict[str, str], question: str, terms: str,
                        similar: dict[str, float] | None = None) -> list[str]:
    """Template numbers, best first — by the nouns of ``question`` and all
    ``terms`` in title, committee and text, rare words first, plus closeness
    in meaning (``similar``).

    The channel before the answer (``qa.finde_aktuelle_vorlagen``) reads
    titles only and behind strict gates, because its hits go into every
    prompt. Here someone asked for exactly this, and the text decides: "Was
    kostet das Schulessen ab 2027?" is answered by a template whose title says
    "Entgeltordnung". A template that merely mentions one of the words once is
    no hit — otherwise every search finds six."""
    from council import qa

    # Verbs and adverbs of a question ("fallen", "gerade", "teurer") stand in
    # every second template and pushed the right one down.
    nouns = " ".join(re.findall(r"\b[A-ZÄÖÜ0-9][\wäöüß-]{3,}", question))
    words, years = qa._frage_woerter_aktuell(f"{nouns} {terms}", set())  # noqa: SLF001
    folded = {nr: (qa._falte(str(r.get("title") or "")), qa._falte(str(r.get("committee") or "")),  # noqa: SLF001
                   qa._falte(texts.get(nr) or "")) for nr, r in rows.items()}  # noqa: SLF001
    score = dict.fromkeys(rows, 0.0)
    in_title = dict.fromkeys(rows, 0)
    in_text = dict.fromkeys(rows, 0)
    for stem in {qa._wortstamm_kurz(w) for w in words}:  # noqa: SLF001
        hits = {nr: (stem in ti, stem in co, tx.count(stem)) for nr, (ti, co, tx) in folded.items()}
        n = sum(1 for h in hits.values() if any(h))
        weight = math.log((len(rows) + 1) / (n + 0.5))
        for nr, (title, committee, count) in hits.items():
            in_title[nr] += title
            in_text[nr] += (count > 0) + (count > 2)
            score[nr] += weight * (3.0 * title + 1.5 * committee + (0.6 + 0.2 * min(count, 7) if count else 0.0))
    best = max(score.values(), default=0.0)
    ranking = {}
    for nr, (ti, _co, tx) in folded.items():
        closeness = (similar or {}).get(nr, 0.0)
        if not (in_title[nr] or in_text[nr] > 1 or closeness >= OPEN_SIMILAR):
            continue
        ranking[nr] = (score[nr] + sum(1.0 * (y in ti) + 0.3 * (y in tx) for y in years)
                       + max(best, 6.0) * max(0.0, closeness - 0.45) * 1.5)
    ranked = sorted(ranking, key=lambda nr: -ranking[nr])
    return [nr for nr in ranked if ranking[nr] >= 0.3 * ranking[ranked[0]]]


# --------------------------------------------------------------------------- #
# The loop
# --------------------------------------------------------------------------- #

@dataclass
class Record:
    """What the loop did — for the timing record and the measuring runs.
    Tool names only: the arguments carry the words of the question, and the
    timing record also goes to the server log."""

    rounds: int = 0
    calls: int = 0
    tools: list[str] = field(default_factory=list)
    direct: bool = False


def lookup(store: Any, question: str, decisions: list[dict], speeches: list[dict] | None,
           press: list[dict] | None, attachments: list[dict] | None,
           templates: list[dict] | None, record: Record, own_documents: bool = False,
           ) -> Callable[..., Iterator[str | Step | Found | Discard]]:
    """The stand-in for the model call of ``qa.answer_stream``.

    ``decisions`` … ``templates`` are what already stands in the prompt; the
    two last ones carry their marker number ``nr``. ``own_documents``: the
    documents of the item asked about stand at the top."""
    def stream(messages: list[dict], extra: dict, model: str, max_tokens: int,
               ) -> Iterator[str | Step | Found | Discard]:
        from council import qa
        from council import attachment_passages as ap

        pool = research_agent.Pool(candidates=list(decisions), debates=list(speeches or []),
                                   press=list(press or []))
        before = pool.ids()
        tools = Tools(store, pool, question, attachments, templates)
        passages = features.an("anlagen-stellen") and ap.has_index(store)
        offered = schemas(attachment_search=passages)
        names = {w["function"]["name"] for w in offered}
        history: list[dict] = [*messages[:-1], {
            "role": "user", "content": messages[-1]["content"] + RULE.format(
                max_calls=MAX_CALLS, attachments=RULE_ATTACHMENTS if passages else "")
            + (RULE_OWN if own_documents else "")}]
        done: set[str] = set()
        forced = False
        started = time.monotonic()
        yield Step(trail.start("search", "Unterlagen mit der Frage abgleichen"))
        for round_no in range(MAX_ROUNDS):
            last = (round_no == MAX_ROUNDS - 1 or record.calls >= MAX_CALLS
                    or time.monotonic() - started > LOOKUP_S)
            held, sent, calls = "", False, []
            # Only the very first text is checked for a gap, and only once.
            check = not (last or forced or record.calls)
            events = llm.chat_stream_events(
                model=model, _feature="qa_answer", temperature=0.2, max_tokens=max_tokens,
                timeout=qa.ANTWORT_FRIST_S, messages=history, tools=offered,
                tool_choice="none" if last else "required" if forced and not record.calls else "auto",
                **extra)
            for kind, content in events:
                if kind != "text":
                    calls = content
                    continue
                held += content
                if not sent and (len(held) < (HOLD_FIRST if check else HOLD)
                                 or (check and _MISS.search(held))):
                    continue
                if not sent:
                    sent = True
                    yield from _before_answer(pool, before, tools)
                    yield held
                else:
                    yield content
            record.rounds += 1
            if check and not calls and not sent and _unfounded(held):
                forced = True
                history += [{"role": "assistant", "content": held},
                            {"role": "user", "content": _LOOK_FIRST}]
                continue
            if not calls or last:
                if not held.strip():
                    raise RuntimeError("leere Antwort nach dem Nachschlagen")
                if not sent:
                    yield from _before_answer(pool, before, tools)
                    yield held
                return
            if sent:
                yield Discard()
            history.append({"role": "assistant", "content": held or None, "tool_calls": [
                {"id": c["id"], "type": "function",
                 "function": {"name": c["name"], "arguments": c["arguments"] or "{}"}} for c in calls]})
            for c in calls:
                text = yield from _run(tools, c, names, done, record)
                history.append({"role": "tool", "tool_call_id": c["id"], "content": text})
            record.direct = tools.direct

    return stream


def _run(tools: Tools, call: dict, names: set[str], done: set[str],
         record: Record) -> Iterator[Any]:
    """Run one tool call; yields its two trail frames, returns the text for
    the model (``yield from`` hands it back)."""
    name = call["name"]
    try:
        args = json.loads(call["arguments"] or "{}")
    except ValueError:
        args = {}
    if not isinstance(args, dict):
        args = {}
    if name not in names:
        return f"Das Werkzeug „{name}“ gibt es nicht."
    if record.calls >= MAX_CALLS:
        return "Nicht ausgeführt: Die Aufrufe sind aufgebraucht. Schreibe jetzt die Antwort."
    key = name + json.dumps(args, ensure_ascii=False, sort_keys=True)
    if key in done:
        return "Schon ausgeführt — das Ergebnis steht oben."
    done.add(key)
    record.calls += 1
    record.tools.append(name)
    yield Step(trail.start("search", _step_text(name, args)))
    try:
        text, line = getattr(tools, name)(**args)
    except Exception:  # noqa: BLE001 — a broken tool does not end the answer
        _log.warning("qa_agent: %s failed", name, exc_info=True)
        text, line = "Das Werkzeug ist gescheitert.", "nicht gelungen"
    yield Step(trail.result("search", line))
    # The searches carry a list and what was read from it.
    room = {"search_open_templates": RESULT_MAX + READ_MAX, "search_decisions": READ_MAX,
            "search_press": READ_MAX, "read_press": READ_MAX}.get(name, RESULT_MAX if name in _FROM_RESEARCH else READ_MAX)
    return defuse(text)[0][:room]


def _before_answer(pool: research_agent.Pool, before: dict[str, list[int]],
                   tools: Tools) -> Iterator[Found | Step]:
    """New sources first, then the last step — the answer follows. Only what
    was not handed over yet: after a :class:`Discard` this runs again."""
    decisions = [c for c in pool.candidates if c["id"] not in set(before["decisions"])]
    speeches = [w for w in pool.debates if w["id"] not in set(before["speeches"])]
    press = [p for p in pool.press if p["id"] not in set(before["press"])]
    # Nothing new, but something read in full: the caller still has to know.
    if decisions or speeches or press or tools.sources or tools.direct and not tools.told:
        tools.told = tools.direct
        yield Found(decisions, speeches, press, tools.sources, tools.direct)
        before.update(pool.ids())
        tools.sources = []
    yield Step(trail.start("answer", "Antwort schreiben"))
