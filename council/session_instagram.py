"""The evening report in the wording for Instagram.

The social media bot (separate repo, ``ratslotse-social``) turns the evening
report of a council session into a carousel. The mail tells an evening
soberly ("Parkgebühren und Grundschulessen werden teurer"); on Instagram the
same decision may show its good side **where there is one** ("Parken: 5 statt
10 Cent mehr" — Tim, 22.12.2026: positive framing, but nothing glossed over).
That side is usually the distance between what was proposed and what was
decided, and the proposal stands in the template, not in the transcript. So
this stage reads the templates of the chosen items.

It runs on the STORED report (``council/session_highlight.py``), after mail
and card are out, and cannot hold either of them up:

1. **Wording** (``write``): label and text for every chosen entry, plus a
   headline, from the checked report texts, the preliminary results and the
   templates.
2. **Check** (``check``): a second call with a fresh context takes every text
   apart into claims with verbatim evidence, and looks for the ways a friendly
   sentence goes wrong — a rise that is not called one, a comparison that was
   never on the table, the most important decision missing from the headline.
3. What fails gets one more try with the objection in hand. What fails again
   falls back to the text of the mail, entry by entry (``None`` in
   ``chosen``); a failed headline falls back to the mail's.

**What the code checks, not a model:** evidence has to stand in the material
of that entry; every number too; the outcome has to match the preliminary
result; an entry the mail calls a rise has to be called one here as well; no
words of praise; and the lengths a card can carry.

Nothing here publishes anything. The bot makes a draft of it, and a person
releases that draft.
"""
from __future__ import annotations

import json
import os
import re

from kern import llm, prompts

from . import session_highlight, videos

#: Public material only, no user input.
MODEL = os.environ.get("COUNCIL_SESSION_INSTAGRAM_MODEL", "openai/gpt-6-sol")
#: Count up when prompts or material change.
VERSION = 1
#: Writing and checking, at most this often.
ATTEMPTS = 2
#: What a card carries at a size one can read on a phone. The model is told a
#: little less: it counts badly, and a label two characters over the limit
#: would cost an entry its text.
MAX_HEADLINE = 64
MAX_LABEL = 44
MAX_TEXT = 300
_MARGIN = 6
#: Characters of one template. The proposal and its variants stand in front.
SOURCE_CHARS = 12_000

#: The print line the council information system puts on every page of a
#: template. It would cut a quote that runs across a page break.
_PAGE_LINE = re.compile(r"Ausdruck vom: \d{2}\.\d{2}\.\d{4}\s*(?:Seite: \d+/\d+)?")
_AMOUNT = re.compile(r"(?<![\d,.])(\d{1,3}(?:\.\d{3})*|\d+),(\d{2})(?!\d)")
#: "mehrheitlich" and "Mehrkosten" say nothing about a rise.
_RISE = re.compile(r"steig|stieg|teurer|erhöh|höher|\bmehr\b", re.IGNORECASE)
_RISE_IN_MAIL = re.compile(r"steig|teurer|erhöh", re.IGNORECASE)
#: Praise is not a side of the story but an opinion about it.
_PRAISE = re.compile(
    r"!|\b(?:endlich|erfreulich\w*|gute Nachricht\w*|zum Glück|lediglich|moderat\w*|maßvoll\w*"
    r"|erfolgreich\w*|familienfreundlich\w*|faire?[mnrs]?)\b", re.IGNORECASE)


def collect(store, ksinr: int) -> dict | None:
    """The stored report of one session with what its chosen entries rest on.
    ``None`` without a report or without chosen entries."""
    report = store.get_session_report(int(ksinr))
    chosen = sorted((p for p in (report or {}).get("items") or [] if p.get("rank")), key=lambda p: p["rank"])
    if not report or not chosen:
        return None
    agenda = {videos.strip_prefix(a["item_number"]): a for a in store.agenda_items(int(ksinr)) if a["is_public"]}
    results = {r["item_number"]: r for r in store.get_video_results(int(ksinr))}
    number = {p["item_number"]: ((agenda.get(p["item_number"]) or {}).get("template_number") or "").strip()
              for p in chosen}
    texts = store.vorlage_texts_for(list(number.values()))
    return {"headline": report.get("headline") or "", "entries": [{
        "item_number": p["item_number"], "label": p.get("label") or "", "text": p["text"],
        "result": results.get(p["item_number"]), "template_number": number[p["item_number"]],
        "source": _PAGE_LINE.sub(" ", texts.get(number[p["item_number"]], ""))[:SOURCE_CHARS].strip(),
    } for p in chosen]}


def _facts(entry: dict) -> str:
    """Everything one entry may rest on."""
    result = entry.get("result")
    return "\n".join(t for t in (entry["label"], entry["text"],
                                 session_highlight.result_line(result) if result else "", entry["source"]) if t)


def _steps(facts: str) -> set[str]:
    """The distances between two amounts that stand next to each other
    ("0,70 EUR / 0,80 EUR" → "10" cents, "0,10" euros): the one calculation
    the wording may do, so that "5 statt 10 Cent mehr" can be said."""
    cents = [int(euros.replace(".", "")) * 100 + int(rest) for euros, rest in _AMOUNT.findall(facts)]
    out: set[str] = set()
    for a, b in zip(cents, cents[1:], strict=False):
        step = abs(a - b)
        out |= {str(step), f"{step // 100},{step % 100:02d}"} | ({str(step // 100)} if step % 100 == 0 else set())
    return out


def _numbers_missing(text: str, facts: str) -> list[str]:
    steps = _steps(facts)
    return [n for n in session_highlight._unsupported_numbers(text, facts) if n not in steps]


def material(data: dict) -> str:
    """The entries as both models read them, numbered from 1."""
    lines = [f"Überschrift der Mail: {data['headline']}"]
    for n, e in enumerate(data["entries"], 1):
        lines += ["", f"PUNKT {n}", f"Stichwort der Mail: {e['label'] or '—'}", f"Text der Mail: {e['text']}",
                  "Ergebnis: " + (session_highlight.result_line(e["result"]) if e.get("result") else "keines bekannt")]
        lines += [f"VORLAGE {e['template_number']}, über die der Rat beraten hat:", e["source"]] if e["source"] else [
            "VORLAGE: keine vorhanden"]
    return "\n".join(lines)


def _json(resp) -> dict | None:
    try:
        data = json.loads(resp.choices[0].message.content or "{}")
    except (json.JSONDecodeError, AttributeError, IndexError):
        return None
    return data if isinstance(data, dict) and isinstance(data.get("punkte"), list) else None


def write(text: str, objections: list[str]) -> dict | None:
    """Stage 1. ``objections`` is empty on the first try."""
    if objections:
        text += "\n\nBEANSTANDET an deiner ersten Fassung — mach es dort anders:\n" + "\n".join(objections)
    return _json(llm.chat_complete(
        messages=[{"role": "system", "content": prompts.render(
            "session_instagram_system", max_headline=MAX_HEADLINE - _MARGIN, max_label=MAX_LABEL - _MARGIN)},
                  {"role": "user", "content": text}],
        model=MODEL, _feature="session_instagram", response_format={"type": "json_object"},
        _geduld=True, _tarif="flex",
    ))


def draft_block(headline: str, drafts: dict[int, tuple[str, str]]) -> str:
    lines = ["ENTWURF", f"Überschrift: {headline or '—'}"]
    for n, (label, text) in sorted(drafts.items()):
        lines += ["", f"Punkt {n} · Stichwort: {label}", f"Text: {text}"]
    return "\n".join(lines)


def check(text: str, headline: str, drafts: dict[int, tuple[str, str]]) -> dict | None:
    """Stage 2, with the same material and a fresh context."""
    return _json(llm.chat_complete(
        messages=[{"role": "system", "content": prompts.render("session_instagram_verify_system")},
                  {"role": "user", "content": f"{text}\n\n{draft_block(headline, drafts)}"}],
        model=session_highlight.CHECK_MODEL, _feature="session_instagram_verify",
        response_format={"type": "json_object"}, max_tokens=session_highlight.MAX_TOKENS,
        _geduld=True, _tarif="flex",
    ))


# --------------------------------------------------------------- checks

def _entry_problem(entry: dict, label: str, text: str) -> str | None:
    """What the code holds one entry to, before any verdict of the checker."""
    if not label or not text:
        return "Stichwort oder Text fehlt"
    if len(label) > MAX_LABEL:
        return f"Stichwort länger als {MAX_LABEL} Zeichen"
    if len(text) > MAX_TEXT:
        return f"Text länger als {MAX_TEXT} Zeichen"
    both = f"{label} {text}"
    if missing := _numbers_missing(both, _facts(entry)):
        return f"Zahl steht nicht im Material: {', '.join(missing)}"
    if session_highlight._outcome_problem(both, entry.get("result")):
        return "nennt ein anderes Ergebnis als das Material"
    if _RISE_IN_MAIL.search(f"{entry['label']} {entry['text']}") and not _RISE.search(both):
        return "sagt nicht, dass etwas steigt"
    if praise := _PRAISE.search(both):
        return f"wertet: „{praise.group(0)}“"
    return None


def _headline_problem(headline: str, entries: list[dict]) -> str | None:
    if not headline:
        return "Überschrift fehlt"
    if len(headline) > MAX_HEADLINE:
        return f"Überschrift länger als {MAX_HEADLINE} Zeichen"
    if missing := _numbers_missing(headline, "\n".join(_facts(e) for e in entries)):
        return f"Zahl steht nicht im Material: {', '.join(missing)}"
    if praise := _PRAISE.search(headline):
        return f"wertet: „{praise.group(0)}“"
    outcomes = {(e.get("result") or {}).get("outcome") for e in entries}
    if session_highlight._DECIDED_WORDS.search(headline) and "accepted" not in outcomes:
        return "nennt einen Beschluss, den keiner der Punkte hat"
    if "abgelehnt" in headline.lower() and "rejected" not in outcomes:
        return "nennt eine Ablehnung, die keiner der Punkte hat"
    return None


def _verdict_problem(verdict: dict | None, facts: str) -> str | None:
    """What the checker says against a text, or evidence of its that is not
    in ``facts``. A passed verdict needs at least one proven claim."""
    if not isinstance(verdict, dict):
        return "kein Urteil der Prüfung"
    folded = videos._fold(facts)
    against, proven = [], 0
    for c in verdict.get("aussagen") or []:
        if not isinstance(c, dict):
            continue
        claim, evidence = session_highlight._clean(c.get("aussage")), videos._fold(str(c.get("beleg") or ""))
        if c.get("urteil") != "belegt":
            against.append(f"{c.get('urteil') or 'ohne Urteil'}: {claim}")
        elif len(evidence) < 8 or evidence not in folded:
            against.append(f"Beleg steht nicht im Material: {claim}")
        else:
            proven += 1
    if verdict.get("urteil") != "ok":
        against.append(session_highlight._clean(verdict.get("hinweis")) or "von der Prüfung beanstandet")
    if not proven and not against:
        against.append("keine belegte Aussage")
    return "; ".join(against) or None


def build(data: dict) -> dict:
    """Both stages for one report (``collect``) → ``{"headline", "chosen",
    "rejected"}``. ``chosen`` follows the report's order; ``None`` stands for
    an entry whose text of the mail stays. ``headline`` is ``None`` when the
    mail's stays. ``rejected`` says what did not pass and why — for whoever
    looks after the feature, not shown."""
    entries, text = data["entries"], material(data)
    everything = "\n".join([data["headline"], *(_facts(e) for e in entries)])
    accepted: dict[int, tuple[str, str]] = {}
    headline: str | None = None
    objections: list[str] = []
    rejected: list[dict] = []
    for _ in range(ATTEMPTS):
        answer = write(text, objections)
        if not answer:
            continue
        drafts = {int(p["nr"]): (session_highlight._clean(p.get("stichwort")), session_highlight._clean(p.get("text")))
                  for p in answer["punkte"] if isinstance(p, dict) and str(p.get("nr")).isdigit()}
        # What passed on the first try stands; the headline is read against it.
        drafts = {n: accepted.get(n, drafts.get(n, ("", ""))) for n in range(1, len(entries) + 1)}
        title = headline or session_highlight._clean(answer.get("ueberschrift"))
        verdict = check(text, title, drafts) or {"punkte": []}
        by_number = {str(v.get("nr")): v for v in verdict["punkte"] if isinstance(v, dict)}
        objections = []
        for n, (label, words) in drafts.items():
            if n in accepted:
                continue
            entry = entries[n - 1]
            problem = _entry_problem(entry, label, words) or _verdict_problem(by_number.get(str(n)), _facts(entry))
            if problem:
                objections.append(f"Punkt {n} („{label}: {words}“): {problem}")
                rejected.append({"nr": n, "label": label, "text": words, "reason": problem})
            else:
                accepted[n] = (label, words)
        if not headline:
            problem = _headline_problem(title, entries) or _verdict_problem(verdict.get("ueberschrift"), everything)
            if problem:
                objections.append(f"Überschrift („{title}“): {problem}")
                rejected.append({"nr": 0, "label": "Überschrift", "text": title, "reason": problem})
            else:
                headline = title
        if not objections:
            break
    return {
        "headline": headline,
        "chosen": [{"label": accepted[n][0], "text": accepted[n][1]} if n in accepted else None
                   for n in range(1, len(entries) + 1)],
        "rejected": rejected,
    }


def run(store, ksinr: int) -> dict | None:
    """The whole way for one stored report, stored with it. ``None`` when
    there is nothing to word or nothing passed — the bot then uses the mail's
    texts."""
    data = collect(store, ksinr)
    out = build(data) if data else None
    if not out or not (out["headline"] or any(out["chosen"])):
        return None
    store.save_session_report_instagram(int(ksinr), {**out, "version": VERSION, "model": MODEL})
    return out
