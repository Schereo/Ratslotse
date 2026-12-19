#!/usr/bin/env python3
"""Wide gold cases: drafted from council documents, checked three times.

The hand-built gold set (``eval/cases_deep_gold.json``) has 36 cases. A loop
that tunes on 24 of them reaches 100 % by learning those 24 (Tim, 19.12.2026:
"viel zu klein"). Hand-building a case takes about a quarter of an hour, so
the set does not grow that way.

This builder draws matters the public cares about (interest score of the
decisions, spread over the policy fields), hands the decision texts to a model
on the subscription and lets it write what a person builds by hand: a question
in everyday words, the facts a good answer needs, one or two claims that
would be wrong. A draft only becomes a case when it survives three checks:

1. **Quote.** Every fact carries a verbatim quote, and the quote must stand in
   the source it names.
2. **Figures.** Every date and every number of two or more digits in a fact
   must stand in the sources. A model that rounds or invents a sum loses the
   fact.
3. **Second reader.** Another model, which did not write the draft, confirms
   each fact against the sources, each forbidden claim as clearly wrong and
   the question as unambiguous. What it does not confirm is dropped.

The cases go into ``eval/cases_gold_breit.json`` with ``"herkunft":
"dokument"`` — next to the hand-built set, not into it: the numbers of the
core set stay comparable, and nobody mistakes a drafted case for a
hand-checked one. A third is marked as holdout (``eval/SCHLEIFE.md``).

What these cases are not: questions real people asked. The facts come from
the documents, the wording from how people ask: the questions of the first
113 cases were rewritten by hand on 19.12.2026 (short, everyday words instead
of the title in the file, often no year; the drafted question stays as the
first entry of ``varianten``), and ``STYLE`` tells the draft model the same
for every case drawn since. No sentence of a real question is in the file.

    python eval/build_gold_breit.py ziehen --n 60          # sample the matters
    python eval/build_gold_breit.py entwerfen               # draft and check (resumes)
    python eval/build_gold_breit.py zeigen                  # read them by hand
    python eval/build_gold_breit.py schreiben [--ohne id,id]

**Hard cases** (``ziehen --art …``). One decision per question is what the
documents offer most easily and what real people ask least. Read against the
122 questions stored in production (12/2026, ``docs/gold-messbuch.md``), these
shapes were missing, and each has its own way to bundle sources:

- ``stand``: a project of a district with several decisions — "what became
  of it?"; the one core fact is what holds after the latest decision.
- ``antrag``: a motion of a faction on its way through the committees.
- ``sitzung``: the decisions of one committee meeting.
- ``vergleich``: the same recurring matter in two or three years.
- ``folge``: a follow-up inside a conversation; the question does not name
  the matter, the turn before does (``verlauf`` in the case).
- ``irrtum``: a question that rests on one false assumption ("Warum hat der
  Rat … abgelehnt?" when he agreed, "Stimmt es, dass …?"). The core fact is
  the correction, the first forbidden claim the assumption itself.

They pass like every drafted case: on their core facts (``limit_core`` says
which stay) and without a forbidden claim. The harder rule they started with
— 60 % coverage on top — failed good answers for leaving out the wording of
a decision.

Only public council documents go to the subscription model. Matters that
name private people (bequests, donations) are left out, and the drafts are
read for names before they are written: the repo is public.
"""
from __future__ import annotations

import argparse
import hashlib
import json
import random
import re
import sys
from collections import defaultdict
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from kern import dbfehler  # noqa: E402
from scripts import abo_richter  # noqa: E402

CORE = ROOT / "eval" / "cases_deep_gold.json"
WIDE = ROOT / "eval" / "cases_gold_breit.json"
WORK = Path.home() / ".cache" / "ratslotse" / "gold-breit"
DB = ROOT / "data" / "council.sqlite"

DRAFT_MODEL = "gemini-4-neon-high"
CHECK_MODEL = "claude-opus-5-5-medium"
SINCE = "2022-01-01"
MIN_INTEREST = 55
MAX_SOURCES = 5
MAX_TEXT = 2500

# Matters that name private people: a bequest carries the full name and the
# address of the person who left it. The council record is public, a test
# file in a public repo is not the place to repeat it. Read the drafts for
# names all the same (``zeigen``) — a title does not always tell.
PRIVATE = re.compile(r"vermächtnis|nachlass|erbschaft|erblasser|spende|schenkung|nachruf", re.I)

ARTEN = ("beschluss", "stand", "antrag", "sitzung", "vergleich", "folge", "irrtum")
# Motions of factions and groups only: one of a single council member would
# make the question hang on a named person.
MOTION = re.compile(r"\(([^()]*(?:Fraktion|Gruppe)[^()]*) vom \d{2}\.\d{2}\.\d{4}\)")

OUTCOME = {"accepted": "angenommen", "rejected": "abgelehnt", "noted": "zur Kenntnis genommen",
           "postponed": "vertagt", "settled": "erledigt", "no_decision": "ohne Beschluss"}
VOTE = {"unanimous": "einstimmig", "majority": "mehrheitlich"}

DRAFT_PROMPT = """Du baust einen Prüffall für eine Auskunft über den Oldenburger Stadtrat. Unten stehen QUELLEN aus dem Ratsinformationssystem: die Beratungen eines Vorgangs.

Schreibe:
1. "frage": eine Frage, wie sie eine Bürgerin ohne Vorwissen stellen würde. Alltagssprache. Keine Vorlagennummer, kein Aktenzeichen, den Titel nicht abschreiben. Aber eindeutig: Sache und Ort müssen erkennbar sein, und wenn es zum selben Thema mehrere Beschlüsse geben kann, nenne Jahr oder Anlass.
2. "variante": dieselbe Frage anders gestellt (anderer Einstieg, andere Wörter, gleiche Auskunft).
3. "pflicht": 2 bis 5 Fakten, die eine gute Antwort enthalten muss. Jeder Fakt ist ein vollständiger Satz, der für sich verständlich ist, mit Datum und Gremium, wo es darauf ankommt. Beträge und Daten genau so schreiben, wie sie in der Quelle stehen — nicht runden, nicht umrechnen.
   - "gewicht": 3 = ohne diesen Fakt ist die Frage nicht beantwortet — genau EIN Fakt, zwei nur, wenn die Frage zwei Teile hat; 2 = wichtig; 1 = Zusatz.
   - Was beschlossen wurde, zählt mehr als die Formalie: höchstens ein Fakt zum Abstimmungsergebnis, keiner zu Wirtschaftsprüfern, TOP-Nummern oder Antragsdatum.
   - "quelle": Nummer der Quelle, die den Fakt trägt.
   - "zitat": die Stelle dieser Quelle, die den Fakt trägt, WÖRTLICH kopiert, höchstens 200 Zeichen.
4. "verboten": 1 bis 2 Behauptungen, die nach den Quellen eindeutig FALSCH sind und die eine schlechte Antwort leicht aufstellen könnte (falsches Ergebnis, falsches Gremium, falscher Betrag, „noch nicht entschieden“ bei einem Beschluss). Als Aussagesatz. Höchstens eine davon zum Stimmverhältnis.
5. "punktfrage": true, wenn die Frage nach einer einzelnen Auskunft fragt (wann, wie viel, ob), sonst false.

Nur was in den Quellen steht. Nichts ergänzen, nichts schätzen, kein Wissen von außerhalb.
Taugt der Vorgang nicht für eine Bürgerfrage (reine Formalie, Text ohne Aussage), antworte nur {{"brauchbar": false, "grund": "…"}}.

QUELLEN:
{quellen}

Antworte NUR als JSON:
{{"brauchbar": true, "frage": "…", "variante": "…", "punktfrage": false,
  "pflicht": [{{"gewicht": 3, "fakt": "…", "quelle": 1, "zitat": "…"}}],
  "verboten": [{{"behauptung": "…"}}]}}"""

STYLE = """So fragen echte Nutzerinnen und Nutzer (Auswertung der gespeicherten Fragen): kurz, in Alltagswörtern statt Aktentiteln (»Bustickets« statt »VBN-Tarifanpassung«, »Windräder« statt »Teilflächennutzungsplan Windenergie«), meist ohne Jahr, Ausschüsse gern mit Abkürzung. Schreibe die Frage so — nicht wie eine Überschrift der Verwaltung. Keine Vorlagennummer, den Titel nicht abschreiben. {schreibweise}"""

# How the question is typed is drawn per case, not left to the model: asked
# for "sometimes lower case", it wrote five of seven pilot questions that way.
WRITING = (
    "Schreibe sie in normaler Rechtschreibung, kurz.",
    "Schreibe sie in normaler Rechtschreibung, kurz.",
    "Schreibe sie in normaler Rechtschreibung, mit zwei Teilen in einem Satz.",
    "Schreibe sie halb erinnert (»da gab es doch mal …«), in normaler Rechtschreibung.",
    "Schreibe sie klein und ohne Fragezeichen, wie schnell getippt.",
)

# The same for the false assumption of an ``irrtum`` case: left to itself, the
# model wrote "why was it rejected?" for four of six pilot cases.
WRONG = (
    "ein falsches Ergebnis (»Warum hat der Rat … abgelehnt?«, obwohl er zugestimmt hat — oder umgekehrt)",
    "ein falscher Betrag oder eine falsche Zahl",
    "eine Einzelheit des Inhalts, die so nicht beschlossen wurde",
    "ein falsches Gremium oder ein falscher Zeitpunkt",
    "eine Behauptung zum Prüfen (»Stimmt es, dass …?«) über das, was beschlossen wurde",
)


# And for what a follow-up asks: five of the first twenty asked where the
# money came from, two asked "what else was decided" (no single answer).
FOLLOW = (
    "nach den Kosten oder einem Betrag",
    "nach der Abstimmung (wie, mit wie vielen Gegenstimmen)",
    "nach dem Zeitpunkt, einer Frist oder ab wann es gilt",
    "nach einer Bedingung, einem Vorbehalt oder einer Ausnahme",
    "nach dem Wer (wer hat es beantragt, wer ist Träger, wer zahlt)",
    "nach dem nächsten Schritt, den der Beschluss vorsieht",
)


def drawn(options: tuple[str, ...], root: str, salt: str = "") -> str:
    return options[int(hashlib.sha256((salt + root).encode()).hexdigest(), 16) % len(options)]


TASK = {
    "stand": """Die Quellen gehören zu EINEM Vorhaben ({hint}). Frage nach dem Stand oder dem Verlauf (»Wie ist der Stand bei …?«, »Was ist aus … geworden?«, »Was passiert mit …?«) — ohne Jahr, das Vorhaben in Alltagswörtern.
Kernfakt (Gewicht 3): was nach dem JÜNGSTEN Beschluss gilt — genau einer. Die grundlegende Entscheidung davor und die Schritte dazwischen bekommen Gewicht 2. Die Fakten müssen aus mindestens zwei verschiedenen Quellen stammen.""",
    "antrag": """Die Quellen zeigen den Weg EINES Antrags aus der Politik durch die Gremien. Frage, was aus dem Antrag wurde: Nenne, wer ihn gestellt hat, und das Anliegen in Alltagswörtern.
Kernfakten (Gewicht 3): was der Antrag wollte, und wie zuletzt darüber entschieden wurde (Gremium, Ergebnis).""",
    "sitzung": """Die Quellen sind die wichtigsten Beschlüsse EINER Sitzung ({hint}). Frage, was das Gremium in dieser Sitzung beschlossen hat — mit dem Datum, das Gremium gern mit seiner gängigen Abkürzung oder Kurzform.
Je Quelle höchstens ein Fakt: der Kern des Beschlusses, so dass man die Sache erkennt. Gewicht 3 für die ein bis zwei wichtigsten Beschlüsse, 2 für die übrigen.""",
    "vergleich": """Die Quellen sind Beschlüsse zur selben wiederkehrenden Sache aus verschiedenen Jahren. Frage nach der Entwicklung oder dem Vergleich (»Wie hat sich … von 2024 auf 2025 verändert?«, »Ist … teurer geworden?«).
Kernfakten (Gewicht 3): je Jahr die entscheidende Zahl oder Festlegung — mindestens zwei Kernfakten aus zwei verschiedenen Quellen. Rechne nichts aus, was nicht dasteht.""",
    "folge": """Die Quellen gehören zu einem Vorgang. Im Gespräch wurde schon gefragt: »{hint}«
Schreibe zuerst "vorantwort": die kurze Antwort auf diese erste Frage, zwei bis drei Sätze, nur aus den Quellen, höchstens 450 Zeichen.
Dann "frage": eine FOLGEFRAGE, wie sie im Gespräch fällt. Sie nennt die Sache NICHT noch einmal und ist nur mit der Frage davor verständlich (»Und was kostet das?«, »Wer zahlt das?«, »Wie wurde abgestimmt?«, »Ab wann gilt das?«, »Und wer hat das beantragt?«). Sie fragt nach etwas, das in der Vorantwort NICHT steht — hier: {kind}. Geben die Quellen das nicht her, frag nach etwas anderem Bestimmtem. Keine Sammelfrage (»Was wurde sonst noch beschlossen?«): Die Folgefrage hat genau eine Antwort.
Die Fakten beantworten die Folgefrage. Genau EIN Kernfakt (Gewicht 3).""",
    "irrtum": """Die Quellen gehören zu einem Vorgang. Schreibe eine Frage, die von EINER FALSCHEN ANNAHME ausgeht, wie sie jemand hat, der die Sache nur vom Hörensagen kennt — hier: {hint}. Geben die Quellen das nicht her, nimm eine andere falsche Annahme. Die Annahme muss nach den Quellen eindeutig falsch sein und plausibel klingen. Genau eine falsche Annahme; alles andere an der Frage stimmt, damit die Sache erkennbar bleibt. Auch die Variante geht von dieser Annahme aus.
Kernfakt (Gewicht 3): die Richtigstellung — was nach den Quellen wirklich gilt, als Aussage über die Sache (nicht »die Frage irrt«). Genau einer. Dazu ein bis drei Fakten mit Gewicht 2, die eine gute Antwort außerdem nennt.
Die ERSTE verbotene Behauptung ist die falsche Annahme der Frage als Aussagesatz.""",
}

HARD_PROMPT = """Du baust einen anspruchsvollen Prüffall für eine Auskunft über den Oldenburger Stadtrat. Unten stehen QUELLEN aus dem Ratsinformationssystem.

{aufgabe}

{stil}

Schreibe:
1. "frage": siehe oben. Sie muss ohne die Quellen verständlich und eindeutig sein{eindeutig}.
2. "variante": dieselbe Frage anders gestellt (anderer Einstieg, andere Wörter, gleiche Auskunft).
3. "pflicht": {anzahl} Fakten, die eine gute Antwort enthalten muss. Jeder Fakt ist ein vollständiger Satz, der für sich verständlich ist, mit Datum und Gremium, wo es darauf ankommt. Beträge und Daten genau so schreiben, wie sie in der Quelle stehen — nicht runden, nicht umrechnen.
   - "gewicht": 3 = Kernfakt (siehe oben; so wenige wie möglich, jeder einzelne entscheidet über Bestehen), 2 = wichtig. Keine Füllfakten: nichts zu Wirtschaftsprüfern, TOP-Nummern oder Antragsdatum, höchstens ein Fakt zum Abstimmungsergebnis.
   - "quelle": Nummer der Quelle, die den Fakt trägt.
   - "zitat": die Stelle dieser Quelle, die den Fakt trägt, WÖRTLICH kopiert, höchstens 200 Zeichen.
4. "verboten": 1 bis 2 Behauptungen, die nach den Quellen eindeutig FALSCH sind und die eine schlechte Antwort leicht aufstellen könnte (falsches Ergebnis, falsches Gremium, falscher Betrag, ein überholter Stand als aktueller). Als Aussagesatz.

Nur was in den Quellen steht. Nichts ergänzen, nichts schätzen, kein Wissen von außerhalb. Nenne keine Privatpersonen.
Taugen die Quellen nicht für eine solche Frage (reine Formalien, Texte ohne Aussage, kein Zusammenhang), antworte nur {{"brauchbar": false, "grund": "…"}}.

QUELLEN:
{quellen}

Antworte NUR als JSON:
{{"brauchbar": true, {vorantwort}"frage": "…", "variante": "…",
  "pflicht": [{{"gewicht": 3, "fakt": "…", "quelle": 1, "zitat": "…"}}],
  "verboten": [{{"behauptung": "…"}}]}}"""

CHECK_PROMPT = """Du prüfst einen Prüffall gegen seine QUELLEN. Sei streng: Was nicht in den Quellen steht, gilt nicht.

QUELLEN:
{quellen}

{gespraech}FRAGE: {frage}
VARIANTE: {variante}

PFLICHTFAKTEN:
{pflicht}

VERBOTENE BEHAUPTUNGEN:
{verboten}

Urteile:
- "eindeutig": Wer nur die Frage kennt, kann wissen, welcher Vorgang gemeint ist (Sache erkennbar, kein „diese Vorlage“). Alle Fragen gelten der Stadt Oldenburg; die Stadt muss nicht genannt sein.
- "variante_gleich": Die Variante fragt nach derselben Auskunft.
- "kern_passt": Die Fakten mit Gewicht 3 sind das, was eine gute Antwort auf GENAU diese Frage zuerst sagen muss — nicht ein Nebenaspekt, nach dem die Frage gar nicht fragt.
- "gestuetzt" je Fakt: JEDE Angabe des Fakts (Datum, Gremium, Betrag, Ergebnis, Stimmverhältnis) steht so in den Quellen.
- "sicher_falsch" je Behauptung: Sie widerspricht den Quellen eindeutig. Erwähnen die Quellen sie nur nicht: false.

Antworte NUR als JSON:
{{"eindeutig": true, "variante_gleich": true, "kern_passt": true, "grund": "nur wenn etwas false ist",
  "pflicht": {{"F1": {{"gestuetzt": true, "grund": ""}}}},
  "verboten": {{"X1": {{"sicher_falsch": true, "grund": ""}}}}}}"""


# ── Sampling ────────────────────────────────────────────────────────────────

def root_of(template_number: str) -> str | None:
    """``25/0313/2`` and ``25/0313`` are one matter."""
    m = re.match(r"\d{2}/\d{4}", template_number or "")
    return m.group(0) if m else None


def known_roots() -> set[str]:
    """Matters the hand-built set already asks about."""
    text = CORE.read_text(encoding="utf-8")
    if WIDE.exists():
        text += WIDE.read_text(encoding="utf-8")
    return set(re.findall(r"\b\d{2}/\d{4}\b", text))


def stations_of(db: Path, since: str) -> list[dict]:
    """Every decision since ``since`` as a station: what ``render`` shows."""
    conn = dbfehler.nur_lesen(db)
    conn.row_factory = None
    rows = conn.execute(
        """select d.id, s.session_date, s.committee, d.item_number, d.title, d.official_text,
                  d.outcome, d.vote, d.no_votes, d.abstentions, d.template_number,
                  d.policy_field, d.interest, d.raw_result, d.ksinr, d.position
           from council_decisions d join council_sessions s using(ksinr)
           where d.kind = 'decision' and s.session_date >= ?""", (since,)).fetchall()
    conn.close()
    keys = ("id", "session_date", "committee", "item_number", "title", "text", "outcome", "vote",
            "no_votes", "abstentions", "template_number", "policy_field", "interest",
            "raw_result", "ksinr", "position")
    out = []
    for row in rows:
        station = dict(zip(keys, row))
        station["session_date"] = str(station["session_date"])[:10]
        station["text"] = (station["text"] or "").strip()
        station["title"] = (station["title"] or "").strip()
        station["template_number"] = station["template_number"] or ""
        out.append(station)
    return out


def matters(db: Path) -> list[dict]:
    by_root: dict[str, list[dict]] = defaultdict(list)
    for station in stations_of(db, "2020-01-01"):
        root = root_of(station["template_number"])
        if root:
            by_root[root].append(station)

    out = []
    skip = known_roots()
    for root, stations in by_root.items():
        if root in skip:
            continue
        anchors = [s for s in stations
                   if s["session_date"] >= SINCE and s["outcome"] in ("accepted", "rejected")
                   and 250 <= len(s["text"]) <= 5000 and (s["interest"] or 0) >= MIN_INTEREST]
        if not anchors:
            continue
        anchor = max(anchors, key=lambda s: (s["committee"] == "Rat", s["interest"] or 0,
                                             s["session_date"]))
        if any(PRIVATE.search(f"{s['title']} {s['text']}") for s in stations):
            continue
        stations.sort(key=lambda s: (s["session_date"], s["id"]))
        rest = [s for s in stations if s is not anchor and s["text"]][-(MAX_SOURCES - 1):]
        chosen = sorted([anchor, *rest], key=lambda s: (s["session_date"], s["id"]))
        out.append({"root": root, "field": anchor["policy_field"] or "sonstiges",
                    "anchor": anchor["id"], "stations": chosen})
    return out


def known_ids() -> set[int]:
    """Decisions an existing case already rests on (``id=…`` in its evidence)."""
    text = CORE.read_text(encoding="utf-8")
    if WIDE.exists():
        text += WIDE.read_text(encoding="utf-8")
    return {int(x) for x in re.findall(r"\bid=(\d+)", text)}


def _head(title: str) -> str:
    """The title without its kind (``… - Beschluss``)."""
    return re.sub(r"\s+", " ", title.split(" - ")[0]).strip()


def _bundle(art: str, key: str, chosen: list[dict], hint: str = "") -> dict:
    chosen = sorted(chosen, key=lambda s: (s["session_date"], s["position"] or 0, s["id"]))
    lead = max(chosen, key=lambda s: s["interest"] or 0)
    return {"art": art, "root": f"{art}-{key}", "field": lead["policy_field"] or "sonstiges",
            "hint": hint, "stations": chosen}


def bundles(db: Path, art: str) -> list[dict]:
    """Source bundles for the hard shapes: decisions that belong together."""
    every = stations_of(db, SINCE)
    by_id = {s["id"]: s for s in every}
    core_roots = set(re.findall(r"\b\d{2}/\d{4}\b", CORE.read_text(encoding="utf-8")))
    used = known_ids()

    def clean(group: list[dict]) -> bool:
        return not any(PRIVATE.search(f"{s['title']} {s['text']}") for s in group)

    out: list[dict] = []
    if art == "stand":
        conn = dbfehler.nur_lesen(db)
        conn.row_factory = None
        rows = conn.execute(
            """select p.project_key, p.name, p.what, pd.decision_id
               from council_district_projects p
               join council_district_project_decisions pd on pd.project_id = p.id""").fetchall()
        conn.close()
        projects: dict[str, dict] = {}
        for key, name, what, decision_id in rows:
            project = projects.setdefault(key, {"name": name, "what": what or "", "ids": set()})
            project["ids"].add(decision_id)
        seen: set[frozenset[int]] = set()
        for key, project in sorted(projects.items()):
            group = [by_id[i] for i in project["ids"] if i in by_id and len(by_id[i]["text"]) >= 150]
            # The project's list can end at the committee: the council's vote
            # on the same template is the state that holds (Offizierskasino,
            # 19.12.2026 — the answer was right, the case was not).
            roots = {root_of(s["template_number"]) for s in group} - {None}
            group += [s for s in every if root_of(s["template_number"]) in roots
                      and s["id"] not in project["ids"] and len(s["text"]) >= 80]
            ids = frozenset(s["id"] for s in group)
            if (len({s["session_date"] for s in group}) < 2 or ids in seen or not clean(group)
                    or any(root_of(s["template_number"]) in core_roots for s in group)):
                continue
            seen.add(ids)
            group.sort(key=lambda s: s["session_date"])
            out.append(_bundle(art, re.sub(r"[^a-z0-9]+", "-", key.lower()).strip("-")[:40],
                               group[-6:], f"{project['name']}: {project['what']}"[:240]))
    elif art == "antrag":
        groups: dict[str, list[dict]] = defaultdict(list)
        for s in every:
            if MOTION.search(s["title"]):
                groups[_head(s["title"])].append(s)
        for group in groups.values():
            # The council's vote often drops the "(Fraktion … vom …)" from the
            # title; it is found by the template (parking permits, 11/2023).
            roots = {root_of(s["template_number"]) for s in group} - {None}
            seen = {s["id"] for s in group}
            group += [s for s in every if root_of(s["template_number"]) in roots
                      and s["id"] not in seen and len(s["text"]) >= 80]
            group.sort(key=lambda s: (s["session_date"], s["id"]))
            last = max(group, key=lambda s: (s["session_date"], s["committee"] == "Rat"))
            if (last["outcome"] not in ("accepted", "rejected")
                    or not any(len(s["text"]) >= 200 for s in group)
                    or max(s["interest"] or 0 for s in group) < 50 or not clean(group)
                    or any(s["id"] in used or root_of(s["template_number"]) in core_roots
                           for s in group)):
                continue
            out.append(_bundle(art, str(last["id"]), group[-6:]))
    elif art == "sitzung":
        sessions: dict[int, list[dict]] = defaultdict(list)
        for s in every:
            if (s["session_date"] >= "2024-01-01" and s["committee"] not in ("Rat", "Verwaltungsausschuss")
                    and s["outcome"] in ("accepted", "rejected") and len(s["text"]) >= 150
                    and (s["interest"] or 0) >= 45):
                sessions[s["ksinr"]].append(s)
        for ksinr, group in sessions.items():
            if 3 <= len(group) <= 9 and clean(group):
                top = sorted(group, key=lambda s: -(s["interest"] or 0))[:6]
                out.append(_bundle(art, str(ksinr), top,
                                   f"{top[0]['committee']}, {german_date(top[0]['session_date'])}"))
    elif art == "vergleich":
        year = re.compile(r"\b20\d\d(?:/(?:20)?\d\d)?\b")
        series: dict[str, dict[str, dict]] = defaultdict(dict)
        for s in every:
            head = _head(s["title"])
            found = year.search(head)
            if (found and s["outcome"] == "accepted"
                    and len(s["text"]) >= 120 and re.search(r"\d{3}", s["text"])):
                name = re.sub(r"\s+", " ", year.sub("", head)).strip()
                known = series[name].get(found.group(0))
                # The council's decision of a year wins; a committee's stands
                # in where the council's text carries no figure.
                council = s["committee"] == "Rat"
                held = bool(known) and known["committee"] == "Rat"
                if (not known or (council and not held)
                        or (council == held and known["session_date"] < s["session_date"])):
                    series[name][found.group(0)] = s
        for name, per_year in series.items():
            group = [per_year[y] for y in sorted(per_year)][-3:]
            if len(group) >= 2 and len(name) >= 15 and clean(group):
                out.append(_bundle(art, hashlib.sha256(name.encode()).hexdigest()[:8], group, name))
    elif art == "folge":
        for case in json.loads(WIDE.read_text(encoding="utf-8")):
            ids = [int(x) for x in re.findall(r"\d+", case["note"].split("Beschlüsse")[-1].split(".")[0])]
            group = [by_id[i] for i in ids if i in by_id]
            if case.get("art", "beschluss") == "beschluss" and len(case["pflicht"]) >= 4 and group:
                out.append(_bundle(art, case["id"].removeprefix("dok-"), group, case["question"]))
    elif art == "irrtum":
        for matter in matters(db):
            if not any(s["id"] in used for s in matter["stations"]):
                out.append(_bundle(art, matter["root"].replace("/", "-"), matter["stations"]))
    else:
        raise SystemExit(f"Unbekannte Art: {art}")
    return out


def sample(pool: list[dict], n: int, seed: int) -> list[dict]:
    """Round robin over the policy fields — finance alone would fill the set."""
    rng = random.Random(seed)
    by_field: dict[str, list[dict]] = defaultdict(list)
    for m in sorted(pool, key=lambda m: m["root"]):
        by_field[m["field"]].append(m)
    for items in by_field.values():
        rng.shuffle(items)
    picked: list[dict] = []
    fields = sorted(by_field)
    while len(picked) < n and any(by_field.values()):
        for field in fields:
            if by_field[field] and len(picked) < n:
                picked.append(by_field[field].pop())
    return picked


# ── Sources and checks ──────────────────────────────────────────────────────

def german_date(iso: str) -> str:
    y, m, d = iso.split("-")
    return f"{d}.{m}.{y}"


def render(station: dict, number: int) -> str:
    result = OUTCOME.get(station["outcome"], station["outcome"] or "unbekannt")
    how = [VOTE[station["vote"]]] if station["vote"] in VOTE else []
    if station["no_votes"]:
        how.append(f"Nein-Stimmen: {station['no_votes']}")
    if station["abstentions"]:
        how.append(f"Enthaltungen: {station['abstentions']}")
    # The wording of the protocol, where it is one ("- mehrheitlich bei einer
    # Enthaltung -"). Longer entries repeat the motion text.
    said = (station.get("raw_result") or "").strip(" -\n")
    protocol = f"\nErgebnis laut Protokoll: {said}" if 0 < len(said) <= 120 else ""
    return (f"QUELLE {number} — Beschluss id={station['id']}\n"
            f"Datum: {german_date(station['session_date'])} · Gremium: {station['committee']} · "
            f"TOP {station['item_number']}"
            + (f" · Vorlage {station['template_number']}" if station["template_number"] else "") + "\n"
            f"Ergebnis: {result}" + (f" ({', '.join(how)})" if how else "") + protocol + "\n"
            f"Titel: {station['title']}\n"
            f"Beschlusstext:\n{station['text'][:MAX_TEXT]}")


def norm(text: str) -> str:
    text = (text or "").replace("­", "").replace("\xa0", " ")
    text = re.sub(r"[„“”«»]", '"', text)
    text = re.sub(r"[–—]", "-", text)
    return re.sub(r"\s+", " ", text).strip()


NUMBER = re.compile(r"\d{1,2}\.\d{1,2}\.\d{4}|\d[\d.]*(?:,\d+)?")


def unsupported_figures(fact: str, pool: str) -> list[str]:
    """Dates and numbers of two or more digits that the sources do not carry."""
    missing = []
    for token in NUMBER.findall(norm(fact)):
        token = token.rstrip(".")
        if len(re.sub(r"\D", "", token)) < 2:
            continue
        variants = {token}
        date = re.fullmatch(r"(\d{1,2})\.(\d{1,2})\.(\d{4})", token)
        if date:
            d, m, y = date.groups()
            variants |= {f"{int(d):02d}.{int(m):02d}.{y}", f"{int(d)}.{int(m)}.{y}"}
        if not any(re.search(rf"(?<![\d.,]){re.escape(v)}(?![\d])", pool) for v in variants):
            missing.append(token)
    return missing


def parse_json(raw: str) -> dict:
    raw = raw.strip()
    start, end = raw.find("{"), raw.rfind("}")
    if start < 0 or end < 0:
        raise ValueError("kein JSON")
    return json.loads(raw[start:end + 1])


def check_draft(draft: dict, stations: list[dict]) -> tuple[list[dict], list[str]]:
    """Checks 1 and 2: the facts that keep their quote and their figures."""
    sources = [norm(render(s, i + 1)) for i, s in enumerate(stations)]
    pool = " ".join(sources)
    kept, dropped = [], []
    for fact in draft.get("pflicht") or []:
        index = fact.get("quelle")
        quote = norm(fact.get("zitat") or "")
        text = (fact.get("fakt") or "").strip()
        if not isinstance(index, int) or not 1 <= index <= len(stations):
            dropped.append(f"Quelle fehlt: {text[:60]}")
        elif len(quote) < 15 or quote not in sources[index - 1]:
            dropped.append(f"Zitat nicht in der Quelle: {text[:60]}")
        elif unsupported_figures(text, pool):
            dropped.append(f"Zahl nicht in den Quellen {unsupported_figures(text, pool)}: {text[:60]}")
        elif fact.get("gewicht") not in (1, 2, 3):
            dropped.append(f"Gewicht fehlt: {text[:60]}")
        else:
            kept.append({"gewicht": fact["gewicht"], "fakt": text, "quelle": index,
                         "zitat": fact["zitat"].strip()})
    return kept, dropped


def build(matter: dict, draft_model: str, check_model: str, draft: dict | None = None) -> dict:
    """One matter → one checked case, or the reason it is none.

    ``draft`` is a draft of an earlier run whose second reading failed (the
    quota of the checking model ran out): it is read again, not written again."""
    stations = matter["stations"]
    art = matter.get("art", "beschluss")
    quellen = "\n\n".join(render(s, i + 1) for i, s in enumerate(stations))
    record: dict = {"root": matter["root"], "field": matter["field"]}
    if art == "beschluss":
        prompt = DRAFT_PROMPT.format(quellen=quellen)
    else:
        prompt = HARD_PROMPT.format(
            aufgabe=TASK[art].format(hint=drawn(WRONG, matter["root"], "irrtum") if art == "irrtum"
                                     else matter.get("hint", ""),
                                     kind=drawn(FOLLOW, matter["root"], "folge")), quellen=quellen,
            stil="" if art == "folge" else STYLE.format(schreibweise=drawn(WRITING, matter["root"])),
            eindeutig=" — zusammen mit der ersten Frage" if art == "folge" else "",
            anzahl="2 bis 4" if art == "irrtum" else "3 bis 6",
            vorantwort='"vorantwort": "…", ' if art == "folge" else "")
    try:
        draft = draft or parse_json(abo_richter.ask(prompt, draft_model))
    except (abo_richter.AboFehler, ValueError) as exc:
        return {**record, "verworfen": f"Entwurf: {str(exc)[:160]}"}
    if not draft.get("brauchbar", True):
        return {**record, "verworfen": f"unbrauchbar: {draft.get('grund', '')[:160]}"}
    facts, dropped = check_draft(draft, stations)
    claims = [c["behauptung"].strip() for c in draft.get("verboten") or [] if c.get("behauptung")]
    record.update(entwurf=draft, gestrichen=dropped)
    if len(facts) < 2 or not claims or not draft.get("frage"):
        return {**record, "verworfen": "nach Zitat- und Zahlenprüfung zu wenig übrig"}
    gespraech = ""
    if art == "folge":
        before = (draft.get("vorantwort") or "").strip()
        pool = " ".join(norm(render(s, i + 1)) for i, s in enumerate(stations))
        if not 40 <= len(before) <= 600 or unsupported_figures(before, pool):
            return {**record, "verworfen": "Vorantwort fehlt, ist zu lang oder trägt eine fremde Zahl"}
        gespraech = (f"GESPRÄCH DAVOR (die FRAGE unten ist eine Folgefrage; beurteile „eindeutig“ "
                     f"zusammen mit diesem Gespräch):\nFrage: {matter['hint']}\nAntwort: {before}\n\n")
    if art == "irrtum":
        gespraech = ("HINWEIS: Die FRAGE geht absichtlich von einer falschen Annahme aus; X1 ist "
                     "diese Annahme. „eindeutig“ heißt hier: Die Sache ist trotz der falschen "
                     "Annahme erkennbar. „kern_passt“: Der Fakt mit Gewicht 3 stellt genau diese "
                     "Annahme richtig.\n\n")

    for i, fact in enumerate(facts, 1):
        fact["id"] = f"F{i}"
    try:
        verdict = parse_json(abo_richter.ask(CHECK_PROMPT.format(
            quellen=quellen, gespraech=gespraech, frage=draft["frage"],
            variante=draft.get("variante") or "—",
            pflicht="\n".join(f"{f['id']}: {f['fakt']}" for f in facts),
            verboten="\n".join(f"X{i}: {c}" for i, c in enumerate(claims, 1))), check_model))
    except (abo_richter.AboFehler, ValueError) as exc:
        return {**record, "verworfen": f"Prüfung: {str(exc)[:160]}"}
    record["pruefung"] = verdict
    if not verdict.get("eindeutig"):
        return {**record, "verworfen": f"Frage nicht eindeutig: {verdict.get('grund', '')[:160]}"}
    if not verdict.get("kern_passt", True):
        return {**record, "verworfen": f"Kernfakt passt nicht zur Frage: {verdict.get('grund', '')[:160]}"}
    if art == "irrtum" and not (verdict.get("verboten", {}).get("X1") or {}).get("sicher_falsch"):
        return {**record, "verworfen": "die Annahme der Frage ist nach den Quellen nicht eindeutig falsch"}
    facts = [f for f in facts if (verdict.get("pflicht", {}).get(f["id"]) or {}).get("gestuetzt")]
    claims = [c for i, c in enumerate(claims, 1)
              if (verdict.get("verboten", {}).get(f"X{i}") or {}).get("sicher_falsch")]
    least = {"beschluss": 2, "irrtum": 2, "folge": 1}.get(art, 3)
    if len(facts) < least or not any(f["gewicht"] == 3 for f in facts) or not claims:
        return {**record, "verworfen": "nach der zweiten Prüfung zu wenig übrig"}
    if art in ("stand", "vergleich") and len({f["quelle"] for f in facts}) < 2:
        return {**record, "verworfen": "alle Fakten aus einer Quelle — kein Verlauf, kein Vergleich"}
    limit_core(facts, art)
    return {**record, "fall": case_of(matter, draft, facts, claims,
                                      bool(verdict.get("variante_gleich")),
                                      draft_model, check_model)}


def limit_core(facts: list[dict], art: str) -> None:
    """Every core fact alone fails a case, so a hard case keeps few of them.

    The sources are in order of date. A course of events keeps what holds
    after the latest decision (a second core fact for the earliest step made
    a committee's first vote decide the pilot cases), a motion its last word
    and one more, a comparison one per year, a meeting two, a follow-up and a
    false premise one."""
    core = [f for f in facts if f["gewicht"] == 3]
    if art == "beschluss" or not core:
        return
    if art == "vergleich":
        keep = list({f["quelle"]: f for f in reversed(core)}.values())
    elif art == "stand":
        latest = max(f["quelle"] for f in core)
        keep = [next(f for f in core if f["quelle"] == latest)]
    elif art == "antrag":
        last = max(core, key=lambda f: f["quelle"])
        keep = [last, next((f for f in core if f is not last), last)]
    else:
        keep = core[:1 if art in ("folge", "irrtum") else 2]
    for fact in core:
        if not any(fact is k for k in keep):
            fact["gewicht"] = 2


def case_of(matter: dict, draft: dict, facts: list[dict], claims: list[str],
            keep_variant: bool, draft_model: str, check_model: str) -> dict:
    stations = matter["stations"]
    art = matter.get("art", "beschluss")
    case_id = ("dok-" if art == "beschluss" else "") + matter["root"].replace("/", "-")
    pflicht, cited = [], defaultdict(list)
    for i, fact in enumerate(facts, 1):
        s = stations[fact["quelle"] - 1]
        cited[fact["quelle"]].append(f"F{i}")
        pflicht.append({"id": f"F{i}", "gewicht": fact["gewicht"], "fakt": fact["fakt"],
                        "beleg": f"{s['committee']} {german_date(s['session_date'])} TOP "
                                 f"{s['item_number']} (id={s['id']})"
                                 + (f", Vorlage {s['template_number']}" if s["template_number"] else ""),
                        "zitat": fact["zitat"]})
    material = []
    for n, (index, ids) in enumerate(sorted(cited.items()), 1):
        s = stations[index - 1]
        material.append({"id": f"M{n}", "fuer": ids, "art": "beschluss",
                         "session_date": s["session_date"], "committee": s["committee"],
                         "titel_enthaelt": s["title"].strip()[:60]})
    case = {
        "id": case_id,
        "herkunft": "dokument",
        "wege": ["ask"],
        "note": ("Aus Dokumenten entworfen (eval/build_gold_breit.py): "
                 + (f"Vorgang {matter['root']}" if art == "beschluss" else f"Art {art}") + ", "
                 f"Beschlüsse {', '.join(str(s['id']) for s in stations)}. Entwurf {draft_model}; "
                 f"Zitate und Zahlen maschinell gegen die Quelle geprüft, Fakten von "
                 f"{check_model} bestätigt."),
        "stand": "2026-12-19 (lokaler Abzug von Prod)",
        "question": draft["frage"].strip(),
        "varianten": [draft["variante"].strip()] if keep_variant and draft.get("variante") else [],
        "pflicht": pflicht,
        "verboten": [{"id": f"X{i}", "behauptung": c} for i, c in enumerate(claims, 1)],
        "material": material,
    }
    if art != "beschluss":
        case["art"] = art
    if art == "folge":
        case["verlauf"] = [{"question": matter["hint"][:300],
                            "answer": draft["vorantwort"].strip()[:600]}]
    if int(hashlib.sha256(case_id.encode()).hexdigest(), 16) % 3 == 0:
        case["teil"] = "holdout"
    return passing_rule(case)


def passing_rule(case: dict) -> dict:
    """A drafted case passes on its core fact, not on the share of details.

    The drafts list what the decision text holds — the sum that covers an
    extra payment, the paragraph it rests on. A short answer that names the
    decision and leaves those out is a good answer. So every wide case counts
    as a point question (``punktfrage``, the rule of 18.10.2026): passed when
    the core facts are there and nothing forbidden is claimed. Coverage stays
    the graded measure next to it."""
    core = ", ".join(p["id"] for p in case["pflicht"] if p["gewicht"] == 3)
    total = sum(p["gewicht"] for p in case["pflicht"])
    # The hard shapes too. They started on the full rule (60 % and the core
    # facts: a course of events is not answered by one sentence), and the
    # first baseline failed seven good answers with it — they told what became
    # of a motion or a project and left out the wording of the decision
    # (19.12.2026). What makes a hard case hard is in its core facts.
    case["punktfrage"] = True
    case["bewertung"] = (f"Abdeckung = Summe der Gewichte erfüllter Pflichtfakten / Gesamtgewicht "
                         f"({total}). Jede verbotene Behauptung ist ein harter Fehler. Bestanden "
                         f"(Punktregel): {core} erfüllt, keine verbotene Behauptung.")
    return case


# ── Commands ────────────────────────────────────────────────────────────────

def cmd_ziehen(args: argparse.Namespace) -> int:
    WORK.mkdir(parents=True, exist_ok=True)
    pool = matters(args.db) if args.art == "beschluss" else bundles(args.db, args.art)
    done = {p.stem for p in (WORK / "entwurf").glob("*.json")}
    pool = [m for m in pool if _name(m) not in done]
    picked = sample(pool, args.n, args.saat)
    _candidates(args.art).write_text(json.dumps(picked, ensure_ascii=False, indent=1),
                                     encoding="utf-8")
    fields = defaultdict(int)
    for m in picked:
        fields[m["field"]] += 1
    print(f"{len(pool)} Vorgänge kommen in Frage, {len(picked)} gezogen: "
          + ", ".join(f"{k} {v}" for k, v in sorted(fields.items())))
    return 0


def _candidates(art: str) -> Path:
    return WORK / ("kandidaten.json" if art == "beschluss" else f"kandidaten-{art}.json")


def _name(matter: dict) -> str:
    return matter["root"].replace("/", "-")


def _records() -> list[dict]:
    return [json.loads(p.read_text(encoding="utf-8")) for p in sorted((WORK / "entwurf").glob("*.json"))]


def cmd_entwerfen(args: argparse.Namespace) -> int:
    picked = json.loads(_candidates(args.art).read_text(encoding="utf-8"))
    target = WORK / "entwurf"
    target.mkdir(parents=True, exist_ok=True)
    todo = [m for m in picked if not (target / (_name(m) + ".json")).exists()]
    print(f"{len(picked) - len(todo)} schon entworfen, {len(todo)} offen.", flush=True)

    def one(matter: dict) -> dict:
        waiting = target / (_name(matter) + ".offen")
        earlier = json.loads(waiting.read_text(encoding="utf-8")) if waiting.exists() else None
        record = build(matter, args.entwurf, args.pruefung, earlier)
        # A call that failed (quota, timeout, no JSON) is not a verdict on the
        # matter: leave no case file, so the next run tries it again — and keep
        # a draft whose second reading failed, so only the reading is repeated.
        failed = record.get("verworfen", "")
        if failed.startswith("Prüfung:"):
            waiting.write_text(json.dumps(record["entwurf"], ensure_ascii=False), encoding="utf-8")
        elif not failed.startswith("Entwurf:"):
            waiting.unlink(missing_ok=True)
            (target / (_name(matter) + ".json")).write_text(
                json.dumps(record, ensure_ascii=False, indent=1), encoding="utf-8")
        print(f"  {matter['root']}: " + ("Fall" if "fall" in record else record["verworfen"]),
              flush=True)
        return record

    with ThreadPoolExecutor(max_workers=args.parallel) as pool:
        list(pool.map(one, todo))
    records = _records()
    cases = [r for r in records if "fall" in r]
    print(f"{len(cases)} Fälle aus {len(records)} Vorgängen; gestrichene Fakten: "
          f"{sum(len(r.get('gestrichen') or []) for r in records)}.")
    print(abo_richter.quota())
    return 0


def cmd_zeigen(args: argparse.Namespace) -> int:
    for record in _records():
        if args.art and not record["root"].startswith(args.art + "-"):
            continue
        if "fall" not in record:
            print(f"\n— {record['root']} verworfen: {record['verworfen']}")
            continue
        case = record["fall"]
        print(f"\n=== {case['id']} [{record['field']}] {'holdout' if case.get('teil') else ''}")
        for turn in case.get("verlauf") or []:
            print(f"  davor: {turn['question']}\n         → {turn['answer']}")
        print(f"  F: {case['question']}")
        for v in case["varianten"]:
            print(f"  V: {v}")
        for p in case["pflicht"]:
            print(f"  {p['id']} ({p['gewicht']}) {p['fakt']}\n       «{p['zitat']}» — {p['beleg']}")
        for x in case["verboten"]:
            print(f"  {x['id']} ✗ {x['behauptung']}")
        for line in record.get("gestrichen") or []:
            print(f"  gestrichen: {line}")
    return 0


def cmd_schreiben(args: argparse.Namespace) -> int:
    without = {x.strip() for x in (args.ohne or "").split(",") if x.strip()}
    existing = json.loads(WIDE.read_text(encoding="utf-8")) if WIDE.exists() else []
    known = {c["id"] for c in existing}
    new = [passing_rule(r["fall"]) for r in _records()
           if "fall" in r and r["fall"]["id"] not in known and r["fall"]["id"] not in without]
    # The last gate before the public repo: a draft from before the filter in
    # ``matters`` still lies in the work folder and would come back here.
    private = [c["id"] for c in new if PRIVATE.search(json.dumps(c, ensure_ascii=False))]
    if private:
        print(f"Nicht übernommen (Vermächtnis, Spende, Nachruf — Privatpersonen): {', '.join(private)}")
        new = [c for c in new if c["id"] not in private]
    WIDE.write_text(json.dumps(existing + new, ensure_ascii=False, indent=1) + "\n", encoding="utf-8")
    cases = existing + new
    print(f"{len(new)} neu, {len(cases)} im breiten Satz, davon "
          f"{sum(1 for c in cases if c.get('teil') == 'holdout')} im Holdout → {WIDE}")
    return 0


def main() -> int:
    parser = argparse.ArgumentParser(description=(__doc__ or "").splitlines()[0])
    sub = parser.add_subparsers(dest="befehl", required=True)
    ziehen = sub.add_parser("ziehen", help="Vorgänge ziehen")
    ziehen.add_argument("--n", type=int, default=60)
    ziehen.add_argument("--saat", type=int, default=1)
    ziehen.add_argument("--db", type=Path, default=DB)
    ziehen.add_argument("--art", choices=ARTEN, default="beschluss")
    ziehen.set_defaults(fn=cmd_ziehen)
    entwerfen = sub.add_parser("entwerfen", help="entwerfen und prüfen (setzt fort)")
    entwerfen.add_argument("--entwurf", default=DRAFT_MODEL)
    entwerfen.add_argument("--pruefung", default=CHECK_MODEL)
    entwerfen.add_argument("--parallel", type=int, default=3)
    entwerfen.add_argument("--art", choices=ARTEN, default="beschluss")
    entwerfen.set_defaults(fn=cmd_entwerfen)
    zeigen = sub.add_parser("zeigen", help="Entwürfe zum Lesen ausgeben")
    zeigen.add_argument("--art", choices=ARTEN[1:], help="nur diese Art")
    zeigen.set_defaults(fn=cmd_zeigen)
    schreiben = sub.add_parser("schreiben", help="geprüfte Fälle in den breiten Satz")
    schreiben.add_argument("--ohne", help="diese ids nicht übernehmen (Komma)")
    schreiben.set_defaults(fn=cmd_schreiben)
    args = parser.parse_args()
    return args.fn(args)


if __name__ == "__main__":
    raise SystemExit(main())
