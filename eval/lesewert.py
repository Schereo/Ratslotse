#!/usr/bin/env python3
"""Reading-value judge ("Lesewert"): how well an answer reads, not how much it lists.

The gold runs count required facts (``scripts/eval_deep_gold.py``). That number
rewards length: on the 23 report pairs of ``plus-basis`` (06.12.2026) coverage
picked the same report as a reader in 8 of 15 decided pairs — a coin toss —
while the reader preferred the shorter one in 14 of 18. Coverage stays a
diagnosis for the search. What an answer is worth to read is measured here.

**The judge observes, the code grades.** A first version asked the model for
grades 1–5 and got "3" for almost every text. Now the model only records what
it sees (does the first paragraph answer, which sections are padding, which
sentences hedge, is the core in a fitting element), and :func:`grade` turns
that into five grades. Every dial sits in that one function.

Five criteria, each 1–5:

- ``answer_first`` — the first paragraph answers the question.
- ``selection`` — every section serves the question.
- ``clarity`` — says what is, instead of hedging.
- ``length`` — as short as the question allows (:data:`WORD_BUDGET`).
- ``form`` — structure, emphasis and the fitting element for each kind of
  content: table, timeline, list, highlighted figure (Tim, 18.12.2026: "the
  structure of a ChatGPT answer").

``reading_value`` is their mean on 0–1. It says nothing about whether the
facts are right — core facts and violations stay gates from the fact judge.

Usage::

    python eval/lesewert.py eichen                      # judge against the hand ratings
    python eval/lesewert.py eichen --teil holdout       # only the half no dial was tuned on
    python eval/lesewert.py nachwerten eval/results/deep_gold/plus-basis-b1.json

``eichen`` writes its raw result to ``eval/results/lesewert/`` and a run card
(``kern/benchmarks.py``, benchmark ``lesewert-eichung``). Cost: about 0.25 ct
per text with Claude Haiku 5.5, so roughly 12 ct for the 46 texts.
"""
from __future__ import annotations

import argparse
import hashlib
import json
import math
import sys
import time
from concurrent.futures import ThreadPoolExecutor
from datetime import datetime
from pathlib import Path
from typing import Any

from dotenv import load_dotenv

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))
load_dotenv(ROOT / ".env")

from eval import kostenbremse  # noqa: E402
from kern import benchmarks as bm  # noqa: E402
from kern import llm  # noqa: E402

RESULTS = ROOT / "eval" / "results" / "lesewert"
HAND_RATINGS = ROOT / "eval" / "hand_ratings" / "plus-basis.json"
BENCHMARK = "lesewert-eichung"
#: Not the model family that wrote the texts (GPT-6 Luna, GPT-6.2 Sol). Opus
#: costs forty times as much; Haiku reached the agreement in the module header.
JUDGE_MODEL = "anthropic/claude-haiku-5.5"

CRITERIA = ("answer_first", "selection", "clarity", "length", "form")
#: What the judge has to return. An answer without one of these is asked for
#: again — an empty list would otherwise read as "no padding, no hedging".
OBSERVED = ("antwort_zuerst", "abschnitte", "absicherungen", "form")
#: Words a report may take before ``length`` drops, by kind of question.
#: Tim, 03.12.2026: the 314-word report read better than the 505-word one.
WORD_BUDGET = {"punkt": 150, "stand": 300}

#: How the web shows a building block — the judge reads the Markdown version
#: and would otherwise take a rendered card for a bare line of text.
BLOCK_NAMES = {
    "answer": "Antwort-Kasten", "timeline": "Zeitleiste", "figures": "Kennzahlen-Kacheln",
    "table": "Tabelle", "positions": "Positionskarten", "procedure": "Verfahrensstand-Karte",
    "vote": "Abstimmungs-Karte", "next_steps": "Nächste Schritte", "gap": "Lücken-Hinweis",
    "text": "Fließtext", "debate": "Debatte",
}

PROMPT = """Du liest eine Antwort eines Ratsinformations-Dienstes so, wie eine Bürgerin sie liest, und hältst fest, was du siehst. Du vergibst KEINE Noten — die rechnet ein Programm aus deinen Beobachtungen. Ob die Fakten stimmen, prüft jemand anderes. Vollständigkeit ist kein Maßstab.

FRAGE: {frage}

DARSTELLUNG: {darstellung}

ANTWORT:
<<<
{text}
>>>

Halte fünf Dinge fest:

1. fragetyp
   "punkt" = Die Frage will eine einzelne Angabe: Wann? Wie hoch? Hat …? Was wurde aus dem Antrag …? Was hat … beschlossen?
   "stand" = Die Frage will einen Stand, einen Verlauf, mehrere Positionen oder Gründe.

2. antwort_zuerst — nur der erste Absatz zählt.
   "konkret" = Wer nur ihn liest, kennt die Antwort: Datum, Zahl, Ja/Nein oder der Stand in klaren Worten.
   "teilweise" = Er antwortet nur zum Teil oder vage („ist in Prüfung“, „nimmt Gestalt an“), oder er antwortet und schiebt im selben Absatz Vorbehalte nach.
   "ausweichend" = Er beginnt mit Vorbehalten oder Hintergrund oder sagt vor allem, was die Unterlagen nicht hergeben.

3. abschnitte — jeder Abschnitt der Antwort (der erste Absatz ist der erste Abschnitt, danach jede Zwischenüberschrift), mit seinem Beitrag:
   "antwort" = beantwortet die Frage.
   "kontext" = macht die Antwort verständlich: Vorgeschichte, Vergleichsjahre, wer was entschieden hat, wie es weitergeht. Das ist erwünscht.
   "beiwerk" = braucht die Leserin für diese Frage nicht: ein Nebenschauplatz; Pressemitteilungen, die die Frage nicht betreffen; belanglose Zusagen („sagte zu, die Einwohnerfrage schriftlich zu beantworten“); eine Wiederholung von schon Gesagtem; ein Block, der fast gleich schon dasteht; ein Abschnitt, der nur aufzählt, was fehlt; eine Schlusszusammenfassung.

4. absicherungen — jeder Satz, der sich absichert, statt etwas über die Sache zu sagen, als kurzes wörtliches Zitat (die ersten sechs bis zehn Wörter). Dazu zählen: „Die Unterlagen belegen weder … noch …“, „Das ist kein Nachweis dafür, dass …“, „… geht aus den vorliegenden Unterlagen nicht hervor“, „… ist nicht dokumentiert“, „Seit dem … hat der Rat getagt, aber …“, Sätze über das eigene Material und Leerformeln ohne Aussage. Ein einzelner klarer Satz dazu, was offen ist, zählt mit — er ist nur einmal erlaubt.

5. form — Maßstab ist eine gut gebaute Chat-Antwort: gegliedert, mit Hervorhebungen, und für jede Art von Inhalt das passende Element.
   kernaussage_oben: true, wenn die Antwort oben für sich steht — als kurzer eigener Absatz von höchstens drei Sätzen oder als Antwort-Kasten — und nicht in einem langen Absatz steckt.
   hauptinhalt: Woraus besteht der Kern der Antwort auf DIESE Frage? Genau eine Art: "einzelangabe" (ein Datum, ein Betrag, ein Ja/Nein), "zahlenreihe" (mehrere Zahlen über Jahre oder im Vergleich), "ablauf" (mehrere datierte Schritte), "positionen" (wer wie steht), "aufzaehlung" (mehrere gleichartige Punkte, etwa Beschlüsse einer Sitzung oder Gründe).
   hauptinhalt_element: In welchem Element steht dieser Kern? Zum Beispiel "Tabelle", "datierte Liste", "Liste", "hervorgehobene Zahl", "eigener kurzer Satz", "Fließtext".
   hauptinhalt_passt: true nur, wenn das Element zur Art passt — Tabelle für eine Zahlenreihe; Zeitleiste oder datierte Liste für einen Ablauf; Liste oder Karten mit einem Punkt je Partei oder Person für Positionen; Liste für eine Aufzählung; für eine Einzelangabe ein eigener kurzer Satz ganz oben oder eine hervorgehobene Zahl. Steht der Kern in Absätzen, in Listenpunkten aus mehreren Sätzen oder verteilt über mehrere Abschnitte: false. Nebensächliche Zahlen oder Daten im Text zählen hier nicht.
   textbloecke: Anzahl der Absätze oder Listenpunkte mit mehr als drei Sätzen.
   leere_form: Anzahl der Stellen mit Form ohne Inhalt: ein Block, der fast gleich schon dasteht; ein Abschnitt aus einem einzigen kurzen Satz; eine Liste mit einem Punkt; mehrere Zeilen ohne Aussage („kein Ergebnis verzeichnet“, „steht aus“); ganze Sätze in Fettdruck.

Antworte NUR als JSON:
{{"fragetyp": "punkt",
  "antwort_zuerst": {{"grund": "ein Satz", "urteil": "konkret"}},
  "abschnitte": [{{"titel": "Einstieg", "beitrag": "antwort"}}, {{"titel": "…", "beitrag": "kontext"}}],
  "absicherungen": ["Zitat …", "Zitat …"],
  "form": {{"kernaussage_oben": true, "hauptinhalt": "ablauf", "hauptinhalt_element": "datierte Liste", "hauptinhalt_passt": true, "textbloecke": 0, "leere_form": 0}}}}"""


# --------------------------------------------------------------------------- #
# Observation → grades
# --------------------------------------------------------------------------- #

def _steps_down(value: float, limits: tuple[float, ...]) -> float:
    """5 down to 1: one grade less for every limit the value exceeds."""
    return 5.0 - sum(1 for limit in limits if value > limit)


def _count(value: Any) -> int | None:
    """A count the judge gave — ``None`` when it gave none, and then it earns nothing."""
    if isinstance(value, bool) or not isinstance(value, (int, float)):
        return None
    return max(0, int(value))


def grade(observation: dict[str, Any], words: int) -> dict[str, float]:
    """What the judge saw → five grades, 1 (bad) to 5 (good). All dials are here.

    ``words`` is counted by the caller: a model that is asked for a word count
    guesses it.
    """
    kind = observation.get("fragetyp")
    budget = WORD_BUDGET.get(kind if isinstance(kind, str) else "", WORD_BUDGET["stand"])
    sections: list[Any] = observation.get("abschnitte") or []
    padding = (sum(1 for s in sections if isinstance(s, dict) and s.get("beitrag") == "beiwerk")
               / len(sections)) if sections else 0.0
    first: Any = observation.get("antwort_zuerst") or {}
    form: Any = observation.get("form") or {}
    blocks, empty = _count(form.get("textbloecke")), _count(form.get("leere_form"))
    hedges: list[Any] = observation.get("absicherungen") or []
    return {
        "answer_first": {"konkret": 5.0, "teilweise": 3.0}.get(first.get("urteil"), 1.0),
        "selection": _steps_down(padding, (0.0, 0.2, 0.4, 0.6)),
        "clarity": _steps_down(len(hedges), (1, 2, 4, 6)),
        "length": _steps_down(words / budget, (1.0, 1.25, 1.5, 2.0)),
        "form": (1.0 + (1.0 if form.get("kernaussage_oben") is True else 0.0)
                 + (1.5 if form.get("hauptinhalt_passt") is True else 0.0)
                 + {0: 1.0, 1: 0.5, 2: 0.5}.get(blocks if blocks is not None else -1, 0.0)
                 + {0: 0.5, 1: 0.25, 2: 0.25}.get(empty if empty is not None else -1, 0.0)),
    }


def reading_value(grades: dict[str, float]) -> float:
    """The mean of the five grades on 0–1."""
    return (sum(grades[c] for c in CRITERIA) / len(CRITERIA) - 1.0) / 4.0


# --------------------------------------------------------------------------- #
# The judge
# --------------------------------------------------------------------------- #

def judge(question: str, text: str, blocks: list[str] | None = None, *,
          model: str = JUDGE_MODEL) -> dict[str, Any]:
    """One text → ``{"grades", "reading_value", "observation"}``.

    ``blocks``: the building-block types the web renders for this text (a
    report written from blocks), in order — ``None`` for plain Markdown.
    """
    shown = "Die Antwort wird als Markdown angezeigt."
    if blocks:
        names = ", ".join(BLOCK_NAMES.get(b, b) for b in blocks)
        shown = ("Die Antwort wird im Web als Folge gestalteter Bausteine angezeigt, in dieser "
                 f"Reihenfolge: {names}. Unten steht die Markdown-Fassung derselben Bausteine.")
    prompt = PROMPT.format(frage=question, text=text[:24000], darstellung=shown)
    for attempt in range(2):
        resp = llm.chat_complete(
            model=model, _feature="quality_judge", temperature=0, max_tokens=2500, timeout=120.0,
            response_format={"type": "json_object"}, messages=[{"role": "user", "content": prompt}])
        raw = (resp.choices[0].message.content or "{}").strip()
        if raw.startswith("```"):  # Claude likes to fence JSON despite response_format
            raw = raw.split("\n", 1)[-1].rsplit("```", 1)[0]
        try:
            observation: Any = json.loads(raw.strip())
            if not isinstance(observation, dict) or any(k not in observation for k in OBSERVED):
                raise ValueError("observation incomplete")
            grades = grade(observation, len(text.split()))  # pyright: ignore[reportUnknownArgumentType]
            return {"grades": grades, "reading_value": round(reading_value(grades), 4),
                    "observation": observation}
        except ValueError:
            if attempt == 1:
                raise
    raise AssertionError("unreachable")  # pragma: no cover


def judge_many(items: list[dict[str, Any]], model: str) -> list[dict[str, Any]]:
    """``items``: ``{"question", "text", "blocks"}`` each — judged six at a time."""
    def one(item: dict[str, Any]) -> dict[str, Any]:
        return judge(item["question"], item["text"], item.get("blocks"), model=model)
    with ThreadPoolExecutor(6) as pool:
        return list(pool.map(one, items))


def estimate_usd(texts: list[str], model: str) -> float | None:
    """Expected cost before the first call. The answer is short, but Haiku
    thinks first — measured 0.25 ct per text, hence the generous output."""
    tokens = [(len(PROMPT) + len(t)) / kostenbremse.ZEICHEN_JE_TOKEN for t in texts]
    return kostenbremse.schaetzen(model, tokens, antwort_tokens=4000)


# --------------------------------------------------------------------------- #
# Hand ratings
# --------------------------------------------------------------------------- #

def part_of(case_id: str) -> str:
    """``tune`` or ``holdout`` — fixed by the case id, so it never drifts.

    The dials in :func:`grade` and the wording of :data:`PROMPT` were set on
    the ``tune`` half only. Whoever changes them looks at ``tune`` and reads
    ``holdout`` once at the end.
    """
    return "tune" if int(hashlib.sha256(case_id.encode()).hexdigest(), 16) % 2 else "holdout"


def load_hand_ratings(path: Path = HAND_RATINGS) -> list[dict[str, Any]]:
    """One entry per rated text: question, text, blocks, hand ratings, coverage."""
    doc = json.loads(path.read_text(encoding="utf-8"))
    by_id: dict[str, dict[str, Any]] = {}
    for raw in doc["raw"]:
        for case in json.loads((ROOT / raw).read_text(encoding="utf-8"))["cases"]:
            by_id.setdefault(case["id"], case)
    out: list[dict[str, Any]] = []
    for rated in doc["cases"]:
        case = by_id[rated["id"]]
        for system, variant in doc["variants"].items():
            source = case if variant is None else case["varianten"][variant]
            out.append({
                "id": rated["id"], "system": system, "part": part_of(rated["id"]),
                "question": rated["question"], "text": source["bericht"],
                "blocks": [b.get("typ") for b in source.get("bausteine") or []] or None,
                "rating": float(rated[system]["rating"]), "form": float(rated[system]["form"]),
                "coverage": float(source["wertung"]["abdeckung"]),
            })
    return out


# --------------------------------------------------------------------------- #
# Agreement
# --------------------------------------------------------------------------- #

def _ranks(values: list[float]) -> list[float]:
    order = sorted(range(len(values)), key=lambda i: values[i])
    ranks = [0.0] * len(values)
    i = 0
    while i < len(order):
        j = i
        while j + 1 < len(order) and values[order[j + 1]] == values[order[i]]:
            j += 1
        for k in range(i, j + 1):
            ranks[order[k]] = (i + j) / 2 + 1
        i = j + 1
    return ranks


def spearman(a: list[float], b: list[float]) -> float | None:
    """Rank correlation — ``None`` when one side does not vary."""
    ra, rb = _ranks(a), _ranks(b)
    ma, mb = sum(ra) / len(ra), sum(rb) / len(rb)
    va, vb = sum((x - ma) ** 2 for x in ra), sum((y - mb) ** 2 for y in rb)
    if not va or not vb:
        return None
    return round(sum((x - ma) * (y - mb) for x, y in zip(ra, rb)) / math.sqrt(va * vb), 3)


def pair_agreement(texts: list[dict[str, Any]], hand: str, measured: str) -> tuple[int, int]:
    """(pairs where ``measured`` puts the same text ahead as ``hand``, pairs the hand decided).

    A pair is the two texts of one case. A tie on the measured side counts as
    a miss: a judge that cannot tell them apart did not agree.
    """
    by_case: dict[str, list[dict[str, Any]]] = {}
    for t in texts:
        by_case.setdefault(t["id"], []).append(t)
    same = decided = 0
    for pair in by_case.values():
        if len(pair) != 2 or pair[0][hand] == pair[1][hand]:
            continue
        decided += 1
        dh, dm = pair[0][hand] - pair[1][hand], pair[0][measured] - pair[1][measured]
        same += 1 if dm and (dh > 0) == (dm > 0) else 0
    return same, decided


def agreement(texts: list[dict[str, Any]]) -> dict[str, Any]:
    """The numbers of a calibration run. ``content`` is the mean of the four
    criteria the overall hand rating covers; ``form`` has its own hand rating."""
    def share(pair: tuple[int, int]) -> float | None:
        return round(pair[0] / pair[1], 4) if pair[1] else None

    def column(key: str) -> list[float]:
        return [t[key] for t in texts]

    systems = sorted({t["system"] for t in texts})
    holdout = [t for t in texts if t["part"] == "holdout"]
    total = pair_agreement(texts, "rating", "total")
    return {
        "pair_agreement": share(total),
        "pairs": total[1],
        "spearman": spearman(column("rating"), column("total")),
        "pair_agreement_form": share(pair_agreement(texts, "form", "grade_form")),
        "spearman_form": spearman(column("form"), column("grade_form")),
        "pair_agreement_content": share(pair_agreement(texts, "rating", "content")),
        "pair_agreement_holdout": share(pair_agreement(holdout, "rating", "total")),
        "pair_agreement_coverage": share(pair_agreement(texts, "rating", "coverage")),
        "spearman_coverage": spearman(column("rating"), column("coverage")),
        "within_system": {s: spearman([t["rating"] for t in texts if t["system"] == s],
                                      [t["total"] for t in texts if t["system"] == s]) for s in systems},
        "reading_value": {s: round(sum(t["reading_value"] for t in texts if t["system"] == s)
                                   / max(1, sum(1 for t in texts if t["system"] == s)), 4) for s in systems},
        "texts": len(texts),
    }


# --------------------------------------------------------------------------- #
# Commands
# --------------------------------------------------------------------------- #

def _guard(texts: list[str], model: str, max_usd: float) -> None:
    stop = kostenbremse.bremse(estimate_usd(texts, model), max_kosten=max_usd, teuer_ok=False,
                               modell=model, was=f"Der Lesewert-Lauf über {len(texts)} Texte")
    if stop:
        raise SystemExit(stop)


def calibrate(model: str, part: str, purpose: str | None, conclusion: str | None,
              max_usd: float) -> dict[str, Any]:
    texts = [t for t in load_hand_ratings() if part == "alle" or t["part"] == part]
    _guard([t["text"] for t in texts], model, max_usd)
    started = datetime.now()
    begin = time.monotonic()
    for t, verdict in zip(texts, judge_many(texts, model)):
        grades: dict[str, float] = verdict["grades"]
        t["grades"], t["observation"] = grades, verdict["observation"]
        t["reading_value"] = verdict["reading_value"]
        t["total"] = sum(grades[c] for c in CRITERIA) / len(CRITERIA)
        t["content"] = sum(grades[c] for c in CRITERIA if c != "form") / (len(CRITERIA) - 1)
        t["grade_form"] = grades["form"]
    numbers = agreement(texts)
    cost = float(llm.session_cost().get("usd") or 0.0)
    RESULTS.mkdir(parents=True, exist_ok=True)
    out = RESULTS / f"eichung-{started:%Y%m%d-%H%M%S}-{model.split('/')[-1]}.json"
    out.write_text(json.dumps({
        "model": model, "part": part, "hand_ratings": HAND_RATINGS.relative_to(ROOT).as_posix(),
        "agreement": numbers, "cost_usd": round(cost, 4),
        "texts": [{k: v for k, v in t.items() if k not in ("text", "question")} for t in texts],
    }, ensure_ascii=False, indent=1) + "\n", encoding="utf-8")
    metrics = {k: v for k, v in numbers.items() if not isinstance(v, dict)}
    card = bm.new_run(
        BENCHMARK, metrics=metrics, started_at=started, judge=model,
        variant=None if part == "alle" else part, cost_usd=cost,
        duration_s=round(time.monotonic() - begin, 1), purpose=purpose, conclusion=conclusion,
        comparable=part == "alle", raw=out.relative_to(ROOT).as_posix(), source="eval/lesewert.py")
    card_path = bm.write_run(card)

    def pct(value: Any) -> str:
        return "–" if value is None else f"{value:.0%}"

    print(f"{model} · {len(texts)} Texte ({part}) · {cost:.3f} $")
    print(f"  Paare wie von Hand: Lesewert {pct(numbers['pair_agreement'])} von {numbers['pairs']} "
          f"(nur zurückgehaltene Hälfte {pct(numbers['pair_agreement_holdout'])}) · "
          f"Abdeckung {pct(numbers['pair_agreement_coverage'])}")
    print(f"  Spearman zur Handnote: Lesewert {numbers['spearman']} · Abdeckung {numbers['spearman_coverage']} · "
          f"je System {numbers['within_system']}")
    print(f"  Form: Paare {pct(numbers['pair_agreement_form'])} · Spearman {numbers['spearman_form']}")
    print(f"  Lesewert je System: {numbers['reading_value']}")
    print(f"  → {out.relative_to(ROOT)}\n  → {card_path.relative_to(ROOT)}")
    return numbers


def rescore(paths: list[Path], model: str, max_usd: float, save: Path | None) -> None:
    """Reading value for the reports of existing deep-gold raw results — no new answers."""
    items: list[dict[str, Any]] = []
    for path in paths:
        for case in json.loads(path.read_text(encoding="utf-8"))["cases"]:
            sources: dict[str, Any] = {"": case, **(case.get("varianten") or {})}
            for variant, source in sources.items():
                if source.get("bericht"):
                    items.append({"id": case["id"], "variant": variant or "(Bericht des Laufs)",
                                  "question": case["question"], "text": source["bericht"],
                                  "blocks": [b.get("typ") for b in source.get("bausteine") or []] or None})
    _guard([i["text"] for i in items], model, max_usd)
    for item, verdict in zip(items, judge_many(items, model)):
        item.update(grades=verdict["grades"], reading_value=verdict["reading_value"],
                    observation=verdict["observation"], words=len(item["text"].split()))
    print(f"{model} · {len(items)} Texte · {float(llm.session_cost().get('usd') or 0.0):.3f} $")
    for variant in sorted({i["variant"] for i in items}):
        mine = [i for i in items if i["variant"] == variant]
        means = " ".join(f"{c}={sum(i['grades'][c] for i in mine) / len(mine):.1f}" for c in CRITERIA)
        print(f"  {variant:44s} n={len(mine):2d} Lesewert {sum(i['reading_value'] for i in mine) / len(mine):.0%} "
              f"· {sum(i['words'] for i in mine) / len(mine):.0f} Wörter · {means}")
    if save:
        save.write_text(json.dumps([{k: v for k, v in i.items() if k not in ("text", "question")}
                                    for i in items], ensure_ascii=False, indent=1) + "\n", encoding="utf-8")
        print(f"  → {save}")


def main() -> None:
    ap = argparse.ArgumentParser(description=(__doc__ or "").split("\n")[0])
    sub = ap.add_subparsers(dest="command", required=True)
    for name, text in (("eichen", "Richter gegen die Handnoten messen"),
                       ("nachwerten", "Lesewert für vorhandene Rohergebnisse der Gold-Läufe")):
        p = sub.add_parser(name, help=text)
        p.add_argument("--modell", default=JUDGE_MODEL)
        p.add_argument("--max-kosten", type=float, default=kostenbremse.MAX_KOSTEN_USD)
        if name == "eichen":
            p.add_argument("--teil", choices=("alle", "tune", "holdout"), default="alle")
            p.add_argument("--zweck", help="warum gemessen wird — steht im Lauf")
            p.add_argument("--fazit", help="was daraus folgt — steht im Lauf")
        else:
            p.add_argument("dateien", nargs="+", type=Path)
            p.add_argument("--aus", type=Path, help="Urteile als JSON ablegen (außerhalb von eval/results/)")
    args = ap.parse_args()
    if args.command == "eichen":
        calibrate(args.modell, args.teil, args.zweck, args.fazit, args.max_kosten)
    else:
        rescore(args.dateien, args.modell, args.max_kosten, args.aus)


if __name__ == "__main__":
    main()
