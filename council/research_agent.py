"""Die Gründliche Recherche fasst nach — eine Werkzeug-Schleife zwischen Suche und Bericht.

**Wozu.** Die Recherche war bis 11/2026 eine Einbahnstraße: zerlegen, je
Teilfrage suchen, alles lesen, schreiben. Niemand hielt die Frage noch einmal
gegen das, was gefunden wurde. Fehlte eine Station des Vorgangs, der Stand
nach dem letzten Beschluss oder die Zusage der Verwaltung, schrieb der Bericht
mit dem, was da war. Tims Wunsch vom 29.11.2026: „dass der Chat mehr denken
kann — die Frage mit dem Kontext vergleicht … und dass Lotti aktiv sagt, was
gerade passiert, was noch einmal nachgesucht wird“.

**Was hier passiert.** Nach der ersten Suche sieht ein Modell die Frage, die
Teilfragen und eine Kurzliste des Materials. Es benennt, was fehlt, und holt
es mit Werkzeugen nach — dieselben Suchen und Abfragen, die die Pipeline
ohnehin hat, nur gezielt:

- ``search_decisions`` / ``search_speeches`` / ``search_press`` — nachsuchen,
- ``follow_matter`` — die übrigen Stationen eines Vorgangs (Akte),
- ``read_debate`` — die Aussprache zu genau einem Beschluss,
- ``read_template`` — die Stelle einer Vorlage, an der die Stichwörter stehen,
- ``finish`` — die wichtigsten Befunde und was trotz Suche offen blieb.

Jeder Aufruf trägt ein ``why``: ein Satz für die Person, die wartet. Er geht
als Schritt in den Ereignis-Strom des Jobs (``emit``), das Ergebnis des
Aufrufs gleich hinterher. Die Wartezeit wird damit lesbar.

**Warum kein Framework** (Mastra u. a., Gutachten vom 29.11.2026): Die Suche,
der Reranker und die Akten laufen in Python, und ``kern/llm.py`` hält
EU-Routing, Kostenzählung und Mitschnitt an EINER Stelle. Eine Schleife mit
Werkzeugen gibt es dort seit Lottis Nachschlagen (``chat_stream_events``);
diese hier ist dieselbe Bauart, ohne Strom.

**Was das Modell NICHT darf:** den Bericht schreiben. Es erweitert das
Material und notiert Befunde; den Text schreibt weiter ``qa.deep_bericht_stream``
aus den Unterlagen. Die Notizen sind dort Hinweise, worauf es ankommt — belegt
wird aus dem Wortlaut.

Gemessen wird mit den Gold-Fällen (``scripts/eval_deep_gold.py --agent``), der
Schalter im Betrieb heißt ``recherche-agentisch``.
"""
from __future__ import annotations

import json
import logging
import os
from collections.abc import Callable
from dataclasses import dataclass, field
from typing import Any

from kern import llm, prompts
from kern.foreign_text import defuse

_log = logging.getLogger(__name__)

#: Das Modell der Schleife. Es braucht Werkzeugaufrufe und — weil die Frage im
#: Prompt steht — einen EU-Anbieter MIT ZDR (``llm.EU_ZUERST``,
#: ``llm.zdr_pflicht``): Das Feature steht bewusst nicht in ``ZDR_VERZICHT``,
#: wie die Analyse vor der Suche. GPT-6 Luna erfüllt das über Azure EU
#: (Probe 30.11.2026: drei von drei Werkzeugaufrufen unter ZDR-Pflicht, je ~1 s)
#: und ist die günstigste der drei gemessenen Besetzungen (29.11.2026, 23
#: Gold-Fälle gepaart, Belege im Material): GPT-6 Luna 157 → 167 von 197 bei
#: ~0,3 ct je Recherche, GPT-5.6 Luna 155 → 167 bei ~0,5 ct, Haiku 5.5
#: 153 → 165 bei ~0,8 ct.
MODEL = os.environ.get("COUNCIL_RESEARCH_AGENT_MODEL", "openai/gpt-6-luna")
FEATURE = "deep_agent"

#: Runden (Modellaufrufe) und Werkzeugaufrufe insgesamt. Die letzte Runde
#: erzwingt ``finish`` — die Schleife endet also immer mit Notizen.
MAX_ROUNDS = 6
MAX_CALLS = 10
#: Wie viel die Schleife dem Material höchstens hinzufügt. Mehr Kontext heißt
#: nicht mehr Bericht: Je länger der Prompt, desto mehr lässt das Modell weg.
ADD_DECISIONS = 12
ADD_SPEECHES = 18
ADD_PRESS = 6
#: Eine Sitzung nachzuschlagen heißt, ihre ganze Tagesordnung zu holen — ein
#: eigener Topf, damit sie nicht an den Nachsuch-Treffern scheitert.
ADD_SESSION = 20
#: Characters of an agenda without minutes. The quick answer cuts a result at
#: 6000 (``qa_agent.RESULT_MAX``); the lines around the list need the rest.
AGENDA_ROOM = 5200
#: In Vorlagen nachlesen ist Tiefe. Die häufigere Lücke ist Breite (eine
#: fehlende Station, die Debatte, eine Meldung): Am 29.11.2026 gingen beim
#: Klinikum sieben von acht Aufrufen ans Nachlesen von Zahlen, und drei
#: Belege fehlten weiter.
READ_TEMPLATE_MAX = 3
#: Stellen aus Anlagen, die das Nachfassen dazunehmen darf (Schalter
#: ``anlagen-stellen``): Jede ist eine eigene Quelle [A<n>] im Bericht.
ADD_ATTACHMENTS = 6
#: Frist je Modellaufruf. Der Client wartet bei einem stummen Anbieter zwei
#: Fristen ab (``llm._anlauf``) — mit 45 s standen am 29.11.2026 zweimal gut
#: anderthalb Minuten Stille im Fenster. Ein Aufruf braucht sonst 2 bis 6 s.
FRIST_S = 25.0
#: Länge des Satzes, den die wartende Person je Schritt liest. Kurz, weil die
#: Karte sonst zur Textwand wird — sechs Schritte zu je zwei Zeilen sind genug.
WHY_MAX = 110

_OUTCOME = {"accepted": "angenommen", "rejected": "ABGELEHNT", "postponed": "vertagt",
            "no_decision": "kein Beschluss", "settled": "behandelt", "noted": "zur Kenntnis"}


@dataclass
class Pool:
    """Das Material, das der Bericht lesen wird. Die Werkzeuge hängen an —
    dieselben Listen, die ``deepresearch._run`` weiterreicht."""

    candidates: list[dict]
    debates: list[dict]
    press: list[dict]
    #: Beschluss-id → Stelle der Vorlage, die ``read_template`` gelesen hat.
    passages: dict[int, str] = field(default_factory=dict)
    #: Die Anlagen-Zeilen des Berichts — nur mit dem Schalter ``anlagen-stellen``
    #: (sonst ``None``, und die Anlagen-Werkzeuge fehlen).
    attachments: list[dict] | None = None
    added: dict[str, int] = field(default_factory=lambda: {
        "decisions": 0, "speeches": 0, "press": 0, "session": 0, "attachments": 0})

    def room(self, kind: str) -> int:
        grenze = {"decisions": ADD_DECISIONS, "speeches": ADD_SPEECHES, "press": ADD_PRESS,
                  "session": ADD_SESSION, "attachments": ADD_ATTACHMENTS}[kind]
        return max(0, grenze - self.added[kind])

    def ids(self) -> dict[str, list[int]]:
        return {"decisions": [c["id"] for c in self.candidates],
                "speeches": [w["id"] for w in self.debates],
                "press": [p["id"] for p in self.press]}


@dataclass
class Result:
    findings: list[str] = field(default_factory=list)
    open: list[str] = field(default_factory=list)
    calls: int = 0
    rounds: int = 0
    #: Je Werkzeugaufruf: Name, Argumente, was dazukam — für den Messlauf.
    log: list[dict] = field(default_factory=list)
    #: Was VOR der Schleife im Material stand (Kennungen). Damit misst ein
    #: Lauf den Gewinn gepaart — zwei getrennte Läufe schwanken allein durch
    #: die Zerlegung um mehrere Belege (29.11.2026: ±8 von 197).
    before: dict[str, list[int]] = field(default_factory=dict)
    error: str | None = None


# --------------------------------------------------------------------------- #
# Die Kurzliste: was das Modell vom Material sieht
# --------------------------------------------------------------------------- #

def _de(iso: Any) -> str:
    s = str(iso or "")[:10]
    return f"{s[8:10]}.{s[5:7]}.{s[0:4]}" if len(s) == 10 else (s or "ohne Datum")


def _one_line(text: Any, limit: int) -> str:
    t = " ".join(str(text or "").split())
    return t if len(t) <= limit else t[:limit].rsplit(" ", 1)[0] + " …"


def decision_line(c: dict) -> str:
    ergebnis = _OUTCOME.get(str(c.get("outcome") or ""), str(c.get("outcome") or ""))
    kern = _one_line(c.get("summary") or c.get("official_text"), 150)
    kopf = " · ".join(p for p in (_de(c.get("session_date")), str(c.get("committee") or ""), ergebnis) if p)
    return f"[{c['id']}] {kopf} · {_one_line(c.get('title'), 110)}" + (f" — {kern}" if kern else "")


def speech_line(w: dict, limit: int = 220) -> str:
    wer = str(w.get("speaker") or "?")
    rolle = str(w.get("party") or w.get("art") or w.get("kind") or "").strip()
    zeile = (f"(W{w['id']}) {_de(w.get('session_date'))} {w.get('committee') or ''} · "
             f"{wer}{f' ({rolle})' if rolle else ''}: {_one_line(w.get('text'), limit)}")
    if w.get("answer"):
        zeile += f" || Antwort: {_one_line(w.get('answer'), limit)}"
    return zeile


def press_line(p: dict) -> str:
    return f"(P{p['id']}) {_de(p.get('date'))} {_one_line(p.get('title'), 120)}"


def digest(pool: Pool) -> str:
    """Das Material als Kurzliste — eine Zeile je Unterlage, älteste zuerst.

    Chronologisch und nicht nach Treffergüte: Die häufigste Lücke ist eine
    fehlende Station, und die sieht man nur in der Reihenfolge der Zeit.
    """
    def nach_datum(rows: list[dict], key: str) -> list[dict]:
        return sorted(rows, key=lambda r: str(r.get(key) or ""))

    teile = ["BESCHLÜSSE UND VORLAGEN:"]
    teile += [decision_line(c) for c in nach_datum(pool.candidates, "session_date")] or ["(keine)"]
    teile += ["", "WORTBEITRÄGE (Debatte, Anfragen, Antworten der Verwaltung):"]
    teile += [speech_line(w, 160) for w in nach_datum(pool.debates, "session_date")] or ["(keine)"]
    teile += ["", "PRESSEMITTEILUNGEN DER STADT:"]
    teile += [press_line(p) for p in nach_datum(pool.press, "date")] or ["(keine)"]
    if pool.attachments is not None:
        teile += ["", "STELLEN AUS ANLAGEN (Gutachten, Konzepte, Berichte; Kennung = Anlage):"]
        teile += [attachment_line(a) for a in pool.attachments] or ["(keine)"]
    return "\n".join(teile)


def attachment_line(a: dict) -> str:
    return (f"(A{a.get('document_id')}) {_one_line(a.get('label'), 120)} — "
            f"{_one_line(a.get('citation'), 140)}")


# --------------------------------------------------------------------------- #
# Werkzeuge
# --------------------------------------------------------------------------- #

_WHY = {"type": "string", "maxLength": WHY_MAX,
        "description": "EIN kurzer Satz in Ich-Form für die Person, die wartet, höchstens zwölf "
                       "Wörter: wo du nachsiehst und wozu (\"Ich lese die Ratsdebatte zur "
                       "Finanzierung nach.\"). Ohne Kennungen und ohne Fachwörter."}
_DESCRIPTIONS = {
    "search_decisions": "Sucht Beschlüsse und Vorlagen im Ratsarchiv (Bedeutung und Volltext). "
                        "`question`: eine eigenständige Suchfrage; `terms`: 3–8 Begriffe in der "
                        "Sprache der Vorlagen.",
    "search_speeches": "Sucht Wortbeiträge aus den Niederschriften: Debatte, Anfragen, Antworten "
                       "und Zusagen der Verwaltung — und nimmt die Beschlüsse mit, zu denen sie "
                       "gehören. Fragt die FRAGE nach einer Person, setze `speaker` (voller Name): "
                       "dann kommen genau ihre Beiträge.",
    "search_press": "Listet Pressemitteilungen der Stadt zum Thema, neueste zuerst — für den "
                    "aktuellen Stand, Termine, Verträge und das, was nach dem letzten Beschluss "
                    "geschah. `terms`: 2–4 Stichwörter, die in der Meldung stehen müssten "
                    "(z. B. „Stadion Vertrag“). Die Liste zeigt nur Datum und Titel; lies die "
                    "passenden danach mit `read_press`.",
    "read_press": "Liest Pressemitteilungen aus der Liste von `search_press` und nimmt sie ins "
                  "Material. `press_ids`: bis zu vier Kennungen (die Zahl hinter P).",
    "read_session": "Holt alle Beschlüsse EINER Sitzung. `session`: Gremium und Datum, z. B. "
                    "„Rat am 30.09.2024“ oder „Ausschuss für Stadtgrün, Umwelt und Klima am "
                    "12.02.2026“. Das richtige Werkzeug, wenn die Frage eine Sitzung nennt.",
    "follow_matter": "Verfolgt den Vorgang eines Beschlusses: die übrigen Stationen derselben Sache "
                     "(Ausschüsse, Rat, spätere Vorlagen), dazu jüngste Wortbeiträge und Meldungen.",
    "read_debate": "Liest die Aussprache zu genau diesem Beschluss: wer was gesagt hat, was die "
                   "Verwaltung geantwortet hat.",
    "read_template": "Liest die Stelle der Vorlage eines Beschlusses, an der die Stichwörter stehen "
                     "(Zahlen, Termine, Begründung).",
    "search_attachments": "Sucht Stellen im ganzen Text der Anlagen (Gutachten, Konzepte, Berichte, "
                          "Satzungen, Tabellen) — für Zahlen, Begründungen und Details, die nur dort "
                          "stehen. `question`: eine eigenständige Suchfrage in der Sprache der "
                          "Gutachten. Die besten Stellen kommen ins Material.",
    "attachment_outline": "Zeigt die Gliederung einer Anlage (Kapitel, Seitenzahl). `document_id`: "
                          "die Zahl hinter A in der Kurzliste.",
    "read_attachment": "Sucht in EINER Anlage die Stellen zu den Stichwörtern und nimmt sie ins "
                       "Material. `document_id`: die Zahl hinter A; `keywords`: wonach, gern der "
                       "Kapitelname aus der Gliederung.",
    "finish": "Beendet die Recherche. `findings`: was beim Nachfassen dazukam, je ein Satz mit "
              "Datum und der Kennung der Unterlage — nur, was in den Unterlagen steht. `open`: "
              "höchstens drei Lücken — was die FRAGE verlangt und in keiner Unterlage steht. "
              "Keine Bemerkungen, keine Einordnungen.",
}


_ATTACHMENT_TOOLS = ("search_attachments", "attachment_outline", "read_attachment")


def schemas(attachments: bool = False) -> list[dict]:
    def fn(name: str, props: dict, required: list[str]) -> dict:
        return {"type": "function", "function": {
            "name": name, "description": _DESCRIPTIONS[name],
            "parameters": {"type": "object", "properties": props, "required": required,
                           "additionalProperties": False}}}

    text = {"type": "string"}
    did = {"type": "integer", "description": "Die Kennung in eckigen Klammern aus der Kurzliste."}
    aid = {"type": "integer", "description": "Die Zahl hinter A aus der Kurzliste."}
    alle = [
        fn("search_decisions", {"why": _WHY, "question": text, "terms": text}, ["why", "question", "terms"]),
        fn("search_speeches", {"why": _WHY, "question": text, "terms": text, "speaker": text},
           ["why", "question", "terms"]),
        fn("search_press", {"why": _WHY, "question": text, "terms": text}, ["why", "question", "terms"]),
        fn("read_press", {"why": _WHY, "press_ids": {"type": "array", "items": {"type": "integer"},
                                                    "maxItems": 4}}, ["why", "press_ids"]),
        fn("read_session", {"why": _WHY, "session": text}, ["why", "session"]),
        fn("follow_matter", {"why": _WHY, "decision_id": did}, ["why", "decision_id"]),
        fn("read_debate", {"why": _WHY, "decision_id": did}, ["why", "decision_id"]),
        fn("read_template", {"why": _WHY, "decision_id": did, "keywords": text},
           ["why", "decision_id", "keywords"]),
        fn("search_attachments", {"why": _WHY, "question": text}, ["why", "question"]),
        fn("attachment_outline", {"why": _WHY, "document_id": aid}, ["why", "document_id"]),
        fn("read_attachment", {"why": _WHY, "document_id": aid, "keywords": text},
           ["why", "document_id", "keywords"]),
        fn("finish", {"findings": {"type": "array", "items": text, "maxItems": 14},
                      "open": {"type": "array", "items": text, "maxItems": 3}}, ["findings", "open"]),
    ]
    return [w for w in alle if attachments or w["function"]["name"] not in _ATTACHMENT_TOOLS]


def _plural(n: int, eins: str, viele: str) -> str:
    return f"{n} {eins if n == 1 else viele}"


def _add(pool: Pool, kind: str, rows: list[dict], target: list[dict],
         limit: int | None = None) -> list[dict]:
    """Hängt an, was neu ist und noch Platz hat. Gibt das Neue zurück."""
    have = {r["id"] for r in target}
    platz = pool.room(kind) if limit is None else min(limit, pool.room(kind))
    neu: list[dict] = []
    for r in rows:
        if len(neu) >= platz:
            break
        if r.get("id") is not None and r["id"] not in have:
            have.add(r["id"])
            neu.append(r)
    target.extend(neu)
    pool.added[kind] += len(neu)
    return neu


def _candidate(store: Any, pool: Pool, decision_id: Any) -> dict | None:
    try:
        did = int(decision_id)
    except (TypeError, ValueError):
        return None
    for c in pool.candidates:
        if c["id"] == did:
            return c
    rows = store.get_decisions_by_ids([did])
    return rows[0] if rows else None


class Tools:
    """Die Werkzeuge über EINEM Material-Pool. Jede Methode gibt
    ``(Text für das Modell, Zeile für den Menschen)`` zurück."""

    def __init__(self, store: Any, pool: Pool, question: str, emb: Any = None) -> None:
        self.store, self.pool, self.question = store, pool, question
        if emb is None:
            from council import embeddings as emb_mod
            emb = emb_mod
        self.emb = emb
        #: What the last search found: decisions best first, known ones
        #: included; press releases as listed, newest first.
        self.decisions_found: list[dict] = []
        self.press_listed: list[dict] = []

    def _find_decisions(self, question: str, terms: str) -> list[dict]:
        """The decisions of one search, best first."""
        hits = self.emb.hybrid_search(self.store, question or self.question, terms or question,
                                      top_k=8, pool=30)
        return self.store.get_decisions_by_ids([did for did, _s in hits])

    def search_decisions(self, question: str = "", terms: str = "", **_: Any) -> tuple[str, str]:
        rows = self.decisions_found = self._find_decisions(question, terms)
        bekannt = len(rows)
        neu = _add(self.pool, "decisions", rows, self.pool.candidates)
        bekannt -= len(neu)
        if not neu:
            return (f"Nichts Neues: {bekannt} Treffer standen schon in der Liste.",
                    "nichts Neues gefunden")
        return ("NEU IN DER LISTE:\n" + "\n".join(decision_line(c) for c in neu)
                + (f"\n({bekannt} weitere Treffer standen schon in der Liste.)" if bekannt else ""),
                f"{_plural(len(neu), 'weiterer Beschluss', 'weitere Beschlüsse')}: "
                + " · ".join(_one_line(c.get("title"), 60) for c in neu[:2])
                + (f" und {len(neu) - 2} weitere" if len(neu) > 2 else ""))

    def search_speeches(self, question: str = "", terms: str = "", speaker: str = "",
                        **_: Any) -> tuple[str, str]:
        from council import qa
        if speaker.strip():
            # Die Person auflösen wie bei „Frag den Rat“ — über ihre
            # Namensformen und ohne Namensvettern.
            person = qa.finde_person(self.store, speaker) or {}
            nachname = person.get("nachname") or speaker.strip().split()[-1]
            rows = self.emb.search_wortbeitraege_von_person(
                self.store, question or self.question, nachname, top_k=12,
                name=person.get("name") or "")
        else:
            hits = self.emb.search_wortbeitraege(self.store, question or self.question,
                                                 terms or question, top_k=8, kandidaten=150,
                                                 pair_max=700)
            rows = self.store.wortbeitraege_by_ids([wid for wid, _s in hits])
        return self._speeches(rows, qa, with_decisions=True)

    def _decisions_of(self, speeches: list[dict]) -> list[dict]:
        """Die Beschlüsse, zu denen diese Wortbeiträge gehören — über Sitzung
        und Tagesordnungspunkt, wie ``wortbeitraege_zu_beschluessen`` rückwärts."""
        ids: list[int] = []
        je_sitzung: dict[int, list[dict]] = {}
        for w in speeches:
            ks, top = w.get("ksinr"), w.get("top")
            if not ks or not top:
                continue
            if ks not in je_sitzung:
                je_sitzung[ks] = self.store.get_decisions(int(ks))
            w_nr, w_titel = self.store._top_schluessel(top)
            for d in je_sitzung[ks]:
                d_nr, d_titel = self.store._top_schluessel(d.get("title"))
                d_nr = str(d.get("item_number") or "").strip() or d_nr
                if (w_titel and d_titel and (d_titel in w_titel or w_titel in d_titel)) or (
                        w_nr and d_nr and w_nr == d_nr):
                    ids.append(d["id"])
                    break
        if not ids:
            return []
        haupt = self.store.hauptbeschluesse(sorted(set(ids)))
        return self.store.get_decisions_by_ids(sorted(haupt))

    def _speeches(self, rows: list[dict], qa: Any, with_decisions: bool = False) -> tuple[str, str]:
        neu = _add(self.pool, "speeches", rows, self.pool.debates)
        if not neu:
            return ("Nichts Neues: keine weiteren passenden Wortbeiträge.", "nichts Neues gefunden")
        qa.parteien_aufloesen(self.store, neu)
        qa.protokolle_verlinken(self.store, neu)
        namen = list(dict.fromkeys(str(w.get("speaker") or "") for w in neu if w.get("speaker")))
        text = "NEUE WORTBEITRÄGE:\n" + "\n".join(speech_line(w, 420) for w in neu)
        zeile = (f"{_plural(len(neu), 'weiterer Wortbeitrag', 'weitere Wortbeiträge')}"
                 + (f" · {', '.join(namen[:3])}" if namen else ""))
        if with_decisions:
            dazu = _add(self.pool, "decisions", self._decisions_of(neu), self.pool.candidates, limit=5)
            if dazu:
                text += "\n\nDIE BESCHLÜSSE DAZU (neu in der Liste):\n" + "\n".join(
                    decision_line(d) for d in dazu)
                zeile += f" · {_plural(len(dazu), 'Beschluss', 'Beschlüsse')} dazu"
        return text, zeile

    def search_press(self, question: str = "", terms: str = "", **_: Any) -> tuple[str, str]:
        frage = question or self.question
        ids = [pid for pid, _s in self.emb.search_presse(self.store, frage, terms or frage,
                                                         top_k=8, min_score=0.40, kandidaten=30)]
        # Dazu der Volltext: Eine Meldung, die „Vertrag“ und „Stadion“ im Titel
        # trägt, liegt der Frage „Wie ist der Stand?“ nicht ähnlich genug — der
        # Vektor-Kanal fand sie am 29.11.2026 auch im zweiten Anlauf nicht.
        if terms.strip():
            ids += [pid for pid, _sc, _sn in self.store.search_presse_fts(terms, limit=12)]
        have = {p["id"] for p in self.pool.press}
        rows = [p for p in self.store.presse_by_ids(list(dict.fromkeys(ids))) if p["id"] not in have]
        rows.sort(key=lambda p: str(p.get("date") or ""), reverse=True)
        rows = self.press_listed = rows[:14]
        if not rows:
            return ("Keine weiteren Pressemitteilungen dazu.", "nichts Neues gefunden")
        # Nur die Liste: Zu großen Themen gibt es Dutzende Meldungen, und
        # welche die Lücke schließt, sieht man am Titel — nicht an der
        # Ähnlichkeit. Ins Material kommt, was `read_press` auswählt.
        return ("PRESSEMITTEILUNGEN, DIE NOCH NICHT IM MATERIAL SIND (neueste zuerst) — wähle "
                "mit `read_press` die aus, die eine Lücke schließen:\n"
                + "\n".join(press_line(p) for p in rows),
                f"{_plural(len(rows), 'Meldung', 'Meldungen')} zur Auswahl")

    def read_press(self, press_ids: Any = None, **_: Any) -> tuple[str, str]:
        ids = [int(i) for i in (press_ids if isinstance(press_ids, list) else [])
               if isinstance(i, (int, float)) or str(i).isdigit()][:4]
        rows = self.store.presse_by_ids(ids)
        if not rows:
            return ("Diese Meldungen gibt es nicht.", "nichts gefunden")
        # Auch was schon im Material steht, wird gelesen: Die Kurzliste zeigt
        # nur den Titel, und für einen Befund braucht es den Text.
        _add(self.pool, "press", rows, self.pool.press)
        return ("GELESEN (alle stehen jetzt im Material):\n" + "\n".join(
            f"{press_line(p)} — {_one_line(p.get('auszug'), 600)}" for p in rows),
                f"{_plural(len(rows), 'Pressemitteilung', 'Pressemitteilungen')} gelesen: "
                + " · ".join(_one_line(p.get("title"), 60) for p in rows[:2]))

    def read_session(self, session: str = "", **_: Any) -> tuple[str, str]:
        from council import course, qa, vorlagen as vorlagen_mod
        sitzungen = qa.finde_sitzungen(self.store, session)[:2]
        if not sitzungen:
            return (f"Keine Sitzung gefunden zu „{session}“. Nenne Gremium und Datum.",
                    "keine Sitzung gefunden")
        teile, neu_gesamt, to_gesamt = [], 0, 0
        for sitzung in sitzungen:
            rows = self.store.get_decisions_by_ids(list(sitzung.get("decision_ids") or []))
            neu = _add(self.pool, "session", rows, self.pool.candidates)
            neu_gesamt += len(neu)
            kopf = f"{sitzung.get('committee')} am {_de(sitzung.get('session_date'))}"
            if not rows:
                ksinr = sitzung.get("ksinr")
                agenda = [a for a in (self.store.agenda_items(ksinr) if ksinr else [])
                          if a.get("is_public", 1)]
                to_gesamt += len(agenda)
                if agenda:
                    nrs = [a.get("template_number") or "" for a in agenda if a.get("template_number")]
                    texte = self.store.vorlage_texts_for(nrs) if nrs else {}
                    # Every item with its title; the excerpts share the room that
                    # is left. Until 12/2026 it was the first 25 items, and the
                    # rest of a council agenda was missing without a word.
                    punkte, rest = qa.agenda_inhalt(agenda)
                    video = {str(v.get("item_number") or ""): qa.video_outcome_text(v)
                             for v in sitzung.get("video_results") or []}
                    zeilen, auszuege = [], []
                    for a in punkte:
                        nr = (a.get("template_number") or "").strip()
                        top = str(a.get("item_number") or "?")
                        ergebnis = video.get(top.split()[-1].rstrip("."))
                        zeilen.append(f"- TOP {top}: {_one_line(a.get('title'), 120)}"
                                      + (f" (Vorlage {nr})" if nr else "")
                                      + (f" → {ergebnis}" if ergebnis else ""))
                        auszuege.append(vorlagen_mod.excerpt(texte.get(nr) or "", 500))
                    platz = (AGENDA_ROOM - sum(map(len, zeilen))) // max(1, sum(map(bool, auszuege)))
                    if platz >= 80:
                        zeilen = [z + (f" — {_one_line(t, min(380, platz))}" if t else "")
                                  for z, t in zip(zeilen, auszuege, strict=True)]
                    if rest:
                        zeilen.append(rest)
                    teile.append(
                        f"{kopf}: noch keine Beschlüsse (Protokoll steht aus), "
                        f"aber {course.item_counts(agenda)[0]} öffentliche Tagesordnungspunkte"
                        + (" (→ = vorläufiges Ergebnis aus der Ratsübertragung, so benennen)" if video else "")
                        + ":\n" + "\n".join(zeilen))
                else:
                    teile.append(f"{kopf}: noch keine Beschlüsse (kein Protokoll).")
            else:
                teile.append(f"{kopf} — {len(rows)} Beschlüsse, {len(neu)} neu in der Liste:\n"
                             + "\n".join(decision_line(d) for d in neu))
        # Eine Sitzung ist mehr als ihre Titel: Was gesagt wurde und was danach
        # im Rat geschah, steht nicht in dieser Liste.
        teile.append("Für die wichtigen Punkte fehlt jetzt noch die Aussprache (`read_debate`) "
                     "und, wo ein Ausschuss nur empfohlen hat, was danach geschah (`follow_matter`).")
        erste = sitzungen[0]
        detail = (
            _plural(neu_gesamt, "Beschluss", "Beschlüsse") + " dazu" if neu_gesamt
            else _plural(to_gesamt, "Tagesordnungspunkt", "Tagesordnungspunkte") + " (ohne Protokoll)"
            if to_gesamt else "alles schon in der Liste"
        )
        return ("\n\n".join(teile),
                f"{erste.get('committee')} am {_de(erste.get('session_date'))}: {detail}")

    def follow_matter(self, decision_id: Any = None, **_: Any) -> tuple[str, str]:
        from council import akte_suche, qa
        c = _candidate(self.store, self.pool, decision_id)
        if c is None:
            return (f"Den Beschluss {decision_id} gibt es nicht.", "nichts gefunden")
        akte = akte_suche.material(self.store, self.question, [c])
        neu_b = _add(self.pool, "decisions", akte["decisions"], self.pool.candidates)
        neu_w = _add(self.pool, "speeches", akte["speeches"], self.pool.debates)
        neu_p = _add(self.pool, "press", akte["press"], self.pool.press)
        if neu_w:
            qa.parteien_aufloesen(self.store, neu_w)
            qa.protokolle_verlinken(self.store, neu_w)
        if not (neu_b or neu_w or neu_p):
            return ("Nichts Neues: Alle Stationen dieses Vorgangs stehen schon in der Liste.",
                    "keine weiteren Stationen")
        teile = []
        if neu_b:
            teile.append("WEITERE STATIONEN DES VORGANGS:\n" + "\n".join(
                decision_line(d) for d in sorted(neu_b, key=lambda d: str(d.get("session_date") or ""))))
        if neu_w:
            teile.append("WORTBEITRÄGE DAZU:\n" + "\n".join(speech_line(w, 420) for w in neu_w))
        if neu_p:
            teile.append("PRESSEMITTEILUNGEN DAZU:\n" + "\n".join(press_line(p) for p in neu_p))
        was = [t for t in (
            _plural(len(neu_b), "weitere Station", "weitere Stationen") if neu_b else "",
            _plural(len(neu_w), "Wortbeitrag", "Wortbeiträge") if neu_w else "",
            _plural(len(neu_p), "Pressemitteilung", "Pressemitteilungen") if neu_p else "") if t]
        return "\n\n".join(teile), " · ".join(was)

    def read_debate(self, decision_id: Any = None, **_: Any) -> tuple[str, str]:
        from council import qa
        c = _candidate(self.store, self.pool, decision_id)
        if c is None:
            return (f"Den Beschluss {decision_id} gibt es nicht.", "nichts gefunden")
        rows = self.store.wortbeitraege_zu_beschluessen([c], max_gesamt=10, max_je_top=10)
        if not rows:
            return ("Zu diesem Beschluss ist keine Aussprache protokolliert.", "keine Aussprache protokolliert")
        neu = _add(self.pool, "speeches", rows, self.pool.debates)
        if neu:
            qa.parteien_aufloesen(self.store, neu)
            qa.protokolle_verlinken(self.store, neu)
        namen = list(dict.fromkeys(str(w.get("speaker") or "") for w in rows if w.get("speaker")))
        # Wie bei der Presse: gelesen wird auch, was schon im Material steht.
        return (f"DIE AUSSPRACHE ZU [{c['id']}] ({len(neu)} Beiträge neu im Material):\n"
                + "\n".join(speech_line(w, 420) for w in rows),
                f"{_plural(len(rows), 'Wortbeitrag', 'Wortbeiträge')} gelesen"
                + (f" · {', '.join(namen[:3])}" if namen else ""))

    def read_template(self, decision_id: Any = None, keywords: str = "", **_: Any) -> tuple[str, str]:
        from council import qa
        from council import vorlagen
        if len(self.pool.passages) >= READ_TEMPLATE_MAX:
            return ("Nicht ausgeführt: Du hast genug in Vorlagen nachgelesen. Fehlt noch eine "
                    "Station, die Debatte oder eine Meldung? Sonst `finish`.", "genug nachgelesen")
        c = _candidate(self.store, self.pool, decision_id)
        nr = str((c or {}).get("template_number") or "").strip()
        if c is None or not nr:
            return ("Zu diesem Beschluss gibt es keine Vorlage mit Text.", "keine Vorlage mit Text")
        text = self.store.vorlage_texts_for([nr]).get(nr) or ""
        stelle = qa.fundstelle(vorlagen.excerpt(text, None), keywords or self.question, keywords,
                               breite=1600, saetze=6) if text else ""
        if not stelle:
            return (f"In der Vorlage {nr} steht zu „{keywords}“ nichts.", "dazu steht dort nichts")
        self.pool.passages[c["id"]] = stelle
        if all(c["id"] != x["id"] for x in self.pool.candidates):
            _add(self.pool, "decisions", [c], self.pool.candidates)
        return (f"AUS DER VORLAGE {nr} (zu [{c['id']}]):\n{stelle}",
                f"Stelle in der Vorlage {nr} gelesen")


    # ---- Anlagen (Schalter ``anlagen-stellen``) -------------------------------

    def _take_passages(self, passages: list[dict]) -> tuple[str, int]:
        from council import attachment_passages as ap

        target = self.pool.attachments if self.pool.attachments is not None else []
        for a in target:   # the channel's rows: ``_add`` deduplicates on ``id``
            a.setdefault("id", a.get("passage_id"))
        have = {a.get("passage_id") for a in target}
        rows = [r for r in ap.attachment_rows(self.store, passages) if r["passage_id"] not in have]
        for r in rows:
            r["id"] = r["passage_id"]
        neu = _add(self.pool, "attachments", rows, target)
        text = "\n\n".join(f"(A{r['document_id']}) {r['label']}:\n{r['citation']}" for r in rows[:4])
        return text, len(neu)

    def search_attachments(self, question: str = "", **_: Any) -> tuple[str, str]:
        from council import attachment_passages as ap

        if self.pool.room("attachments") <= 0:
            return ("Nicht ausgeführt: Genug Stellen aus Anlagen im Material. Sonst `finish`.",
                    "genug aus Anlagen")
        found = ap.search(self.store, question or self.question, k=4,
                          min_relevance=ap.MIN_RELEVANCE)
        if not found:
            return ("Dazu steht in den Anlagen nichts.", "in den Anlagen nichts gefunden")
        text, neu = self._take_passages(found)
        return (f"STELLEN AUS ANLAGEN:\n{text}",
                f"{_plural(neu, 'Stelle', 'Stellen')} aus Anlagen dazu")

    def attachment_outline(self, document_id: Any = None, **_: Any) -> tuple[str, str]:
        from council import attachment_passages as ap

        try:
            info = ap.outline(self.store, int(document_id))
        except (TypeError, ValueError):
            info = None
        if not info:
            return ("Zu dieser Kennung gibt es keine Anlage mit Text.", "keine Anlage mit Text")
        kapitel = "\n".join(f"- {k}" for k in info["chapters"][:60]) or "(keine Gliederung erkannt)"
        return (f"GLIEDERUNG von (A{document_id}) {info['label']} (Vorlage {info['template_number']}, "
                f"{info['pages'] or '?'} Seiten):\n{kapitel}", "Gliederung gelesen")

    def read_attachment(self, document_id: Any = None, keywords: str = "", **_: Any) -> tuple[str, str]:
        from council import attachment_passages as ap

        if self.pool.room("attachments") <= 0:
            return ("Nicht ausgeführt: Genug Stellen aus Anlagen im Material. Sonst `finish`.",
                    "genug aus Anlagen")
        try:
            h = ap.hash_for_document(self.store, int(document_id))
        except (TypeError, ValueError):
            h = None
        if not h:
            return ("Zu dieser Kennung gibt es keine Anlage mit Text.", "keine Anlage mit Text")
        found = ap.search(self.store, keywords or self.question, k=3, hashes={h})
        if not found:
            return (f"In dieser Anlage steht zu „{keywords}“ nichts.", "dazu steht dort nichts")
        text, neu = self._take_passages(found)
        return (f"AUS DER ANLAGE:\n{text}", f"{_plural(neu, 'Stelle', 'Stellen')} in der Anlage gelesen")


# --------------------------------------------------------------------------- #
# Die Schleife
# --------------------------------------------------------------------------- #

_STEP_TEXT = {
    "search_decisions": "Beschlüsse nachsuchen", "search_speeches": "Wortbeiträge nachsuchen",
    "search_press": "Pressemitteilungen nachsuchen", "read_press": "Pressemitteilungen lesen",
    "read_session": "Die Sitzung nachschlagen",
    "follow_matter": "Den Vorgang verfolgen",
    "read_debate": "Die Aussprache lesen", "read_template": "In der Vorlage nachlesen",
    "search_attachments": "In Anlagen nachsuchen", "attachment_outline": "Die Gliederung lesen",
    "read_attachment": "In der Anlage nachlesen",
}


def _why(args: dict, name: str) -> str:
    """Der Satz für den Menschen — vom Modell geschrieben, also gekappt und entschärft."""
    satz = _one_line(defuse(str(args.get("why") or ""))[0], WHY_MAX)
    # Ohne Schlusspunkt: Die Liste hängt dem laufenden Schritt selbst „ …“ an,
    # wie beim Suchweg von „Frag den Rat“.
    return satz.rstrip(". ") or _STEP_TEXT.get(name, "Nachsuchen")


def _clean_list(raw: Any, limit: int, width: int) -> list[str]:
    if not isinstance(raw, list):
        return []
    return [t for t in (_one_line(x, width) for x in raw[:limit]) if t]


def run(store: Any, question: str, facets: list[dict], pool: Pool, *,
        emit: Callable[[dict], None] = lambda _e: None,
        stop: Callable[[], bool] = lambda: False,
        model: str | None = None, emb: Any = None) -> Result:
    """Die Recherche nachfassen. Erweitert ``pool`` und gibt die Notizen zurück.

    Scheitert ein Modellaufruf, endet die Schleife mit dem, was bis dahin
    dazukam — die Recherche läuft dann wie ohne sie weiter (``Result.error``).
    """
    model = model or MODEL
    result = Result(before=pool.ids())
    tools = Tools(store, pool, question, emb)
    schon: set[str] = set()
    teilfragen = "\n".join(f"- {f.get('name')}: {f.get('question')}" for f in facets)
    messages: list[dict] = [
        {"role": "system", "content": prompts.render("deep_agent", max_calls=MAX_CALLS,
                                                     heute=_heute())},
        {"role": "user", "content": (f"FRAGE: {question.strip()[:300]}\n\nTEILFRAGEN:\n{teilfragen}\n\n"
                                     f"BISHER GEFUNDEN:\n{defuse(digest(pool))[0]}")},
    ]
    extra = llm.web_denk_extra(model, FEATURE)
    werkzeuge = schemas(attachments=pool.attachments is not None)
    emit({"text": "Das Gefundene gegen die Frage halten"})
    geprueft = False
    for runde in range(MAX_ROUNDS):
        if stop():
            return result
        letzte = runde == MAX_ROUNDS - 1 or result.calls >= MAX_CALLS
        wahl: Any = ({"type": "function", "function": {"name": "finish"}} if letzte else "required")
        try:
            # Der Name steht wörtlich da: Die Wächter für Kostentabelle und
            # Benchmark-Katalog suchen `_feature="…"` im Quelltext.
            resp = llm.chat_complete(model=model, _feature="deep_agent", temperature=0, max_tokens=1400,
                                     timeout=FRIST_S, messages=messages, tools=werkzeuge,
                                     tool_choice=wahl, **extra)
        except Exception as exc:  # noqa: BLE001 — die Schleife ist Zusatz, nie Blocker
            _log.warning("Recherche-Schleife: Modellaufruf scheiterte in Runde %d", runde + 1,
                         exc_info=True)
            result.error = f"{type(exc).__name__}: {str(exc)[:200]}"
            break
        result.rounds += 1
        nachricht = resp.choices[0].message
        aufrufe = list(getattr(nachricht, "tool_calls", None) or [])
        if not aufrufe:
            break
        messages.append({"role": "assistant", "content": nachricht.content or None,
                         "tool_calls": [{"id": a.id, "type": "function",
                                         "function": {"name": a.function.name,
                                                      "arguments": a.function.arguments or "{}"}}
                                        for a in aufrufe]})
        if not geprueft:
            # Das Ergebnis des ersten Blicks: fehlt etwas oder nicht?
            geprueft = True
            sucht = any(a.function.name != "finish" for a in aufrufe)
            emit({"detail": "da fehlt noch etwas — ich fasse nach" if sucht
                  else "nichts fehlt, das Material reicht"})
        fertig = False
        for a in aufrufe:
            name = a.function.name
            try:
                args = json.loads(a.function.arguments or "{}")
                if not isinstance(args, dict):
                    args = {}
            except ValueError:
                args = {}
            if name == "finish":
                result.findings = _clean_list(args.get("findings"), 14, 320)
                result.open = _clean_list(args.get("open"), 3, 220)
                fertig = True
                messages.append({"role": "tool", "tool_call_id": a.id, "content": "ok"})
                continue
            if (result.calls >= MAX_CALLS or stop() or name not in _STEP_TEXT
                    or (name in _ATTACHMENT_TOOLS and pool.attachments is None)):
                messages.append({"role": "tool", "tool_call_id": a.id,
                                 "content": "Nicht ausgeführt: Die Aufrufe sind aufgebraucht. "
                                            "Rufe jetzt `finish`."})
                continue
            # Derselbe Aufruf noch einmal bringt dasselbe Ergebnis — nicht
            # ausführen, nicht zählen, nicht zeigen (Behrens-Fall, 29.11.2026:
            # dreimal dieselbe Aussprache gelesen).
            marke = name + json.dumps({k: v for k, v in sorted(args.items()) if k != "why"},
                                      ensure_ascii=False, sort_keys=True)
            if marke in schon:
                messages.append({"role": "tool", "tool_call_id": a.id,
                                 "content": "Schon ausgeführt — das Ergebnis steht oben. "
                                            "Suche etwas anderes oder rufe `finish`."})
                continue
            schon.add(marke)
            result.calls += 1
            emit({"text": _why(args, name)})
            vorher = dict(pool.added)
            try:
                text, zeile = getattr(tools, name)(**args)
            except Exception:  # noqa: BLE001 — ein kaputtes Werkzeug beendet nicht die Recherche
                _log.warning("Recherche-Schleife: %s scheiterte", name, exc_info=True)
                text, zeile = "Das Werkzeug ist gescheitert.", "das hat nicht geklappt"
            emit({"detail": zeile})
            result.log.append({"tool": name, "args": {k: v for k, v in args.items() if k != "why"},
                               "why": args.get("why"), "result": zeile,
                               "added": {k: pool.added[k] - vorher[k] for k in pool.added}})
            messages.append({"role": "tool", "tool_call_id": a.id, "content": defuse(text)[0][:6000]})
        if fertig:
            break
    if result.calls:
        emit({"text": "Nachfassen abgeschlossen", "detail": _summary(result, pool)})
    return result


def _summary(result: Result, pool: Pool) -> str:
    beschluesse = pool.added["decisions"] + pool.added["session"]
    dazu = [t for t in (
        _plural(beschluesse, "Beschluss", "Beschlüsse") if beschluesse else "",
        _plural(pool.added["speeches"], "Wortbeitrag", "Wortbeiträge") if pool.added["speeches"] else "",
        _plural(pool.added["press"], "Pressemitteilung", "Pressemitteilungen") if pool.added["press"] else "",
        _plural(pool.added["attachments"], "Stelle aus Anlagen", "Stellen aus Anlagen")
        if pool.added["attachments"] else "",
    ) if t]
    kopf = f"{' · '.join(dazu)} dazugekommen" if dazu else "nichts Neues dazugekommen"
    return kopf + (f" · {_plural(len(result.open), 'Punkt bleibt', 'Punkte bleiben')} offen"
                   if result.open else "")


def _heute() -> str:
    from council import qa
    return qa._heute()


def notes_block(result: Result | Any, with_findings: bool = False) -> str:
    """Die Notizen der Schleife für den Berichts-Prompt — leer, wenn es nichts zu sagen gibt.

    **Ab Werk nur, was offen blieb.** Die Befunde gehen NICHT in den Prompt:
    Das Modell der Schleife sieht vom Material nur die Kurzliste und was es
    selbst nachliest — seine Befunde sind deshalb eine Auswahl, kein Abbild.
    Am 29.11.2026 gemessen (Schlossplatz-Spielplatz, gepaart): Mit den
    Befunden im Prompt fiel der Bericht von 73 % auf 50 % Abdeckung, weil er
    sich an den zehn notierten Sätzen ausrichtete und den Kernfakt daneben
    (die Aussage der Verwaltung vom April 2026) wegließ. ``with_findings``
    gibt es für genau diesen Vergleich im Messlauf.

    „Offen geblieben“ steht dabei, damit der Bericht eine Lücke benennt, statt
    sie zu füllen.
    """
    findings = list(getattr(result, "findings", None) or []) if with_findings else []
    offen = list(getattr(result, "open", None) or [])
    if not (findings or offen):
        return ""
    teile = ["\nNOTIZEN DER RECHERCHE (von Ratslotse beim Durchsehen der Unterlagen notiert. "
             "Maßgeblich bleibt der Wortlaut der Unterlagen oben — sie sind vollständig, die "
             "Notizen sind es nicht; übernimm nichts, was dort nicht steht):"]
    if findings:
        teile.append("Beim Nachfassen aufgefallen (zusätzlich zu allem, was die Unterlagen sonst hergeben):")
        teile += [f"- {f}" for f in findings]
    if offen:
        teile.append("Trotz gezielter Suche nicht gefunden — sage das an der passenden Stelle in "
                     "einem Satz („… habe ich nicht gefunden“), statt eine Annahme zu treffen:")
        teile += [f"- {o}" for o in offen]
    return defuse("\n".join(teile))[0] + "\n"
