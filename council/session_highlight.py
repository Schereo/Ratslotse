"""A council session the same evening, written from the live transcript: a
report per agenda item (the long version) and the highlight picked from it
(the short version).

The official minutes arrive one to two months after a session. Until then the
page only knows the agenda and the preliminary vote results read from the
stream (``council/videos.py``). The recorder keeps the whole transcript as a
text file (``scripts/record_council_livestream.py``, ``data/transkripte/``);
this module turns it into one short text per agenda item that was dealt with
— what was decided, what was contested, what the mayor and the administration
announced — and picks the three or four that matter most.

**Four stages** (Tim, 21.12.2026: multi-stage with a fact check, on the big
model — it runs once a month; and: summarise every item first, then choose
the highlight from that, so that there is a long and a short version):

1. **Draft** (``generate``): one call reads the whole evening and writes an
   entry for every public item that was dealt with, in agenda order.
2. **Fact check** (``fact_check``): a second model call with a fresh context
   takes every entry apart into single claims — each number, name, party,
   outcome, deadline — and judges each against the material, with a verbatim
   piece of evidence. It may correct an entry whose core holds, or strike it.
   The entries go in batches of ``CHECK_BATCH``: a hundred claims in one
   answer would outrun the output budget and the checker's care.
3. **Second check**: every entry that was corrected, or whose evidence the
   code could not find, goes through the fact check once more. Now nothing
   may be corrected; what does not pass is dropped.
4. **Selection** (``select``): a last call sees only the surviving entries
   and picks ``MIN_POINTS`` to ``MAX_POINTS`` of them, most important first,
   plus a headline. It writes no new text about the session — the short
   version is a choice from the long one, so it cannot say anything the fact
   check has not seen. Only the headline is new, and the code holds it
   against the chosen texts.

**Stages 1 to 3 get the same material**: the public agenda, the preliminary
results (the only source for an outcome), the agenda changes heard live, the
roster of council and administration (the only source for a party), and the
transcript with the agenda item markers of the live tracker.

**The transcript is noisy in a specific way.** Gladia runs with a vocabulary
of council names and parties and plants them where they do not belong
("2,73 Rohr im Monat" for Euro, "Wilkens Müllkippen" for wilde Müllkippen,
"Für Oldenburg" for Oldenburg — session of 30.11.2026). Both prompts name the
pattern.

**What the code checks, not a model.**

- The checker's evidence has to exist: a transcript quote is searched in the
  transcript (same folding as the vote results), any other evidence has to be
  a line of the material. A claim "belegt" by something that is not there
  counts as unproven.
- An entry is dropped when its agenda item is not on the public agenda, when
  it carries a number that is neither in the transcript nor in the results,
  or when it words an outcome without a preliminary result for that item or
  against the recorded one (a rejected item written as decided, "einstimmig"
  with counted votes against).
- The headline falls back to the labels of the first two chosen entries when
  it carries a number their texts do not, or words a decision none of them
  has.

Fewer than ``MIN_POINTS`` chosen entries mean no highlight at all — a thin
evening is better left to the agenda than padded.
"""
from __future__ import annotations

import json
import os
import re
from pathlib import Path

from kern import llm, prompts

from . import videos
from .committee_summary import datum_deutsch

#: Public material only, no user input. The draft reads the whole evening;
#: the selection runs on the same model.
MODEL = os.environ.get("COUNCIL_SESSION_HIGHLIGHT_MODEL", "openai/gpt-6-sol")
#: The fact check and the second check.
CHECK_MODEL = os.environ.get("COUNCIL_SESSION_HIGHLIGHT_CHECK_MODEL", "openai/gpt-6-sol")
#: Count up when prompts or material change so that stored highlights are stale.
VERSION = 3
#: The short version: this many entries are chosen from the long one.
MIN_POINTS = 2
MAX_POINTS = 4
#: The long version: at most this many entries, and this many for one agenda
#: item (the mayor's report and the question time cover several subjects).
MAX_ENTRIES = 30
PER_ITEM = 3
#: Entries per fact check call. Every batch gets the whole material.
CHECK_BATCH = 8
#: Output ceiling for draft and fact check (thinking counts against it). The
#: model's floor of 16,000 is too tight for eight entries taken apart.
MAX_TOKENS = 32_000
#: The transcript starts with whatever the channel shows before the session
#: (and the recorder starts early). The window opens this long before the
#: first agenda item the tracker saw — the opening words belong to the evening.
LEAD_SECONDS = 180

_LINE = re.compile(r"^\[(\d{2}):(\d{2}):(\d{2})\]\s?(.*)$")
_HEAD = re.compile(r"Mitschnitt ab (\d{2}):(\d{2}):(\d{2})")

_OUTCOME = {"accepted": "angenommen", "rejected": "abgelehnt", "postponed": "vertagt",
            "noted": "zur Kenntnis genommen", "removed": "abgesetzt", "withdrawn": "zurückgezogen"}
_VOTE = {"unanimous": "einstimmig", "majority": "mehrheitlich"}

#: Words that state an outcome. Only allowed in a point whose item has a
#: preliminary result.
_OUTCOME_WORDS = re.compile(
    r"beschloss|beschlossen|beschließ|angenommen|abgelehnt|verabschiedet|gebilligt|zugestimmt"
    r"|stimmten? \S+(?: \S+){0,6} zu\b|einstimmig|mehrheitlich|vertagt", re.IGNORECASE)
_DECIDED_WORDS = re.compile(r"beschloss|beschlossen|beschließ|angenommen|verabschiedet|gebilligt", re.IGNORECASE)

_NUMBER = re.compile(r"\d+(?:[.,]\d+)*")
_NUMBER_WORDS = {
    "ein": 1, "eine": 1, "einen": 1, "einer": 1, "eins": 1, "zwei": 2, "drei": 3, "vier": 4,
    "fünf": 5, "sechs": 6, "sieben": 7, "acht": 8, "neun": 9, "zehn": 10, "elf": 11, "zwölf": 12,
    "dreizehn": 13, "vierzehn": 14, "fünfzehn": 15, "sechzehn": 16, "siebzehn": 17,
    "achtzehn": 18, "neunzehn": 19, "zwanzig": 20, "dreißig": 30, "vierzig": 40, "fünfzig": 50,
    "sechzig": 60, "siebzig": 70, "achtzig": 80, "neunzig": 90, "hundert": 100,
}


# ------------------------------------------------------------ transcript

def read_transcript(path: Path) -> tuple[int, list[tuple[float, str]]]:
    """The recorder's transcript file → (start of the recording as seconds of
    the day, [(seconds since start, text)]). Lines without a time stamp
    (the head, a broken line) are skipped."""
    start: int | None = None
    segments: list[tuple[float, str]] = []
    for line in Path(path).read_text(encoding="utf-8").splitlines():
        if start is None and (head := _HEAD.search(line)):
            start = int(head[1]) * 3600 + int(head[2]) * 60 + int(head[3])
            continue
        m = _LINE.match(line)
        if not m or not m[4].strip():
            continue
        clock = int(m[1]) * 3600 + int(m[2]) * 60 + int(m[3])
        if start is None:
            start = clock
        segments.append((float((clock - start) % 86400), m[4].strip()))
    return start or 0, segments


def _clock(start: int, seconds: float) -> str:
    t = int(start + seconds) % 86400
    return f"{t // 3600:02d}:{t % 3600 // 60:02d}:{t % 60:02d}"


def session_window(segments: list[tuple[float, str]], events: list[dict]) -> list[tuple[float, str]]:
    """Cut off what ran on the channel before the session. Without tracker
    events the whole transcript stays — the prompt tells the model to ignore
    other programme."""
    tops = [e["at_seconds"] for e in events if e.get("kind") == "top" and e.get("at_seconds") is not None]
    if not tops:
        return segments
    opening = min(tops) - LEAD_SECONDS
    return [s for s in segments if s[0] >= opening]


def marked_text(start: int, segments: list[tuple[float, str]], events: list[dict],
                titles: dict[str, str]) -> str:
    """The transcript as text, one line per utterance with its clock time, and
    a marker line wherever the live tracker saw the agenda item change."""
    changes: list[tuple[float, str]] = []
    for e in sorted((e for e in events if e.get("kind") == "top" and e.get("item_number")),
                    key=lambda e: e["at_seconds"]):
        nr = videos.strip_prefix(e["item_number"])
        if not changes or changes[-1][1] != nr:
            changes.append((float(e["at_seconds"]), nr))
    lines: list[str] = []
    i = 0
    for seconds, text in segments:
        while i < len(changes) and changes[i][0] <= seconds:
            nr = changes[i][1]
            lines.append(f"── Live-Verfolgung: TOP {nr}" + (f" · {titles[nr]}" if titles.get(nr) else ""))
            i += 1
        lines.append(f"[{_clock(start, seconds)}] {text}")
    return "\n".join(lines)


# -------------------------------------------------------------- material

def _order(nr: str) -> tuple:
    return tuple((0, int(p)) if p.isdigit() else (1, p) for p in re.split(r"[.\s]+", nr) if p)


def result_line(r: dict) -> str:
    """One preliminary result as the model reads it — and as ``check`` reads
    it for the numbers."""
    parts: list[str] = [str(_OUTCOME.get(r["outcome"], r["outcome"]))]
    if r.get("vote"):
        parts.append(str(_VOTE.get(r["vote"], r["vote"])))
    if r.get("no_votes"):
        parts.append(f"{r['no_votes']} Gegenstimmen")
    if r.get("abstentions"):
        parts.append(f"{r['abstentions']} Enthaltungen")
    return " · ".join(parts)


def result_sentence(r: dict) -> str:
    """The same result as a sentence for a reader: "Mehrheitlich angenommen
    bei 5 Gegenstimmen und 9 Enthaltungen." """
    outcome = str(_OUTCOME.get(r["outcome"], r["outcome"]))
    lead = f"{_VOTE[r['vote']]} {outcome}" if r.get("vote") in _VOTE else outcome
    counts = [f"{r[key]} {many if r[key] != 1 else one}" for key, one, many in
              (("no_votes", "Gegenstimme", "Gegenstimmen"), ("abstentions", "Enthaltung", "Enthaltungen"))
              if r.get(key)]
    return lead[0].upper() + lead[1:] + (" bei " + " und ".join(counts) if counts else "") + "."


def material_head(committee: str, session_date: str, agenda: dict[str, str], results: dict[str, dict],
                  changes: list[dict], roster: list[dict]) -> list[str]:
    """Everything the models get besides the transcript, line by line.
    ``agenda`` and ``results`` are keyed by the item number without the Ö
    prefix."""
    lines = [f"Gremium: {committee}", f"Sitzung am {datum_deutsch(session_date)}", "",
             "TAGESORDNUNG (öffentlicher Teil)"]
    lines += [f"{nr} | {agenda[nr]}" for nr in sorted(agenda, key=_order)]
    lines += ["", "ERGEBNISSE (vorläufig, aus der Übertragung)"]
    lines += [f"{nr} | {result_line(results[nr])}" for nr in sorted(results, key=_order)] or ["(keine)"]
    if changes:
        lines += ["", "ÄNDERUNGEN DER TAGESORDNUNG"]
        lines += [f"{videos.strip_prefix(c['item_number'])} | {c['change']}" for c in changes]
    if roster:
        # Two lists, because the party column of the attendance list also
        # carries short names of groups: "OBM" under the members was read as
        # "Oberbürgermeister" and made a council member the mayor (draft of
        # 21.12.2026, caught by the fact check).
        def line(p: dict) -> str:
            return f"{p['name']} · {p.get('party') or '—'}" + (" · Ratsvorsitz" if p.get("role") == "chair" else "")

        staff = sorted((p for p in roster if p.get("role") == "administration"), key=lambda p: p["name"])
        members = sorted((p for p in roster if p.get("role") != "administration"), key=lambda p: p["name"])
        lines += ["", "RAT UND VERWALTUNG",
                  "Ratsmitglieder (Name · Fraktion oder Gruppe — ein Kürzel hier ist nie ein Amt):"]
        lines += [line(p) for p in members]
        if staff:
            lines += ["Verwaltung (Oberbürgermeister, Dezernentinnen und Dezernenten):"]
            lines += [line(p) for p in staff]
    return lines


def collect(store, ksinr: int, transcript_path: Path) -> dict | None:
    """Read everything for one session from the store and the transcript
    file. ``None`` without a session, a public agenda or a transcript."""
    session = store.get_session(int(ksinr))
    if not session or not Path(transcript_path).exists():
        return None
    agenda = {videos.strip_prefix(a["item_number"]): a["title"]
              for a in store.agenda_items(int(ksinr)) if a["is_public"]}
    start, segments = read_transcript(transcript_path)
    if not agenda or not segments:
        return None
    events = store.live_events(int(ksinr))
    segments = session_window(segments, events)
    results = {r["item_number"]: r for r in store.get_video_results(int(ksinr))}
    changes = store.live_agenda_changes(int(ksinr))
    head = material_head(session["committee"], session["session_date"], agenda, results, changes,
                         store.council_roster_before(int(ksinr)))
    return {
        "agenda": agenda, "results": results, "segments": segments, "start": start, "head": head,
        "text": "\n".join([*head, "", "TRANSKRIPT", marked_text(start, segments, events, agenda)]),
    }


# --------------------------------------------------------------- models

def _json(resp, key: str = "punkte") -> dict | None:
    try:
        data = json.loads(resp.choices[0].message.content or "{}")
    except (json.JSONDecodeError, AttributeError, IndexError):
        return None
    return data if isinstance(data, dict) and isinstance(data.get(key), list) else None


def generate(text: str) -> dict | None:
    """Stage 1, the draft. ``None`` on an empty or broken answer. No fallback
    model in any stage: none has been measured on this task, and no report
    tonight is better than one from a model nobody has read."""
    return _json(llm.chat_complete(
        messages=[{"role": "system", "content": prompts.render(
            "session_highlight_system", max_entries=MAX_ENTRIES, per_item=PER_ITEM)},
                  {"role": "user", "content": text}],
        model=MODEL, _feature="session_highlight", response_format={"type": "json_object"},
        max_tokens=MAX_TOKENS, _geduld=True, _tarif="flex",
    ))


def draft_block(points: list[dict]) -> str:
    """The entries as the checker reads them, numbered from 1."""
    lines = ["ENTWURF"]
    for n, p in enumerate(points, 1):
        lines += ["", f"Punkt {n} · TOP {p['item_number']} · Stichwort: {p.get('label') or '—'}",
                  f"Text: {p['text']}"]
        if p.get("quote"):
            lines.append(f"Beleg des Autors: „{p['quote']}“")
    return "\n".join(lines)


def fact_check(text: str, points: list[dict]) -> dict | None:
    """Stages 2 and 3: the same call, on a batch of the draft and then on
    what was corrected. The checker gets the full material — a claim may rest
    on a place far from the entry's own quote."""
    return _json(llm.chat_complete(
        messages=[{"role": "system", "content": prompts.render("session_highlight_verify_system")},
                  {"role": "user", "content": f"{text}\n\n{draft_block(points)}"}],
        model=CHECK_MODEL, _feature="session_highlight_verify", response_format={"type": "json_object"},
        max_tokens=MAX_TOKENS, _geduld=True, _tarif="flex",
    ))


def report_block(entries: list[dict]) -> str:
    """The checked entries as the selection reads them, numbered from 1."""
    lines = ["BERICHT"]
    for n, p in enumerate(entries, 1):
        lines += ["", f"{n} · TOP {p['item_number']} · {p.get('label') or '—'}", p["text"]]
    return "\n".join(lines)


def select(entries: list[dict]) -> dict | None:
    """Stage 4: which entries are the highlight, and its headline. The call
    sees the checked texts and nothing else."""
    return _json(llm.chat_complete(
        messages=[{"role": "system", "content": prompts.render(
            "session_highlight_select_system", min_points=MIN_POINTS, max_points=MAX_POINTS)},
                  {"role": "user", "content": report_block(entries)}],
        model=MODEL, _feature="session_highlight_select", response_format={"type": "json_object"},
        _geduld=True, _tarif="flex",
    ), key="auswahl")


# --------------------------------------------------------------- checks

def _unsupported_numbers(text: str, source: str) -> list[str]:
    """Numbers in ``text`` that ``source`` does not carry. A decimal must be
    there literally; an integer or a date may also be spoken as a word
    ("fünf Gegenstimmen")."""
    runs = set(re.findall(r"\d+", source))
    lower = source.lower()
    runs |= {str(v) for w, v in _NUMBER_WORDS.items() if re.search(rf"\b{w}\b", lower)}
    missing = []
    for token in _NUMBER.findall(text):
        if token in source or token.replace(",", ".") in source:
            continue
        if "," in token or not all(run in runs for run in re.findall(r"\d+", token)):
            missing.append(token)
    return missing


def _outcome_problem(text: str, result: dict | None) -> str | None:
    if result is None:
        return "outcome wording without a preliminary result" if _OUTCOME_WORDS.search(text) else None
    lower = text.lower()
    if result["outcome"] != "accepted" and _DECIDED_WORDS.search(text):
        return f"worded as decided, result is {result['outcome']}"
    if result["outcome"] == "accepted" and "abgelehnt" in lower:
        return "worded as rejected, result is accepted"
    if "einstimmig" in lower and (result.get("vote") == "majority" or result.get("no_votes")):
        return "worded as unanimous, result has votes against"
    if "mehrheitlich" in lower and result.get("vote") == "unanimous":
        return "worded as by majority, result is unanimous"
    return None


class _Material:
    """What the code holds a text against: the folded transcript with its time
    anchors, the lines of the head, and all of it as one text for the numbers."""

    def __init__(self, data: dict):
        self.agenda: dict[str, str] = data["agenda"]
        self.results: dict[str, dict] = data["results"]
        flat, self.anchors = videos._flatten(data["segments"])
        self.folded = videos._fold(flat)
        self.head = [f for f in (videos._fold(line) for line in data["head"]) if f]
        self.facts = flat + "\n" + "\n".join(data["head"])

    def quote_seconds(self, quote: str) -> int | None:
        """Where a quote stands in the transcript, ``None`` if it does not."""
        positions = videos._quote_positions(self.folded, quote or "")
        return int(videos._seconds_at(self.anchors, positions[0])) if positions else None

    def head_line(self, evidence: str) -> bool:
        """Whether the evidence is a line of the head (or the part of one that
        matters: "angenommen · einstimmig" without the item number)."""
        f = videos._fold(evidence or "")
        return bool(f) and any(f == line or (len(f) >= 12 and f in line) for line in self.head)

    def guard(self, nr: str, label: str, text: str) -> str | None:
        """The checks no model is asked for (see module docstring)."""
        if nr not in self.agenda:
            return f"item {nr!r} is not on the public agenda"
        if missing := _unsupported_numbers(f"{label} {text}", self.facts):
            return f"number not in the material: {', '.join(missing)}"
        return _outcome_problem(text, self.results.get(nr))


def _clean(value) -> str:
    return " ".join(str(value or "").split())


def _claims(verdict: dict, mat: _Material) -> tuple[list[dict], list[str]]:
    """The checker's single claims with evidence the code has found, and what
    stands against the point: a claim not judged "belegt", or evidence that
    is not in the material."""
    claims: list[dict] = []
    against: list[str] = []
    for c in verdict.get("aussagen") or []:
        if not isinstance(c, dict):
            continue
        claim, evidence = _clean(c.get("aussage")), str(c.get("beleg") or "")
        if c.get("urteil") != "belegt":
            against.append(f"{c.get('urteil') or 'ohne Urteil'}: {claim}")
            continue
        # The checker names the source, but the code looks in both places: a
        # mislabelled piece of evidence that is there still proves the claim.
        seconds = mat.quote_seconds(evidence)
        if seconds is None and not mat.head_line(evidence):
            against.append(f"evidence not in the material: {claim}")
            continue
        claims.append({"claim": claim, "source": c.get("quelle") or "transkript",
                       "evidence": _clean(evidence), "at_seconds": seconds})
    if not claims and not against:
        against.append("no claims listed")
    return claims, against


def _judge(points: list[dict], answer: dict | None, mat: _Material, final: bool) -> tuple[list, list, list]:
    """Sort the checked points into accepted, pending (for the second check)
    and dropped. In the second check (``final``) nothing may be pending."""
    verdicts = {v.get("nr"): v for v in (answer or {}).get("punkte") or [] if isinstance(v, dict)}
    accepted, pending, dropped = [], [], []
    for n, p in enumerate(points, 1):
        v = verdicts.get(n) or verdicts.get(str(n))
        if not v:
            (dropped if final else pending).append({**p, "reason": "no verdict from the fact check"})
            continue
        claims, against = _claims(v, mat)
        if v.get("urteil") == "streichen":
            dropped.append({**p, "reason": "struck by the fact check: " + ("; ".join(against) or _clean(v.get("hinweis")))})
        elif v.get("urteil") == "ok" and not against:
            accepted.append({**p, "claims": claims})
        elif final:
            dropped.append({**p, "reason": "did not pass the second check: " + ("; ".join(against) or "corrected again")})
        else:
            text = _clean(v.get("text")) if v.get("urteil") == "korrigiert" else ""
            corrected = bool(text) and text != p["text"]
            pending.append({**p, "text": text or p["text"], "corrected": corrected,
                            "draft": p["text"] if corrected else None,
                            "note": "; ".join(against) or _clean(v.get("hinweis")) or None})
    return accepted, pending, dropped


def _check(text: str, points: list[dict], mat: _Material, final: bool) -> tuple[list, list, list]:
    """The fact check over all ``points``, batch by batch."""
    accepted, pending, dropped = [], [], []
    for i in range(0, len(points), CHECK_BATCH):
        batch = points[i:i + CHECK_BATCH]
        a, p, d = _judge(batch, fact_check(text, batch), mat, final)
        accepted += a
        pending += p
        dropped += d
    return accepted, pending, dropped


def _picks(answer: dict | None, count: int) -> list[int]:
    """The chosen entries as positions (from 0), in the model's order, each
    once, at most ``MAX_POINTS``."""
    picks: list[int] = []
    for raw in (answer or {}).get("auswahl") or []:
        try:
            n = int(raw) - 1
        except (TypeError, ValueError):
            continue
        if 0 <= n < count and n not in picks:
            picks.append(n)
    return picks[:MAX_POINTS]


def _headline_problem(headline: str, chosen: list[dict], results: dict[str, dict]) -> str | None:
    """What the code holds the headline to: no number that the chosen texts
    do not carry, no decision that none of the first two entries has."""
    if not headline or len(headline) > 90:
        return "empty or too long"
    if missing := _unsupported_numbers(headline, " ".join(p["text"] for p in chosen)):
        return f"number not in the chosen texts: {', '.join(missing)}"
    outcomes = {(results.get(p["item_number"]) or {}).get("outcome") for p in chosen[:2]}
    if _DECIDED_WORDS.search(headline) and "accepted" not in outcomes:
        return "words a decision none of the first entries has"
    if "abgelehnt" in headline.lower() and "rejected" not in outcomes:
        return "words a rejection none of the first entries has"
    return None


def build(data: dict) -> dict | None:
    """The four stages for the material of one session (``collect``).
    ``None`` when the draft is empty; otherwise ``{"headline", "points",
    "items", "dropped", "stages"}``: ``items`` is the long version in agenda
    order, ``points`` the short one — the chosen entries, most important
    first. ``points`` may hold fewer than ``MIN_POINTS`` — ``write`` decides
    whether that is a highlight."""
    mat = _Material(data)
    draft = generate(data["text"])
    if not draft:
        return None
    candidates, dropped = [], []
    per_item: dict[str, int] = {}
    for index, raw in enumerate([p for p in draft["punkte"] if isinstance(p, dict)][:MAX_ENTRIES]):
        p = {"index": index, "item_number": videos.strip_prefix(str(raw.get("top") or "")),
             "label": _clean(raw.get("stichwort")) or None, "text": _clean(raw.get("text")),
             "quote": str(raw.get("beleg") or ""), "corrected": False, "draft": None, "note": None}
        per_item[p["item_number"]] = per_item.get(p["item_number"], 0) + 1
        if not p["text"] or p["item_number"] not in mat.agenda:
            dropped.append({**p, "reason": f"item {p['item_number']!r} is not on the public agenda"})
        elif per_item[p["item_number"]] > PER_ITEM:
            dropped.append({**p, "reason": f"more than {PER_ITEM} entries for one agenda item"})
        else:
            candidates.append(p)
    stages = [{"stage": "draft", "model": MODEL, "entries": len(candidates)}]

    accepted, pending, struck = _check(data["text"], candidates, mat, final=False)
    dropped += struck
    stages.append({"stage": "fact check", "model": CHECK_MODEL, "ok": len(accepted),
                   "second check": len(pending), "struck": len(struck)})
    if pending:
        again, _, failed = _check(data["text"], pending, mat, final=True)
        accepted += again
        dropped += failed
        stages.append({"stage": "second check", "model": CHECK_MODEL, "ok": len(again), "dropped": len(failed)})

    items = []
    for p in sorted(accepted, key=lambda p: (_order(p["item_number"]), p["index"])):
        reason = mat.guard(p["item_number"], p.get("label") or "", p["text"])
        seconds = mat.quote_seconds(p["quote"]) if not p["corrected"] else None
        if seconds is None:  # the author's quote fell with the correction: take the checker's first
            quoted = next((c for c in p["claims"] if c["at_seconds"] is not None), None)
            p["quote"], seconds = (quoted["evidence"], quoted["at_seconds"]) if quoted else ("", None)
        if not reason and seconds is None:
            reason = "no quote from the transcript"
        if reason:
            dropped.append({**p, "reason": reason})
        else:
            items.append({**p, "at_seconds": seconds, "rank": None})

    headline, picks = None, []
    if len(items) >= MIN_POINTS:
        choice = select(items) or select(items)  # one more try on a broken answer
        picks = _picks(choice, len(items))
        for rank, n in enumerate(picks, 1):
            items[n]["rank"] = rank
        chosen = [items[n] for n in picks]
        headline = _clean((choice or {}).get("ueberschrift")) or None
        problem = _headline_problem(headline or "", chosen, mat.results) if chosen else None
        if problem and chosen:
            headline = " und ".join(p["label"] for p in chosen[:2] if p.get("label")) or None
        stages.append({"stage": "selection", "model": MODEL, "chosen": len(picks),
                       **({"headline": f"fallback ({problem})"} if problem and chosen else {})})

    # ``draft`` and ``note`` say what the fact check changed and why — there to
    # be read by whoever looks after the feature, not shown.
    keep = ("item_number", "label", "text", "quote", "at_seconds", "rank", "corrected", "draft", "note", "claims")
    items = [{k: p[k] for k in keep} for p in items]
    return {
        "headline": headline if picks else None,
        "points": sorted((p for p in items if p["rank"]), key=lambda p: p["rank"]),
        "items": items,
        "dropped": [{k: d.get(k) for k in ("item_number", "label", "text", "reason")}
                    for d in sorted(dropped, key=lambda d: d["index"])],
        "stages": stages,
    }


def write(store, ksinr: int, transcript_path: Path) -> dict | None:
    """The whole way for one session, stored. ``None`` when there is nothing
    to write or fewer than ``MIN_POINTS`` entries were chosen — then nothing
    is stored either, and an older report of the session stays."""
    data = collect(store, ksinr, transcript_path)
    out = build(data) if data else None
    if not out or len(out["points"]) < MIN_POINTS:
        return None
    store.save_session_report(int(ksinr), out["headline"], out["items"], VERSION, MODEL)
    return out
