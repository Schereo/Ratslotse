"""Measuring variant: "Frag den Rat" may look things up before it answers.

**Why.** The quick answer is one shot: analyse, search, put about 30 excerpts
into one prompt, write. Nothing holds the question against what was found.
Where the first search misses (a budget figure in the preface of the draft,
the committees of one councillor, the newest station of a matter), the answer
says "dazu habe ich nichts gefunden" although the holdings carry it. An agent
could search again with other words, read one document in full and follow the
matter. Whether that helps, and whether the loop or a larger model makes the
difference, is a question to measure before anything is built. Measured on
21.12.2026 (``docs/gold-messbuch.md``, "Agenten-Test"): on 85 reader cases
today's path passes 58 / 56, with GPT-6.2 Sol 61, this loop with today's
model 65 / 60, this loop with Sol 68 of 84.

**What this is.** The same first context and the same answer prompt as the
one shot (``qa._answer_messages``), plus a set of tools and one paragraph of
rules. The model answers at once when the context is enough; otherwise it
looks things up and then writes the answer itself — who reads, writes (the
notes of a second model hurt the deep report, 29.11.2026). The tools are the
ones the house already has: the searches of the deep research loop
(``research_agent.Tools``) and the budget lookups of the MCP server
(``mcp_tools``), plus reading one decision with its template and one
attachment in full.

**What this is not.** Product code. It only runs with ``COUNCIL_QA_AGENT=1``
in the environment of a measuring backend (``scripts/messstand.py``), streams
nothing while it works and shows no steps. No server sets the variable.
"""
from __future__ import annotations

import json
import logging
import os
from collections.abc import Callable, Iterator
from typing import Any

from council import mcp_tools, research_agent
from kern import llm
from kern.foreign_text import defuse

_log = logging.getLogger(__name__)

AKTIV_ENV = "COUNCIL_QA_AGENT"
#: Model calls including the one that writes the answer, and tool calls in
#: total. The last round offers no tools — the loop always ends in an answer.
MAX_ROUNDS = 5
MAX_CALLS = 8
#: Characters of one tool result the model gets to read.
RESULT_MAX = 6000
READ_MAX = 9000

RULE = """

NACHSCHLAGEN VOR DER ANTWORT
Du hast Werkzeuge, mit denen du im Ratsarchiv und im Haushalt nachsehen kannst. Geh so vor:
1. Halte die FRAGE gegen die Unterlagen oben: Verlangt sie eine Zahl, ein Datum, einen Namen, den aktuellen Stand oder eine Liste, und steht genau das in den Unterlagen?
2. Reichen die Unterlagen, antworte sofort und ohne Werkzeug.
3. Fehlt etwas, passen die Unterlagen nicht zur Frage, oder würdest du sonst schreiben, dass du dazu nichts gefunden hast: Sieh nach. Suche mit anderen Wörtern als die Frage (in der Sprache der Vorlagen und des Haushalts). Lies den einen Beschluss, die eine Vorlage oder die eine Anlage ganz, statt viele anzulesen. Folge einem Vorgang bis zu seiner jüngsten Station. Für Geld, Haushalt, Personal, Schulden und Zuschüsse gibt es `budget_search`, `budget_series` und `budget_document`.
   Bei diesen Fragen reichen die Unterlagen oben oft NICHT, auch wenn sie passend aussehen. Sieh dort immer mit mindestens einem Aufruf nach:
   - Was in einer Sitzung dran war: `read_session` zeigt die ganze Tagesordnung.
   - Listen und Aufzählungen („welche …“, „was hat … bisher …“, „alle …“): Suche mit zwei verschiedenen Formulierungen, die Liste oben ist selten vollständig.
   - Geld im Haushalt (Personal, Zuschüsse, Schulden, Zinsen, Steuern, Gebühren): Sieh im jüngsten Haushaltsentwurf nach, nicht nur im letzten Jahresabschluss — `budget_document` mit `kind="preface_figures"` (Eckdaten des Vorberichts über die Jahre) und `budget_search`.
   - Der aktuelle Stand eines Vorhabens: die jüngsten Pressemitteilungen (`search_press`, dann `read_press`) und `follow_matter`.
   - Wer in welchem Gremium sitzt: `committee_seats`.
4. Höchstens {max_calls} Aufrufe. Mehrere unabhängige Aufrufe in einer Runde sind erlaubt.
5. Schreibe dann die Antwort nach allen Regeln oben, in derselben Form und Länge wie ohne Werkzeuge. Was du nachgeschlagen hast, belegst du mit der Kennung aus dem Ergebnis des Werkzeugs (Beschlüsse mit [Zahl]). Schreibe nicht, dass oder wie du gesucht hast. Bleibt etwas trotz Suche offen, sage das in einem Satz.
"""

#: The searches of the deep research loop that the quick answer may use too.
_FROM_RESEARCH = ("search_decisions", "search_speeches", "search_press", "read_press",
                  "read_session", "follow_matter", "read_debate")
#: Budget lookups, taken as they are from the MCP server.
_FROM_MCP = ("budget_search", "budget_series", "budget_document")

_OWN = {
    "read_decision": (
        "Liest EINEN Beschluss ganz: Beschlusstext, Ergebnis und Abstimmung, dazu die Vorlage "
        "(Beschlussvorschlag, finanzielle Auswirkungen, Sachverhalt) und die Liste ihrer Anlagen "
        "mit Kennung. Das richtige Werkzeug, wenn die Liste oben nur den Titel oder einen "
        "Ausschnitt zeigt.",
        {"decision_id": {"type": "integer",
                         "description": "Die Kennung des Beschlusses in eckigen Klammern."}},
        ["decision_id"]),
    "read_attachment": (
        "Liest eine Anlage (Gutachten, Bericht, Tabelle, Satzung, Vorbericht). `attachment_id`: "
        "die Kennung aus der Anlagenliste von `read_decision`. Mit `keywords` kommen die Stellen, "
        "an denen die Stichwörter stehen; ohne sie der Anfang, mit `offset` der Text ab dieser "
        "Stelle.",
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


def aktiv() -> bool:
    return os.environ.get(AKTIV_ENV, "").strip() == "1"


def schemas() -> list[dict]:
    out = [w for w in research_agent.schemas() if w["function"]["name"] in _FROM_RESEARCH]
    for name, (text, props, required) in _OWN.items():
        out.append({"type": "function", "function": {
            "name": name, "description": text,
            "parameters": {"type": "object", "properties": props, "required": required}}})
    for name in _FROM_MCP:
        tool = mcp_tools.TOOLS[name]
        out.append({"type": "function", "function": {
            "name": name, "description": tool.description, "parameters": tool.input_schema}})
    return out


def _dicht(text: str) -> str:
    """The MCP tools answer in indented JSON — a third of it is white space."""
    try:
        return json.dumps(json.loads(text), ensure_ascii=False, separators=(",", ":"))
    except ValueError:
        return text


class Tools(research_agent.Tools):
    """The research tools, plus reading in full and the budget."""

    def __init__(self, store: Any, pool: research_agent.Pool, question: str) -> None:
        super().__init__(store, pool, question)
        #: Attachments read in full — ``{"template_number", "label"}`` each.
        self.read: list[dict] = []

    def read_decision(self, decision_id: Any = None, **_: Any) -> tuple[str, str]:
        c = research_agent._candidate(self.store, self.pool, decision_id)  # noqa: SLF001
        if c is None:
            return (f"Den Beschluss {decision_id} gibt es nicht.", "nichts gefunden")
        teile = ["BESCHLUSS:\n" + _dicht(mcp_tools.get_decision(self.store, {"decision_id": c["id"]}, ""))]
        nr = str(c.get("template_number") or "").strip()
        if nr:
            try:
                vorlage = json.loads(mcp_tools.get_template(self.store, {"template_number": nr}, ""))
                vorlage.pop("dossier", None)
                voll = vorlage.get("full_text") or ""
                if len(voll) > READ_MAX - 2500:
                    vorlage["full_text"] = voll[:READ_MAX - 2500] + " …"
                teile.append("VORLAGE:\n" + json.dumps(vorlage, ensure_ascii=False,
                                                        separators=(",", ":")))
            except mcp_tools.ToolError:
                pass
        if all(c["id"] != x["id"] for x in self.pool.candidates):
            self.pool.candidates.append(c)
        return "\n\n".join(teile), f"Beschluss {c['id']} ganz gelesen"

    def read_attachment(self, attachment_id: Any = None, keywords: str = "", offset: Any = 0,
                        **_: Any) -> tuple[str, str]:
        from council import qa

        try:
            did = int(attachment_id)
        except (TypeError, ValueError):
            return ("attachment_id fehlt.", "nichts gefunden")
        # Only what the holdings already carry: a measuring run does not fetch
        # PDFs from the council information system.
        row = self.store._conn.execute(  # noqa: SLF001 — measuring variant, read only
            "SELECT a.label, a.raw_text, a.n_pages, t.template_number FROM council_attachments a "
            "LEFT JOIN council_templates t ON t.kvonr = a.kvonr WHERE a.document_id = ?",
            (did,)).fetchone()
        if not row:
            return (f"Keine Anlage mit der Kennung {did}.", "nichts gefunden")
        label, text, pages, nr = tuple(row)
        text = mcp_tools._sauber(mcp_tools._volltext(text))  # noqa: SLF001
        if not text:
            return ("Diese Anlage hat keinen lesbaren Text.", "kein Text")
        self.read.append({"template_number": nr, "label": label})
        kopf = f"ANLAGE {did} „{label}“ (Vorlage {nr}, {pages or '?'} Seiten, {len(text)} Zeichen)"
        if keywords.strip():
            stelle = qa.fundstelle(text, keywords, keywords, breite=READ_MAX - 500, saetze=14)
            if stelle:
                return f"{kopf} — die Stellen zu „{keywords}“:\n{stelle}", "Stellen in der Anlage gelesen"
            kopf += f" — zu „{keywords}“ steht dort nichts; der Anfang"
        try:
            ab = max(0, int(offset or 0))
        except (TypeError, ValueError):
            ab = 0
        stueck = text[ab:ab + READ_MAX - 500]
        rest = len(text) - ab - len(stueck)
        return (f"{kopf}:\n{stueck}" + (f"\n(… noch {rest} Zeichen, weiter mit offset="
                                         f"{ab + len(stueck)} oder gezielt mit keywords)" if rest > 0 else ""),
                "Anlage gelesen")

    def committee_seats(self, person: str = "", committee: str = "", **_: Any) -> tuple[str, str]:
        wer, wo = person.strip().lower(), committee.strip().lower()
        if not (wer or wo):
            return ("Nenne `person` oder `committee`.", "Eingabe passte nicht")
        # The last word of a name: the council information system writes
        # "Averbeck, Petra" or "Petra Averbeck" depending on the page.
        nach = wer.split()[-1] if wer else ""
        rows = [r for r in self.store.committee_seats()
                if (not nach or nach in str(r.get("name") or "").lower())
                and (not wo or wo in str(r.get("committee") or "").lower())]
        if not rows:
            return ("Dazu steht in der Besetzung der Gremien nichts.", "nichts gefunden")
        stand = max(str(r.get("fetched_at") or "")[:10] for r in rows)
        zeilen = [f"- {r['committee']}: {r['name']}"
                  + (f" ({r['faction']})" if r.get("faction") else "")
                  + (f", {r['role']}" if r.get("role") else "")
                  + ("" if r.get("voting") in (None, 1) else ", ohne Stimmrecht")
                  for r in rows[:80]]
        return (f"BESETZUNG DER GREMIEN (Ratsinformationssystem, Stand {stand}):\n" + "\n".join(zeilen),
                "Besetzung der Gremien gelesen")

    def _mcp(self, name: str, args: dict) -> tuple[str, str]:
        try:
            return _dicht(mcp_tools.TOOLS[name].run(self.store, args, "")), "im Haushalt nachgesehen"
        except mcp_tools.ToolError as exc:
            return str(exc), "Eingabe passte nicht"

    def budget_search(self, **args: Any) -> tuple[str, str]:
        return self._mcp("budget_search", args)

    def budget_series(self, **args: Any) -> tuple[str, str]:
        return self._mcp("budget_series", args)

    def budget_document(self, **args: Any) -> tuple[str, str]:
        return self._mcp("budget_document", args)


def _material(pool: research_agent.Pool, before: dict[str, set], tools: Tools) -> dict:
    """What the tools brought in, in the shape the gold check reads."""
    return {
        "candidates": [{"id": c.get("id"), "session_date": c.get("session_date"),
                        "committee": c.get("committee"), "title": c.get("title"),
                        "template_number": c.get("template_number")}
                       for c in pool.candidates if c.get("id") not in before["decisions"]],
        "debates": [{"id": w.get("id"), "session_date": w.get("session_date"),
                     "text": w.get("text"), "answer": w.get("answer"), "speaker": w.get("speaker")}
                    for w in pool.debates if w.get("id") not in before["speeches"]],
        "press_releases": [{"id": p.get("id"), "date": p.get("date"), "title": p.get("title")}
                           for p in pool.press if p.get("id") not in before["press"]],
        "attachments": list(tools.read),
    }


def fuer(store: Any, question: str, candidates: list[dict], debatten: list[dict] | None,
         presse: list[dict] | None, protokoll: dict) -> Callable[..., Iterator[str]]:
    """The stand-in for the model call of ``qa.answer_stream``.

    ``protokoll`` is the timing record of the request; the loop writes what it
    did under ``"agent"`` — the measuring run reads it from the ``done`` event.
    """
    def strom(messages: list[dict], extra: dict, model: str, max_tokens: int) -> Iterator[str]:
        from council import qa

        pool = research_agent.Pool(candidates=list(candidates), debates=list(debatten or []),
                                   press=list(presse or []))
        before = {"decisions": {c.get("id") for c in pool.candidates},
                  "speeches": {w.get("id") for w in pool.debates},
                  "press": {p.get("id") for p in pool.press}}
        tools = Tools(store, pool, question)
        werkzeuge = schemas()
        namen = {w["function"]["name"] for w in werkzeuge}
        verlauf: list[dict] = [{"role": "user",
                                "content": messages[-1]["content"] + RULE.format(max_calls=MAX_CALLS)}]
        verlauf = [*messages[:-1], *verlauf]
        log: list[dict] = []
        schon: set[str] = set()
        calls = rounds = 0
        antwort = ""
        fehler = None
        for runde in range(MAX_ROUNDS):
            letzte = runde == MAX_ROUNDS - 1 or calls >= MAX_CALLS
            try:
                resp = llm.chat_complete(model=model, _feature="qa_answer", temperature=0.2,
                                         max_tokens=max_tokens, timeout=qa.ANTWORT_FRIST_S,
                                         messages=verlauf, tools=werkzeuge,
                                         tool_choice="none" if letzte else "auto", **extra)
            except Exception as exc:  # noqa: BLE001 — fall back to the one shot below
                _log.warning("qa_agent: model call failed in round %d", runde + 1, exc_info=True)
                fehler = f"{type(exc).__name__}: {str(exc)[:200]}"
                break
            rounds += 1
            nachricht = resp.choices[0].message
            aufrufe = list(getattr(nachricht, "tool_calls", None) or [])
            if not aufrufe or letzte:
                antwort = (nachricht.content or "").strip()
                break
            verlauf.append({"role": "assistant", "content": nachricht.content or None,
                            "tool_calls": [{"id": a.id, "type": "function",
                                            "function": {"name": a.function.name,
                                                         "arguments": a.function.arguments or "{}"}}
                                           for a in aufrufe]})
            for a in aufrufe:
                name = a.function.name
                try:
                    args = json.loads(a.function.arguments or "{}")
                    if not isinstance(args, dict):
                        args = {}
                except ValueError:
                    args = {}
                marke = name + json.dumps({k: v for k, v in sorted(args.items()) if k != "why"},
                                          ensure_ascii=False, sort_keys=True)
                if calls >= MAX_CALLS or name not in namen:
                    text = "Nicht ausgeführt: Die Aufrufe sind aufgebraucht. Schreibe jetzt die Antwort."
                elif marke in schon:
                    text = "Schon ausgeführt — das Ergebnis steht oben."
                else:
                    schon.add(marke)
                    calls += 1
                    try:
                        text, zeile = getattr(tools, name)(**args)
                    except Exception:  # noqa: BLE001 — a broken tool does not end the answer
                        _log.warning("qa_agent: %s failed", name, exc_info=True)
                        text, zeile = "Das Werkzeug ist gescheitert.", "gescheitert"
                    log.append({"round": rounds, "tool": name,
                                "args": {k: v for k, v in args.items() if k != "why"},
                                "result": zeile, "chars": len(text)})
                    grenze = RESULT_MAX if name in _FROM_RESEARCH else READ_MAX
                    text = defuse(text)[0][:grenze]
                verlauf.append({"role": "tool", "tool_call_id": a.id, "content": text})
        if not antwort:
            # A failed round or an empty last message: the answer of the one shot.
            resp = llm.chat_complete(model=model, _feature="qa_answer", temperature=0.2,
                                     max_tokens=max_tokens, timeout=qa.ANTWORT_FRIST_S,
                                     messages=messages, **extra)
            antwort = (resp.choices[0].message.content or "").strip()
            fehler = fehler or "leere Antwort nach der Schleife"
        protokoll["agent"] = {"rounds": rounds, "calls": calls, "log": log, "error": fehler,
                              "material": _material(pool, before, tools)}
        yield antwort

    return strom
