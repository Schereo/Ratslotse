"""The page "Trends": what the council deals with more often, less often, again
and again — and how a single word fared since 2007.

The counting rules live in ``council/trends.py``, the queries in
``council/store_trends.py``; this module puts them into the shapes the page
reads. Nothing here is written by a language model.
"""
from __future__ import annotations

from collections import Counter
from collections.abc import Iterable
from datetime import date, timedelta
from statistics import median
from typing import Literal, cast

from council.matters import top_nummer
from council.store import CouncilStore
from council.store_trends import WORD_ROW_LIMIT
from council.topics import POLICY_FIELDS
from council.trends import (FIRST_YEAR, MIN_EVENING, NEW_WORDS, SUGGESTIONS, TOPICS, Word, field_of,
                            is_formal, minutes_between, months_back, movement, other_forms, short_title,
                            topics_of, windows)

from .antworten import (TrendDebate, TrendEvening, TrendField, TrendItem, TrendsOverview, TrendSubject,
                        TrendTopic, TrendVote, TrendWord, TrendWordItem, TrendWordItems)
from .faction_overview import PREVIOUS_BEGIN
from .majorities import short_committee

#: How far a topic has to be off what was expected (``council.trends.movement``).
_NOTABLE = 1.2
_MAX_RISING, _MAX_FALLING = 5, 3
_ITEMS_PER_TOPIC = 4
#: A share of fewer votes says more about chance than about the field.
_MIN_VOTES = 30
#: Policy fields a recurring place or project shows by name; the rest is one band.
_MAX_LAYERS, _MIN_LAYER = 3, 0.1

Source = Literal["agenda", "debate"]


class TooCommon(Exception):
    """The letters are in too many texts to follow them through the years."""


def _item(row: dict) -> TrendItem:
    return {"title": short_title(row["title"]), "date": row["day"],
            "committee": short_committee(row["committee"]), "ksinr": row["ksinr"],
            "item_number": row["item_number"]}


def _latest(rows: Iterable[dict], limit: int | None = None) -> list[TrendItem]:
    """The newest items, each subject once — it passes committee and council."""
    out: dict[str, TrendItem] = {}
    for r in rows:
        item = _item(r)
        out.setdefault(item["title"].replace("–", "-").lower(), item)
        if len(out) == limit:
            break
    return list(out.values())


def _movements(store: CouncilStore, today: date) -> tuple[list[TrendTopic], list[TrendTopic]]:
    spans = windows(today)
    held: list[set[int]] = [set() for _ in spans]
    hits: dict[str, list[set[int]]] = {t.label: [set() for _ in spans] for t in TOPICS}
    items: dict[str, list[dict]] = {t.label: [] for t in TOPICS}
    for r in store.trend_agenda(spans[0][0], spans[-1][1]):
        if is_formal(r["title"]):
            continue
        at = next(i for i, (after, until) in enumerate(spans) if after < r["day"] <= until)
        held[at].add(r["ksinr"])
        for t in topics_of(r["title"]):
            hits[t.label][at].add(r["ksinr"])
            items[t.label].append(r)
    sessions = [len(s) for s in held]
    moved = []
    for label, sets in hits.items():
        counts = [len(s) for s in sets]
        by = movement(counts, sessions)
        if abs(by) >= _NOTABLE:
            moved.append((by, label, counts))
    moved.sort(key=lambda m: (-abs(m[0]), m[1]))
    fields = {t.label: t.field for t in TOPICS}

    def rows(rising: bool, limit: int) -> list[TrendTopic]:
        chosen = [(label, counts) for by, label, counts in moved if (by > 0) == rising][:limit]
        return [{"label": label, "field": fields[label], "counts": counts, "now": counts[-1], "year_ago": counts[-3],
                 "items": _latest(items[label], _ITEMS_PER_TOPIC)} for label, counts in chosen]
    return rows(True, _MAX_RISING), rows(False, _MAX_FALLING)


def _fields(shares: list[dict]) -> list[TrendField]:
    rows: list[TrendField] = [
        {"field": s["field"], "label": POLICY_FIELDS[s["field"]][0], "votes": s["votes"], "divided": s["divided"]}
        for s in shares
        if s["field"] in POLICY_FIELDS and s["field"] != "sonstiges" and s["votes"] >= _MIN_VOTES]
    return sorted(rows, key=lambda r: (-r["divided"] / r["votes"], r["label"]))


def _debates(store: CouncilStore, since: str) -> list[TrendDebate]:
    rows = store.longest_debates(since, 6)
    ksinrs = {r["ksinr"] for r in rows}
    numbers = _agenda_numbers(store, ksinrs, since)
    fields = {(ksinr, top_nummer(number)): f for (ksinr, number), f in store.item_fields(ksinrs).items()}
    out: list[TrendDebate] = []
    for r in rows:
        key = (r["ksinr"], top_nummer(r["top"]))
        out.append({**_spoken(r, numbers.get(key)), "contributions": r["contributions"],
                    "speakers": r["speakers"], "field": fields.get(key)})
    return out


def _agenda_numbers(store: CouncilStore, ksinrs: set[int], since: str) -> dict[tuple[int, str], dict]:
    """``(session, bare number) -> agenda item``: the minutes write "6.1 Title",
    the agenda "Ö 6.1"."""
    after = (date.fromisoformat(since) - timedelta(days=1)).isoformat()
    return {(r["ksinr"], top_nummer(r["item_number"])): r
            for r in store.trend_agenda(after, "9999-12-31") if r["ksinr"] in ksinrs}


def _spoken(row: dict, found: dict | None) -> TrendItem:
    """An item as the minutes name it, with the agenda's own title where the
    number is known."""
    if found:
        return _item(found)
    title = (row["top"] or "").strip()
    number = top_nummer(title)
    return {"title": title[title.find(number) + len(number):].strip(" -–.") or title, "date": row["day"],
            "committee": short_committee(row["committee"]), "ksinr": row["ksinr"], "item_number": None}


def _evenings(store: CouncilStore) -> list[TrendEvening]:
    by_year: dict[int, list[tuple[int, str, int]]] = {}
    for r in store.council_evenings(FIRST_YEAR):
        n = minutes_between(r["session_start"], r["session_end"])
        if n is not None and n >= MIN_EVENING:
            by_year.setdefault(int(r["day"][:4]), []).append((n, r["day"], r["ksinr"]))
    out: list[TrendEvening] = []
    for year, rows in sorted(by_year.items()):
        longest = max(rows)
        out.append({"year": year, "minutes": round(median(n for n, _, _ in rows)), "sessions": len(rows),
                    "longest": {"minutes": longest[0], "date": longest[1], "ksinr": longest[2]}})
    return out


def _subjects(store: CouncilStore, last_year: int) -> list[TrendSubject]:
    out: list[TrendSubject] = []
    for r in store.subject_years(FIRST_YEAR, 8):
        weight: Counter[str] = Counter()
        for _, field, n in r["hits"]:
            if field in POLICY_FIELDS and field != "sonstiges":
                weight[field] += n
        own = [f for f, n in weight.most_common(_MAX_LAYERS) if n >= _MIN_LAYER * r["total"]]
        layers: dict[str | None, list[int]] = {f: [0] * (last_year - FIRST_YEAR + 1) for f in (*own, None)}
        for year, field, n in r["hits"]:
            layers[field if field in own else None][year - FIRST_YEAR] += n
        out.append({"slug": r["slug"], "name": r["name"], "total": r["total"], "years": r["years"],
                    "layers": [{"field": f, "counts": counts} for f, counts in layers.items() if any(counts)]})
    return out


def build(store: CouncilStore, today: date | None = None) -> TrendsOverview:
    today = today or date.today()
    rising, falling = _movements(store, today)
    shares = store.council_vote_shares(PREVIOUS_BEGIN)
    a_year = months_back(today, 12).isoformat()
    contested: list[TrendVote] = [
        {"decision_id": r["id"], "title": short_title(r["title"]), "no_votes": r["no_votes"], "date": r["day"]}
        for r in store.contested_decisions(a_year, 3)]
    return {
        "since": (date.fromisoformat(windows(today)[-1][0]) + timedelta(days=1)).isoformat(),
        "curve_ends": [until for _, until in windows(today)],
        "first_year": FIRST_YEAR,
        "last_year": today.year,
        "rising": rising,
        "falling": falling,
        "suggestions": [{"word": w, "field": field_of(w)} for w in SUGGESTIONS],
        "new_words": [{"year": y, "word": w, "field": f} for y, w, f in NEW_WORDS],
        "votes_since": PREVIOUS_BEGIN,
        "votes": sum(s["votes"] for s in shares),
        "divided": sum(s["divided"] for s in shares),
        "fields": _fields(shares),
        "contested": contested,
        "debates": _debates(store, a_year),
        "subjects": _subjects(store, today.year),
        "evenings": _evenings(store),
    }


# --- One word --------------------------------------------------------------------

def _rows(store: CouncilStore, word: Word, source: Source, today: date) -> list[dict]:
    rows = (store.agenda_like(word.like, FIRST_YEAR, today.isoformat()) if source == "agenda"
            else store.speeches_like(word.like, FIRST_YEAR))
    if len(rows) > WORD_ROW_LIMIT:
        raise TooCommon(word.text)
    return [r for r in rows if word.forms(r["text"])]


def word_history(store: CouncilStore, word: Word, today: date | None = None) -> TrendWord:
    """Per year: sessions with the word on the agenda, contributions that hold it."""
    today = today or date.today()
    agenda, debate = _rows(store, word, "agenda", today), _rows(store, word, "debate", today)
    sessions = Counter(year for year, _ in {(r["day"][:4], r["ksinr"]) for r in agenda})
    spoken = Counter(r["day"][:4] for r in debate)
    years = range(FIRST_YEAR, today.year + 1)
    return {"word": word.text, "field": field_of(word.text), "first_year": FIRST_YEAR,
            "agenda": [sessions[str(y)] for y in years],
            "debate": [spoken[str(y)] for y in years],
            "forms": other_forms(word, (r["text"] for r in agenda + debate)),
            "minutes_until": store.minutes_until()}


def word_items(store: CouncilStore, word: Word, source: Source, year: int,
               today: date | None = None) -> TrendWordItems:
    """The items behind one bar: agendas newest first and each subject once,
    debates by how often the word was said."""
    today = today or date.today()
    rows = [r for r in _rows(store, word, source, today) if r["day"][:4] == str(year)]
    items: list[TrendWordItem]
    if source == "agenda":
        latest = _latest({**r, "title": r["text"]} for r in rows)
        items = [cast(TrendWordItem, {**item, "contributions": None}) for item in latest]
    else:
        numbers = _agenda_numbers(store, {r["ksinr"] for r in rows}, f"{year}-01-01")
        said = Counter((r["ksinr"], r["top"]) for r in rows)
        first = {(r["ksinr"], r["top"]): r for r in reversed(rows)}
        items = [cast(TrendWordItem, {**_spoken(first[key], numbers.get((key[0], top_nummer(key[1])))),
                                      "contributions": n}) for key, n in said.most_common()]
    return {"word": word.text, "source": source, "year": year, "items": items}
