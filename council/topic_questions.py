"""Start questions about the account's own topics, for the empty question page.

"Frag den Rat" opens with example questions (``council/example_questions.py``).
They are the same for everyone, and hardly anyone taps them: 9 of 117 questions
in the 90 days before 21.12.2026 came from a suggestion, while 18 of 29 active
accounts with a topic asked nothing at all in 30 days. A topic of one's own is
the better reason to ask — but only when there is something to say about it.

**Only topics with something fresh.** Two occasions, the first one wins:

* ``upcoming`` — an item of a coming session matches the topic (the rows behind
  "Steht an" on the topic cards).
* ``decided`` — the council or a committee accepted or rejected something on
  the topic within ``FRESH_DAYS``. Reports merely noted do not count: the
  question says "beschlossen".

**The question carries its subject.** Each entry names the agenda item or the
decision it was built from, and the client sends it along (``screen.refs``).
Without it the answer can contradict the line that was tapped. Measured on dev
on 21.12.2026: "Was steht zum Thema Tempo 30 als Nächstes an?" was answered
with "keine kommende Beratung" while the item stood on that day's agenda (it
had no template number). Attaching the item was not enough: 2 of 6 answers still
opened with "nichts gefunden". Since the prompt says that a coming item IS the
next consultation (``qa.gegenstand_regel``), 10 of 10 name it at once.
Decisions had the same flaw: "Grundsteuer" opened with December 2025 under a
line that said 26.10.2026. The prompt computes a "latest decision" of its own
for such questions; the attached one now takes that place.

**The wording is measured, not guessed.** "Was gibt es Neues zum Thema …?"
starts with a summary and then retells everything since 2011; for Grundsteuer
it missed the latest decision. "Was wurde zuletzt beschlossen?" starts with
the latest one. The name stands in front: any name fits grammatically, the eye
finds the topic first, and the question stays on one line of a phone ("Was
wurde zuletzt zum Thema Grundsteuer beschlossen?" did not). Whoever changes a
wording asks it on dev first (``scripts/frage_probe.py``).
"""
from __future__ import annotations

from collections.abc import Callable, Iterable, Mapping
from datetime import date, timedelta
from typing import Any

#: How old a decision may be. Minutes arrive weeks after the session, so 60
#: days would mostly show nothing (16 of 42 accounts, against 27 at 120 days).
FRESH_DAYS = 120

#: Longer names make a question nobody would ask, and the line is cut anyway.
#: On prod 3 of 244 topic names are longer.
MAX_NAME = 34

#: The clients show two and move on with every visit.
MAX_QUESTIONS = 8

UPCOMING = "{name}: Was steht als Nächstes an?"
DECIDED = "{name}: Was wurde zuletzt beschlossen?"


def build(topics: Iterable[tuple[int, str]],
          upcoming: Mapping[int, list[dict[str, Any]]],
          decisions: Mapping[int, list[dict[str, Any]]],
          is_place: Callable[[str], bool],
          today: date | None = None) -> list[dict[str, Any]]:
    """One question per topic that has something fresh: coming sessions first
    (the nearest on top), then decisions (the latest on top).

    ``is_place`` says whether a name is a place of the catalogue. Such topics
    get no ``decided`` question: the pipeline answers "zuletzt" plus a place
    with one sentence and no model (``qa.latest_place_answer``), which is right
    but no reason to tap.
    """
    cutoff = ((today or date.today()) - timedelta(days=FRESH_DAYS)).isoformat()
    ahead: list[dict[str, Any]] = []
    behind: list[dict[str, Any]] = []
    for topic_id, raw in topics:
        name = " ".join((raw or "").split())
        if not name or len(name) > MAX_NAME:
            continue
        items = upcoming.get(topic_id) or []
        if items:
            nearest = min(items, key=lambda p: p.get("session_date") or "9999")
            ahead.append({
                "topic_id": topic_id, "kind": "upcoming",
                "question": UPCOMING.format(name=name),
                "session_date": nearest["session_date"], "committee": nearest.get("committee") or "",
                "ksinr": nearest["ksinr"], "item_number": nearest["item_number"], "decision_id": None,
            })
            continue
        fresh = [d for d in decisions.get(topic_id) or []
                 if d.get("outcome") in ("accepted", "rejected") and (d.get("session_date") or "") >= cutoff]
        if not fresh or is_place(name):
            continue
        # The council decides on the same evening as its committees: on the
        # same day the plenary's word counts.
        latest = max(fresh, key=lambda d: (d["session_date"], d.get("committee") == "Rat"))
        behind.append({
            "topic_id": topic_id, "kind": "decided",
            "question": DECIDED.format(name=name),
            "session_date": latest["session_date"], "committee": latest.get("committee") or "",
            "ksinr": None, "item_number": None, "decision_id": latest["id"],
        })
    ahead.sort(key=lambda q: q["session_date"])
    behind.sort(key=lambda q: q["session_date"], reverse=True)
    return (ahead + behind)[:MAX_QUESTIONS]
