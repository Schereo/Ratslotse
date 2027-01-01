"""What the page of a topic (``/council/thema``) shows of its decisions.

A topic of the Alexanderstraße size carries 147 decisions, but the council only
dealt with 123 things: the same template goes through a committee and then the
council. The page lists **matters** (``council_matters``), each with its
stations, and puts the few decisions that mattered most on top.

Pure functions over the rows of ``CouncilStore.entity_detail`` — no database,
so web and app read the same grouping instead of building it twice.
"""
from __future__ import annotations

import re
from collections.abc import Mapping
from datetime import date
from typing import Any

from council.course import motion_stem, strip_applicant, strip_result
from council.importance import ist_ausgabe

#: Below this a topic fits on one screen: a "most important" block above it
#: would repeat half the list.
HIGHLIGHTS_FROM_MATTERS = 8
HIGHLIGHTS_MAX = 3
#: "Wichtige Beschlüsse seit 2020": the current year and the six before it.
HIGHLIGHT_YEARS = 6

#: Importance plus interest (0–100 each). Below it are appointments to
#: committees and the like; then the block stays away instead of filling up.
HIGHLIGHT_MIN_SCORE = 55
#: Two sentences, as long as they stay short; the first one is set large.
HIGHLIGHT_TEXT_MAX = 220

_VOTED = ("accepted", "rejected")

#: Comes back every year whatever happens. The importance score rates it high
#: (large sums, binding), so without this the VWG page led with two annual
#: accounts.
_ROUTINE_RE = re.compile(r"Jahresabschl|Lagebericht|Haushaltsplan|Wirtschaftsplan|\bEntlastung\b", re.IGNORECASE)

#: What the committee was asked to do, behind a dash at the end of the title.
#: On the page the outcome stands next to it and says what became of it.
_KIND_SUFFIX_RE = re.compile(
    r"\s+[-–—]\s+(?:mündlicher\s+)?(?:"
    r"(?:Antrag|Berichts?antrag|Beschlussantrag)(?:\s+mit\s+(?:mündlichem\s+)?Bericht\s+der\s+Verwaltung)?|"
    r"Berichte?(?:\s+der\s+Verwaltung)?|Beschluss(?:vorlage)?|Vorberatung|Kenntnisnahme|Sachstandsbericht)\s*$",
    re.IGNORECASE)

#: A full stop after these does not end a sentence ("27. Oktober", "z. B.").
_NO_END_RE = re.compile(
    r"(?:\b\d{1,3}|\b(?:[A-Za-zÄÖÜäöü]|bzw|ca|Co|Nr|St|Str|Dr|Prof|inkl|evtl|ggf|vgl|rd|sog|usw|Abs|Art|Mio|Mrd|Tsd))\.$")
_SENTENCE_GAP_RE = re.compile(r"(?<=[.!?])\s+(?=[A-ZÄÖÜ„\"0-9])")


def display_title(title: str | None) -> str:
    """The subject alone: without who moved it, what was asked for and the
    result the council info system appends. An empty rest falls back to the
    title as it is."""
    full = " ".join((title or "").split())
    text = strip_result(full)
    # The kind can stand behind the applicant or in front of it.
    for _ in range(2):
        text = strip_applicant(_KIND_SUFFIX_RE.sub("", text)).strip(" -–—;,")
    text = " ".join(text.split())
    return text if len(text) >= 4 else full


def split_sentences(text: str | None, n: int) -> tuple[str, str]:
    """``(the first n sentences, the rest)``."""
    clean = " ".join((text or "").split())
    ends: list[int] = []
    for m in _SENTENCE_GAP_RE.finditer(clean):
        if _NO_END_RE.search(clean[:m.start()]):
            continue
        ends.append(m.start())
        if len(ends) == n:
            return clean[:ends[-1]], clean[ends[-1]:].strip()
    return clean, ""


def is_routine(title: str | None) -> bool:
    return bool(_ROUTINE_RE.search(title or ""))


def _station_key(d: dict[str, Any]) -> tuple[str, bool, int]:
    # On a day when a committee and the council both met, the council was last.
    return (d.get("session_date") or "", d.get("committee") == "Rat", d["id"])


def matters(decisions: list[dict[str, Any]], matter_of: Mapping[int, int]) -> list[dict[str, Any]]:
    """The decisions grouped by matter, the one dealt with last first.

    ``decision_ids`` are the stations, oldest first. ``title`` and ``field``
    come from the last station — that is the one the row shows and opens.

    A motion without a template is a matter of its own in every session it is
    on (nothing but its title ties it together); its sender and date do."""
    groups: dict[int | str, list[dict[str, Any]]] = {}
    motions: dict[str, int | str] = {}
    for d in decisions:
        if d.get("kind") == "subvote":
            continue
        key: int | str = matter_of.get(d["id"], -d["id"])
        stem = motion_stem(d.get("title"))
        if stem:
            key = motions.setdefault(stem.lower(), key)
        groups.setdefault(key, []).append(d)
    out = []
    for stations in groups.values():
        stations.sort(key=_station_key)
        last = stations[-1]
        out.append((_station_key(last), {
            "decision_ids": [d["id"] for d in stations],
            "title": display_title(last.get("title")),
            "field": next((d["policy_field"] for d in reversed(stations) if d.get("policy_field")), None),
            # Totals of annual accounts and budgets are not what a decision costs.
            "amount_eur": max((d["amount_eur"] for d in stations if d.get("amount_eur")), default=None)
            if ist_ausgabe(last.get("title")) else None,
            "text": None,
        }))
    out.sort(key=lambda entry: entry[0], reverse=True)
    # A short list has room for what was decided; a long one has the
    # highlights for that, and 123 texts would only make it longer.
    if len(out) < HIGHLIGHTS_FROM_MATTERS:
        by_id = {d["id"]: d for d in decisions}
        for _, m in out:
            last = by_id[m["decision_ids"][-1]]
            m["text"] = split_sentences(last.get("simple_summary") or last.get("summary"), 2)[0] or None
    return [m for _, m in out]


def subject_area(title: str) -> str:
    """What two decisions share when they are about the same thing: the area in
    brackets ("Bebauungsplan 74 (Nadorster Straße/Hochheider Weg)" and the
    change of the land-use plan for it), otherwise the title."""
    area = re.search(r"\(([^()]{6,})\)", title)
    return (area.group(1) if area else title).lower()


def score(d: dict[str, Any]) -> int:
    return (d.get("importance") or 0) + (d.get("interest") or 0)


def _weight(d: dict[str, Any], words: list[str]) -> tuple[bool, bool, int, str]:
    """The council before the committees, a decision that names the topic
    before one that only touches it, then what the holdings rate it."""
    title = (d.get("title") or "").lower()
    return (d.get("committee") == "Rat", all(w in title for w in words),
            score(d), d.get("session_date") or "")


def highlights(decisions: list[dict[str, Any]], groups: list[dict[str, Any]], name: str,
               today: date) -> dict[str, Any] | None:
    """The decisions that mattered most, for a topic with a long list.

    Only what was voted on and has a short version: the block is made of its
    sentences. Recent years first; a topic that was settled long ago gets its
    decisions from the whole time instead (``since`` is then ``None``)."""
    if len(groups) < HIGHLIGHTS_FROM_MATTERS:
        return None
    by_id = {d["id"]: d for d in decisions}
    words = [w for w in re.split(r"[^\wäöüß]+", name.lower()) if len(w) >= 4] or [name.lower()]
    best = []
    for m in groups:
        voted = [by_id[i] for i in m["decision_ids"]
                 if by_id[i].get("outcome") in _VOTED and (by_id[i].get("simple_summary") or "").strip()
                 and score(by_id[i]) >= HIGHLIGHT_MIN_SCORE
                 and not is_routine(by_id[i].get("title"))]
        if voted:
            best.append(max(voted, key=lambda d: _weight(d, words)))
    since: int | None = today.year - HIGHLIGHT_YEARS
    recent = [d for d in best if (d.get("session_date") or "")[:4] >= str(since)]
    if len(recent) < 2:
        since, recent = None, best
    if len(recent) < 2:
        return None
    recent.sort(key=lambda d: _weight(d, words), reverse=True)
    items: list[dict[str, Any]] = []
    subjects: set[str] = set()
    for d in recent:
        title = display_title(d.get("title"))
        if subject_area(title) in subjects:
            continue
        subjects.add(subject_area(title))
        text = split_sentences(d["simple_summary"], 2)[0]
        if len(text) > HIGHLIGHT_TEXT_MAX:
            text = split_sentences(text, 1)[0]
        items.append({"decision_id": d["id"], "title": title, "text": text})
        if len(items) == HIGHLIGHTS_MAX:
            break
    return {"since": since, "items": items} if len(items) >= 2 else None


def intro(description: str | None) -> dict[str, str] | None:
    """The description, split after its first sentence: that one stands under
    the name of the topic, the rest opens on request."""
    lead, rest = split_sentences(description, 1)
    return {"lead": lead, "rest": rest} if lead else None
