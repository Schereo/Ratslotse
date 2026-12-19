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

What these cases are not: questions real people asked. They come from one
matter each and ask for what the documents say, so they are easier than the
questions the core set collected from production. They measure whether the
search finds the right matter across many topics and whether the answer
carries its decision — the width the core set lacks.

    python eval/build_gold_breit.py ziehen --n 60          # sample the matters
    python eval/build_gold_breit.py entwerfen               # draft and check (resumes)
    python eval/build_gold_breit.py zeigen                  # read them by hand
    python eval/build_gold_breit.py schreiben [--ohne id,id]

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

CHECK_PROMPT = """Du prüfst einen Prüffall gegen seine QUELLEN. Sei streng: Was nicht in den Quellen steht, gilt nicht.

QUELLEN:
{quellen}

FRAGE: {frage}
VARIANTE: {variante}

PFLICHTFAKTEN:
{pflicht}

VERBOTENE BEHAUPTUNGEN:
{verboten}

Urteile:
- "eindeutig": Wer nur die Frage kennt, kann wissen, welcher Vorgang gemeint ist (Sache erkennbar, kein „diese Vorlage“). Alle Fragen gelten der Stadt Oldenburg; die Stadt muss nicht genannt sein.
- "variante_gleich": Die Variante fragt nach derselben Auskunft.
- "gestuetzt" je Fakt: JEDE Angabe des Fakts (Datum, Gremium, Betrag, Ergebnis, Stimmverhältnis) steht so in den Quellen.
- "sicher_falsch" je Behauptung: Sie widerspricht den Quellen eindeutig. Erwähnen die Quellen sie nur nicht: false.

Antworte NUR als JSON:
{{"eindeutig": true, "variante_gleich": true, "grund": "nur wenn etwas false ist",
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


def matters(db: Path) -> list[dict]:
    conn = dbfehler.nur_lesen(db)
    conn.row_factory = None
    rows = conn.execute(
        """select d.id, s.session_date, s.committee, d.item_number, d.title, d.official_text,
                  d.outcome, d.vote, d.no_votes, d.abstentions, d.template_number,
                  d.policy_field, d.interest, d.raw_result
           from council_decisions d join council_sessions s using(ksinr)
           where d.kind = 'decision' and coalesce(d.template_number, '') != ''
             and s.session_date >= '2020-01-01'""").fetchall()
    conn.close()
    keys = ("id", "session_date", "committee", "item_number", "title", "text", "outcome", "vote",
            "no_votes", "abstentions", "template_number", "policy_field", "interest",
            "raw_result")
    by_root: dict[str, list[dict]] = defaultdict(list)
    for row in rows:
        station = dict(zip(keys, row))
        root = root_of(station["template_number"])
        if root:
            station["session_date"] = str(station["session_date"])[:10]
            station["text"] = (station["text"] or "").strip()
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
            f"TOP {station['item_number']} · Vorlage {station['template_number']}\n"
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


def build(matter: dict, draft_model: str, check_model: str) -> dict:
    """One matter → one checked case, or the reason it is none."""
    stations = matter["stations"]
    quellen = "\n\n".join(render(s, i + 1) for i, s in enumerate(stations))
    record: dict = {"root": matter["root"], "field": matter["field"]}
    try:
        draft = parse_json(abo_richter.ask(DRAFT_PROMPT.format(quellen=quellen), draft_model))
    except (abo_richter.AboFehler, ValueError) as exc:
        return {**record, "verworfen": f"Entwurf: {str(exc)[:160]}"}
    if not draft.get("brauchbar", True):
        return {**record, "verworfen": f"unbrauchbar: {draft.get('grund', '')[:160]}"}
    facts, dropped = check_draft(draft, stations)
    claims = [c["behauptung"].strip() for c in draft.get("verboten") or [] if c.get("behauptung")]
    record.update(entwurf=draft, gestrichen=dropped)
    if len(facts) < 2 or not claims or not draft.get("frage"):
        return {**record, "verworfen": "nach Zitat- und Zahlenprüfung zu wenig übrig"}

    for i, fact in enumerate(facts, 1):
        fact["id"] = f"F{i}"
    try:
        verdict = parse_json(abo_richter.ask(CHECK_PROMPT.format(
            quellen=quellen, frage=draft["frage"], variante=draft.get("variante") or "—",
            pflicht="\n".join(f"{f['id']}: {f['fakt']}" for f in facts),
            verboten="\n".join(f"X{i}: {c}" for i, c in enumerate(claims, 1))), check_model))
    except (abo_richter.AboFehler, ValueError) as exc:
        return {**record, "verworfen": f"Prüfung: {str(exc)[:160]}"}
    record["pruefung"] = verdict
    if not verdict.get("eindeutig"):
        return {**record, "verworfen": f"Frage nicht eindeutig: {verdict.get('grund', '')[:160]}"}
    facts = [f for f in facts if (verdict.get("pflicht", {}).get(f["id"]) or {}).get("gestuetzt")]
    claims = [c for i, c in enumerate(claims, 1)
              if (verdict.get("verboten", {}).get(f"X{i}") or {}).get("sicher_falsch")]
    if len(facts) < 2 or not any(f["gewicht"] == 3 for f in facts) or not claims:
        return {**record, "verworfen": "nach der zweiten Prüfung zu wenig übrig"}
    return {**record, "fall": case_of(matter, draft, facts, claims,
                                      bool(verdict.get("variante_gleich")),
                                      draft_model, check_model)}


def case_of(matter: dict, draft: dict, facts: list[dict], claims: list[str],
            keep_variant: bool, draft_model: str, check_model: str) -> dict:
    stations = matter["stations"]
    case_id = "dok-" + matter["root"].replace("/", "-")
    pflicht, cited = [], defaultdict(list)
    for i, fact in enumerate(facts, 1):
        s = stations[fact["quelle"] - 1]
        cited[fact["quelle"]].append(f"F{i}")
        pflicht.append({"id": f"F{i}", "gewicht": fact["gewicht"], "fakt": fact["fakt"],
                        "beleg": f"{s['committee']} {german_date(s['session_date'])} TOP "
                                 f"{s['item_number']} (id={s['id']}), Vorlage {s['template_number']}",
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
        "note": (f"Aus Dokumenten entworfen (eval/build_gold_breit.py): Vorgang {matter['root']}, "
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
    case["punktfrage"] = True
    case["bewertung"] = (f"Abdeckung = Summe der Gewichte erfüllter Pflichtfakten / Gesamtgewicht "
                         f"({total}). Jede verbotene Behauptung ist ein harter Fehler. Bestanden "
                         f"(Punktregel): {core} erfüllt, keine verbotene Behauptung.")
    return case


# ── Commands ────────────────────────────────────────────────────────────────

def cmd_ziehen(args: argparse.Namespace) -> int:
    WORK.mkdir(parents=True, exist_ok=True)
    pool = matters(args.db)
    picked = sample(pool, args.n, args.saat)
    (WORK / "kandidaten.json").write_text(json.dumps(picked, ensure_ascii=False, indent=1),
                                          encoding="utf-8")
    fields = defaultdict(int)
    for m in picked:
        fields[m["field"]] += 1
    print(f"{len(pool)} Vorgänge kommen in Frage, {len(picked)} gezogen: "
          + ", ".join(f"{k} {v}" for k, v in sorted(fields.items())))
    return 0


def _records() -> list[dict]:
    return [json.loads(p.read_text(encoding="utf-8")) for p in sorted((WORK / "entwurf").glob("*.json"))]


def cmd_entwerfen(args: argparse.Namespace) -> int:
    picked = json.loads((WORK / "kandidaten.json").read_text(encoding="utf-8"))
    target = WORK / "entwurf"
    target.mkdir(parents=True, exist_ok=True)
    todo = [m for m in picked if not (target / (m["root"].replace("/", "-") + ".json")).exists()]
    print(f"{len(picked) - len(todo)} schon entworfen, {len(todo)} offen.", flush=True)

    def one(matter: dict) -> dict:
        record = build(matter, args.entwurf, args.pruefung)
        # A call that failed (quota, timeout, no JSON) is not a verdict on the
        # matter: leave no file, so the next run tries it again.
        if not record.get("verworfen", "").startswith(("Entwurf:", "Prüfung:")):
            (target / (matter["root"].replace("/", "-") + ".json")).write_text(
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


def cmd_zeigen(_args: argparse.Namespace) -> int:
    for record in _records():
        if "fall" not in record:
            print(f"\n— {record['root']} verworfen: {record['verworfen']}")
            continue
        case = record["fall"]
        print(f"\n=== {case['id']} [{record['field']}] {'holdout' if case.get('teil') else ''}")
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
    ziehen.set_defaults(fn=cmd_ziehen)
    entwerfen = sub.add_parser("entwerfen", help="entwerfen und prüfen (setzt fort)")
    entwerfen.add_argument("--entwurf", default=DRAFT_MODEL)
    entwerfen.add_argument("--pruefung", default=CHECK_MODEL)
    entwerfen.add_argument("--parallel", type=int, default=3)
    entwerfen.set_defaults(fn=cmd_entwerfen)
    sub.add_parser("zeigen", help="Entwürfe zum Lesen ausgeben").set_defaults(fn=cmd_zeigen)
    schreiben = sub.add_parser("schreiben", help="geprüfte Fälle in den breiten Satz")
    schreiben.add_argument("--ohne", help="diese ids nicht übernehmen (Komma)")
    schreiben.set_defaults(fn=cmd_schreiben)
    args = parser.parse_args()
    return args.fn(args)


if __name__ == "__main__":
    raise SystemExit(main())
