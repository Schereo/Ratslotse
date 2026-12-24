"""„Lotti erklärt's einfach" (RL-904): Beschlusstexte in 2–3 bürgernahe Sätze.

Nur echte Beschlüsse (kind='decision') bekommen eine Kurzfassung: aus dem
Beschlusstext, wenn er Substanz hat (≥ 200 Zeichen), sonst aus der Vorlage.
Until 12/2026 the second way was missing — of 9,569 reports 275 had a short
version, and the page began with „Wurde zur Kenntnis genommen“ although the
template says what the report found. Auswahl + Persistenz übernimmt
``CouncilStore`` (decisions_needing_simple_summary / save_simple_summary).
Prompts liegen in kern/prompts.py.
"""
from __future__ import annotations

import json
import os
import re
from typing import Any

from council import modell_json, outcome_note, vorlagen
from kern import llm, prompts

MODEL = os.environ.get("COUNCIL_SIMPLE_MODEL", "deepseek/deepseek-v4-pro")
#: For the way over the template. Measured 23.12.2026 on 40 items, read by
#: hand: as good as the model above, at 0.009 instead of 0.86 cents each —
#: deepseek thought about 5,000 tokens for two sentences.
TEMPLATE_MODEL = os.environ.get("COUNCIL_SIMPLE_TEMPLATE_MODEL", "openai/gpt-6-luna")
# Beschlusstexte können sehr lang sein — fürs Erklären reicht der Anfang,
# und ein hartes Limit hält die Token-Kosten je Beschluss vorhersagbar.
MAX_BESCHLUSS_CHARS = 6000
#: Below this the wording of the decision does not say what it was about.
MIN_WORDING_CHARS = 200
#: A shorter excerpt is a cover sheet („siehe Anlage“, „mündlicher Bericht“).
MIN_TEMPLATE_CHARS = 250
#: Longer answers have retold the template instead of shortening it.
MAX_TEMPLATE_SUMMARY_CHARS = 600

#: What the outcome is called where :mod:`council.outcome_note` has no note.
_ADOPTED = {"accepted": "ERGEBNIS: ANGENOMMEN", "noted": "ERGEBNIS: ZUR KENNTNIS GENOMMEN"}

#: „Nothing was decided“ under a report: true, and the page says it already.
_NOTHING_DECIDED = re.compile(
    r"zur Kenntnis|nichts entschieden|entschied(?:en)? (?:wurde )?(?:darüber |hierüber |noch )?nichts?\b"
    r"|keine Beschlüsse|kein(?:en)? Beschluss", re.IGNORECASE)


#: The council as the one who acted, at the start of the text.
_COUNCIL_ACTS = re.compile(
    r"(?:Der|Oldenburgs) (?:Oldenburger )?(?:Stadtrat|Rat)(?: der Stadt Oldenburg)? "
    r"(?:hat|will|beschl|genehmig|stimm|lehn|befürwort|bewillig)")


def credits_wrong_body(committee: str | None, text: str) -> bool:
    """Is a committee's vote told as the council's? Until 12/2026 the prompt
    spoke of decisions „des Oldenburger Stadtrats“, and 650 of the 15,994
    texts began that way although a committee had voted — some 80 of them
    called a development plan binding that the council had yet to adopt."""
    return bool(committee) and committee != "Rat" and bool(_COUNCIL_ACTS.match(text))


def _from_wording(decision: dict) -> bool:
    return len((decision.get("official_text") or "").strip()) >= MIN_WORDING_CHARS


def _prompt(decision: dict) -> tuple[str, str] | None:
    """System and user prompt — ``None`` when neither the wording nor the template says
    what the item was about."""
    note = outcome_note.note(decision.get("outcome"), decision.get("raw_result"))
    wording = (decision.get("official_text") or "").strip()
    head = {
        "title": (decision.get("title") or "(ohne Titel)").strip(),
        "committee": decision.get("committee") or "",
        "session_date": decision.get("session_date") or "",
    }
    if _from_wording(decision):
        system = prompts.get("simple_summary_system")
        result = note or _ADOPTED.get(decision.get("outcome") or "", "")
        user = prompts.render("simple_summary_user", **head, outcome_note=f"{result}\n\n" if result else "",
                              official_text=wording[:MAX_BESCHLUSS_CHARS])
    else:
        template = vorlagen.excerpt(decision.get("template_text") or "", None)
        if len(template) < MIN_TEMPLATE_CHARS:
            return None
        result = note or _ADOPTED.get(decision.get("outcome") or "", "ERGEBNIS: unbekannt")
        if "geändert" in (raw := (decision.get("raw_result") or "").lower()) and "ungeändert" not in raw:
            result += (" — MIT ÄNDERUNGEN gegenüber der Vorlage. Was geändert wurde, steht nur im "
                       "Beschlusstext; steht es dort nicht, schreib „in geänderter Fassung“.")
        system = prompts.get("simple_summary_template_system")
        user = prompts.render("simple_summary_template_user", **head, outcome_note=result,
                              official_text=wording or "(keiner)", template_text=template[:MAX_BESCHLUSS_CHARS])
    return system, user


def _ask(model: str, system: str, turns: list[dict[str, str]], **extra: Any) -> dict[str, Any] | None:
    """One answer as an object — ``None`` when the call failed."""
    try:
        resp = llm.chat_complete(
            model=model,
            response_format={"type": "json_object"},
            messages=[{"role": "system", "content": system}, *turns],
            _feature="simple_summary",
            _tarif="flex",
            _geduld=True,
            _ersatz=llm.ersatz_fuer(model),
            **extra,
        )
        return modell_json.objekt(resp.choices[0].message.content)
    except Exception:  # noqa: BLE001 — Aufrufer entscheidet über Retry beim nächsten Lauf
        return None


def _from_template(decision: dict, system: str, user: str) -> str | None:
    """Three tries, each held against the source before it counts. Of 91 texts
    read by hand the check found the ones nobody would notice: walls 1,622
    metres „high" instead of long, a committee's vote told as the council's.
    The next try is told what was wrong with the last."""
    extra: dict[str, Any] = {"max_tokens": 1200, "extra_body": {"reasoning": {"effort": "low"}}}
    task = [{"role": "user", "content": user}]
    fallback = ""
    for _ in range(3):
        data = _ask(TEMPLATE_MODEL, system, task, **extra)
        if data is None:
            return None
        text = modell_json.text(data, "einfach")
        if data.get("einfach") == "":
            return ""
        if not text or len(text) > MAX_TEMPLATE_SUMMARY_CHARS or not outcome_note.states_outcome(
                decision.get("outcome"), text) or credits_wrong_body(decision.get("committee"), text):
            continue
        check = _ask(TEMPLATE_MODEL, prompts.get("simple_summary_check_system"), [
            {"role": "user", "content": f"{user}\n\nKURZFASSUNG, die du prüfst:\n{text}"}], **extra)
        if check is None or not isinstance(check.get("fehler"), list):
            return None
        errors = check["fehler"]
        if not errors:
            if decision.get("outcome") != "noted" or not _NOTHING_DECIDED.search(text):
                return text
            fallback = text
            errors = ["Der Hinweis, dass nichts entschieden oder der Bericht zur Kenntnis genommen wurde, "
                      "ist überflüssig. Sag stattdessen mehr zum Inhalt."]
        task = [task[0], {"role": "assistant", "content": json.dumps({"einfach": text}, ensure_ascii=False)},
                {"role": "user", "content": prompts.render(
                    "simple_summary_retry_user", errors="\n".join(f"- {e}" for e in errors))}]
    return fallback


def generate_one(decision: dict) -> str | None:
    """Kurzfassung für einen Beschluss-Dict (id/title/official_text/committee/
    session_date/outcome/raw_result/template_text). ``None`` = LLM-Antwort
    unbrauchbar, der nächste Lauf versucht es wieder. ``""`` = the template
    does not say what the item was about, or no text held against it.
    The caller stores that: many old templates only point to an annex, and
    unstored they would fill every weekly batch, newest first, and nothing
    older would ever get its turn.

    Ist der Punkt abgelehnt, vertagt oder ohne Beschluss geblieben, ist
    ``official_text`` nur der Vorschlag — das Modell bekommt deshalb das
    Ergebnis dazu, und eine Antwort, die es nicht nennt, wird verworfen
    (:mod:`council.outcome_note`). Lieber keine Kurzfassung als eine, die
    einen abgelehnten Antrag als beschlossen erklärt."""
    outcome = decision.get("outcome")
    prompt = _prompt(decision)
    if not prompt:
        return ""
    system, user = prompt
    if not _from_wording(decision):
        return _from_template(decision, system, user)
    data = _ask(MODEL, system, [{"role": "user", "content": user}], max_tokens=400, temperature=0.3)
    if data is None:
        return None
    # Ein Array oder ein nackter String statt des Objekts ist „unbrauchbar",
    # kein Absturz des ganzen Nachtlaufs (council/modell_json.py).
    text = modell_json.text(data, "einfach")
    # Plausibilitäts-Leitplanken: leere oder ausufernde Antworten verwerfen.
    if not text or len(text) > 700:
        return None
    if not outcome_note.states_outcome(outcome, text) or credits_wrong_body(decision.get("committee"), text):
        return None
    return text
