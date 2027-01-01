"""The page "Trends": what the council deals with more often, less often, again
and again — and how a single word fared since 2007.

The counting rules live in ``council/trends.py``, the queries in
``council/store_trends.py``; this module puts them into the shapes the page
reads. Everything is counted; only the short texts of the piles come from a
language model, stored with their decision.
"""
from __future__ import annotations

import re
from collections import Counter, defaultdict
from collections.abc import Iterable
from datetime import date, timedelta
from statistics import median
from typing import Literal, cast

from council.matters import top_nummer
from council.store import CouncilStore
from council.store_trends import WORD_ROW_LIMIT
from council.topics import POLICY_FIELDS
from council.trends import (FIRST_YEAR, MIN_EVENING, NEW_WORDS, SECOND_TRIES, SUGGESTIONS, TOPICS, WORD_CHANGES, Word,
                            ahead_since, council_and_committee, count_changes, field_of, is_formal, lead_and_condition, main_rows, minutes_between, months_back, movement, other_forms,
                            parse_word, piles, says_nothing, short_title, subject_key, topics_of, windows)

from .antworten import (TrendDebate, TrendDecision, TrendEvening, TrendField, TrendFollows, TrendItem, TrendNewWord,
                        TrendPile, TrendSecondTry, TrendSheet, TrendsOverview, TrendSubject, TrendTopic, TrendTopicLink,
                        TrendTurn, TrendVoice, TrendVote, TrendWord, TrendWordChange, TrendWordItem, TrendWordItems, TrendWordSession,
                        TrendWordStart)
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
#: Subjects named for one point of a curve, decisions listed for one field.
_NAMED, _LATEST_DIVIDED = 2, 3
#: From so many decisions on the page of a place or project tells more than the
#: decision that leads there.
_TOPIC_FROM = 5

Source = Literal["agenda", "debate"]


class TooCommon(Exception):
    """The letters are in too many texts to follow them through the years."""


def _item(row: dict) -> TrendItem:
    return {"title": short_title(row["title"]), "date": row["day"],
            "committee": short_committee(row["committee"]), "ksinr": row["ksinr"],
            "item_number": row["item_number"]}


def _session(item: TrendItem) -> TrendWordSession:
    return {"date": item["date"], "committee": item["committee"], "ksinr": item["ksinr"],
            "item_number": item["item_number"]}


def _decision(row: dict) -> TrendDecision:
    return {"decision_id": row["id"], "title": short_title(row["title"]), "date": row["day"]}


def _latest(rows: Iterable[dict], limit: int | None = None) -> list[TrendItem]:
    """The newest items, each subject once — it passes committee and council."""
    out: dict[str, TrendItem] = {}
    for r in rows:
        item = _item(r)
        out.setdefault(subject_key(item["title"]), item)
        if len(out) == limit:
            break
    return list(out.values())


def _movements(store: CouncilStore, today: date) -> tuple[list[TrendTopic], list[TrendTopic]]:
    spans = windows(today)
    held: list[set[int]] = [set() for _ in spans]
    hits: dict[str, list[set[int]]] = {t.label: [set() for _ in spans] for t in TOPICS}
    items: dict[str, list[dict]] = {t.label: [] for t in TOPICS}
    stood: dict[str, list[list[dict]]] = {t.label: [[] for _ in spans] for t in TOPICS}
    for r in store.trend_agenda(spans[0][0], spans[-1][1]):
        if is_formal(r["title"]):
            continue
        at = next(i for i, (after, until) in enumerate(spans) if after < r["day"] <= until)
        held[at].add(r["ksinr"])
        for t in topics_of(r["title"]):
            hits[t.label][at].add(r["ksinr"])
            items[t.label].append(r)
            stood[t.label][at].append(r)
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
                 "subjects": [[_item(r) for r in main_rows(span, _NAMED)] for span in stood[label]],
                 "items": _latest(items[label], _ITEMS_PER_TOPIC)} for label, counts in chosen]
    return rows(True, _MAX_RISING), rows(False, _MAX_FALLING)


def _fields(shares: list[dict], divided: list[dict]) -> list[TrendField]:
    latest: defaultdict[str, list[TrendDecision]] = defaultdict(list)
    for d in divided:
        if len(latest[d["field"]]) < _LATEST_DIVIDED:
            latest[d["field"]].append(_decision(d))
    rows: list[TrendField] = [
        {"field": s["field"], "label": POLICY_FIELDS[s["field"]][0], "votes": s["votes"], "divided": s["divided"],
         "latest": latest[s["field"]]}
        for s in shares
        if s["field"] in POLICY_FIELDS and s["field"] != "sonstiges" and s["votes"] >= _MIN_VOTES]
    return sorted(rows, key=lambda r: (-r["divided"] / r["votes"], r["label"]))


def _debates(store: CouncilStore, since: str) -> list[TrendDebate]:
    rows = store.longest_debates(since, 6)
    ksinrs = {r["ksinr"] for r in rows}
    numbers = _agenda_numbers(store, ksinrs)
    results = {(ksinr, top_nummer(number)): r for (ksinr, number), r in store.item_results(ksinrs).items()}
    out: list[TrendDebate] = []
    for r in rows:
        key = (r["ksinr"], top_nummer(r["top"]))
        result = results.get(key, {})
        out.append({**_spoken(r, numbers.get(key)), "contributions": r["contributions"],
                    "speakers": r["speakers"], "per_speaker": store.speaker_counts(r["ksinr"], r["top"]),
                    "field": result.get("field"), "outcome": result.get("outcome")})
    return out


def _agenda_numbers(store: CouncilStore, ksinrs: set[int]) -> dict[tuple[int, str], dict]:
    """``(session, bare number) -> agenda item``: the minutes write "6.1 Title",
    the agenda "Ö 6.1"."""
    return {(r["ksinr"], top_nummer(r["item_number"])): r for r in store.session_agendas(ksinrs)}


def _spoken(row: dict, found: dict | None) -> TrendItem:
    """An item as the minutes name it, with the agenda's own title where the
    number is known."""
    if found:
        return _item(found)
    title = (row["top"] or "").strip()
    number = top_nummer(title)
    return {"title": title[title.find(number) + len(number):].strip(" -–.") or title, "date": row["day"],
            "committee": short_committee(row["committee"]), "ksinr": row["ksinr"], "item_number": None}


def _new_words(store: CouncilStore) -> list[TrendNewWord]:
    """The new words and the session in which each came up first."""
    out: list[TrendNewWord] = []
    for year, text, field in NEW_WORDS:
        word = cast(Word, parse_word(text))
        until = f"{year}-12-31"
        rows = [r for r in (*store.agenda_with(word.like, word.glob, year, until), *store.speeches_with(word.like, word.glob, year, until))
                if word.forms(r["text"])]
        first = min(rows, key=lambda r: r["day"], default=None)
        out.append({"year": year, "word": text, "field": field, "first_date": first["day"] if first else None,
                    "first_committee": short_committee(first["committee"]) if first else None})
    return out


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


def _example(titles: Iterable[str]) -> str | None:
    return next((short_title(r["title"]) for r in main_rows({"title": t} for t in titles)), None)


def _subjects(store: CouncilStore, last_year: int) -> list[TrendSubject]:
    out: list[TrendSubject] = []
    subjects = store.subject_years(FIRST_YEAR, 8)
    decided: defaultdict[tuple[str, int], list[dict]] = defaultdict(list)
    for d in store.subject_titles((r["slug"] for r in subjects), FIRST_YEAR):
        decided[d["slug"], d["year"]].append(d)
    for r in subjects:
        weight: Counter[str] = Counter()
        for _, field, n in r["hits"]:
            if field in POLICY_FIELDS and field != "sonstiges":
                weight[field] += n
        own = [f for f, n in weight.most_common(_MAX_LAYERS) if n >= _MIN_LAYER * r["total"]]
        layers: dict[str | None, list[int]] = {f: [0] * (last_year - FIRST_YEAR + 1) for f in (*own, None)}
        totals: Counter[str | None] = Counter()
        for year, field, n in r["hits"]:
            layer = field if field in own else None
            totals[layer] += n
            if FIRST_YEAR <= year <= last_year:
                layers[layer][year - FIRST_YEAR] += n
        out.append({"slug": r["slug"], "name": r["name"], "total": r["total"], "years": r["years"],
                    "examples": [next(map(_decision, main_rows(decided[r["slug"], y])), None)
                                 for y in range(FIRST_YEAR, last_year + 1)],
                    "layers": [{"field": f, "counts": counts, "total": totals[f]} for f, counts in layers.items() if totals[f]]})
    return out


def _voice(row: dict) -> TrendVoice:
    return {"decision_id": row["id"], "date": row["day"], "committee": short_committee(row.get("committee", "Rat")),
            "outcome": row["outcome"]}


def _follows(store: CouncilStore) -> TrendFollows | None:
    pairs = council_and_committee(store.template_votes())
    if not pairs:
        return None
    both = Counter(council["outcome"] for committee, council in pairs if committee["outcome"] == council["outcome"])
    turns: list[TrendTurn] = [
        {"title": short_title(council["title"]).strip("„“"), "committee": _voice(committee), "council": _voice(council)}
        for committee, council in reversed(pairs) if committee["outcome"] != council["outcome"]]
    return {"since_year": int(pairs[0][1]["day"][:4]), "templates": len(pairs), "accepted": both["accepted"],
            "rejected": both["rejected"], "turns": turns}


def _second_tries(store: CouncilStore) -> list[TrendSecondTry]:
    found = store.decisions_at(at for t in SECOND_TRIES for at in (t.rejected, t.accepted))
    # Where minutes read again say something else, the matter is gone rather than wrong.
    return [{"title": t.title, "note": t.note, "rejected": _voice(found[t.rejected]), "accepted": _voice(found[t.accepted])}
            for t in SECOND_TRIES
            if found.get(t.rejected, {}).get("outcome") == "rejected" and found.get(t.accepted, {}).get("outcome") == "accepted"]


#: The minutes are 60 MB of text; they change a few times a week, the page is
#: put together anew after every write to the database.
_counted: dict[tuple[tuple[str, int, str], int], list[TrendWordChange]] = {}


def _word_changes(store: CouncilStore, last_year: int) -> list[TrendWordChange]:
    key = store.minutes_state(), last_year
    known = _counted.get(key)
    if known is None:
        counts = count_changes(store.minutes_texts(FIRST_YEAR), range(FIRST_YEAR, last_year + 1))
        known = []
        for (old, new), (before, after) in zip(WORD_CHANGES, counts, strict=True):
            since = ahead_since(before, after)
            known.append({"before": old.text, "after": new.text, "before_counts": before, "after_counts": after,
                          "since": None if since is None else FIRST_YEAR + since})
        known.sort(key=lambda c: c["since"] or last_year + 1)
        _counted.clear()
        _counted[key] = known
    return known


def _piles(store: CouncilStore, since: str) -> list[TrendPile]:
    rows = store.voted_decisions(since)
    chosen = piles(rows, store.matter_by_decision([r["id"] for r in rows]))
    titles = {d["id"]: d["title"].lower() for pile in chosen.values() for d in pile}
    topics: dict[int, TrendTopicLink] = {}
    for t in store.subjects_of(titles, _TOPIC_FROM):
        # A street that is only on the map of the matter leads astray.
        if all(w in titles[t["decision_id"]] for w in re.findall(r"\w{4,}", t["name"].lower())):
            topics.setdefault(t["decision_id"], {"slug": t["slug"], "name": t["name"]})

    def sheet(d: dict) -> TrendSheet:
        text, condition = lead_and_condition(d["simple_summary"])
        title = short_title(d["title"])
        return {"decision_id": d["id"], "title": title, "date": d["session_date"],
                "committee": short_committee(d["committee"]), "outcome": d["outcome"], "vote": d["vote"], "no_votes": d["no_votes"],
                "text": title if says_nothing(text) else text, "condition": condition, "topic": topics.get(d["id"])}
    return [{"field": field, "label": POLICY_FIELDS[field][0], "sheets": [sheet(d) for d in pile]}
            for field, pile in chosen.items() if field in POLICY_FIELDS]


def word_start(store: CouncilStore, today: date | None = None) -> TrendWordStart:
    """The word search as it opens — also for guests (page ``/analyse``)."""
    return {
        "suggestions": [{"word": w, "field": field_of(w)} for w in SUGGESTIONS],
        "first_word": word_history(store, cast(Word, parse_word(SUGGESTIONS[0])), today),
        "new_words": _new_words(store),
    }


def last_counted_year(today: date) -> int:
    """The year the curves of absolute counts end with. The running year only
    joins at half-time: in January it holds nothing yet, and every curve would
    fall to 0 at its right end."""
    return today.year if today.month >= 7 else today.year - 1


def build(store: CouncilStore, today: date | None = None) -> TrendsOverview:
    today = today or date.today()
    last_year = last_counted_year(today)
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
        "last_year": last_year,
        "rising": rising,
        "falling": falling,
        **word_start(store, today),
        "votes_since": PREVIOUS_BEGIN,
        "votes": sum(s["votes"] for s in shares),
        "divided": sum(s["divided"] for s in shares),
        "fields": _fields(shares, store.divided_decisions(PREVIOUS_BEGIN)),
        "contested": contested,
        "debates": _debates(store, a_year),
        "subjects": _subjects(store, last_year),
        "evenings": _evenings(store),
        "follows": _follows(store),
        "second_tries": _second_tries(store),
        "word_changes": _word_changes(store, last_year),
        "piles": _piles(store, a_year),
    }


# --- One word --------------------------------------------------------------------

def _rows(store: CouncilStore, word: Word, source: Source, today: date) -> list[dict]:
    rows = (store.agenda_with(word.like, word.glob, FIRST_YEAR, today.isoformat()) if source == "agenda"
            else store.speeches_with(word.like, word.glob, FIRST_YEAR))
    if len(rows) > WORD_ROW_LIMIT:
        raise TooCommon(word.text)
    return [r for r in rows if word.forms(r["text"])]


def word_history(store: CouncilStore, word: Word, today: date | None = None) -> TrendWord:
    """Per year: sessions with the word on the agenda, contributions that hold it."""
    today = today or date.today()
    agenda, debate = _rows(store, word, "agenda", today), _rows(store, word, "debate", today)
    sessions = Counter(year for year, _ in {(r["day"][:4], r["ksinr"]) for r in agenda})
    spoken = Counter(r["day"][:4] for r in debate)
    on_agenda: defaultdict[str, list[str]] = defaultdict(list)
    for r in agenda:
        on_agenda[r["day"][:4]].append(r["text"])
    in_debate: defaultdict[str, list[str]] = defaultdict(list)
    numbers = _agenda_numbers(store, {r["ksinr"] for r in debate})
    for r in debate:
        in_debate[r["day"][:4]].append(_spoken(r, numbers.get((r["ksinr"], top_nummer(r["top"]))))["title"])
    # The running year joins with its first session; until then every word would
    # end on an empty 2027.
    years = range(FIRST_YEAR, today.year + (1 if store.sessions_between(f"{today.year}-01-01", today.isoformat()) else 0))
    return {"word": word.text, "field": field_of(word.text), "first_year": FIRST_YEAR,
            "agenda": [sessions[str(y)] for y in years],
            "debate": [spoken[str(y)] for y in years],
            "agenda_examples": [_example(on_agenda[str(y)]) for y in years],
            "debate_examples": [_example(in_debate[str(y)]) for y in years],
            "forms": other_forms(word, (r["text"] for r in agenda + debate)),
            "minutes_until": store.minutes_until()}


def word_items(store: CouncilStore, word: Word, source: Source, year: int,
               today: date | None = None) -> TrendWordItems:
    """The items behind one bar: agendas newest first, each subject once with
    every session it stood in; debates by how often the word was said."""
    today = today or date.today()
    rows = [r for r in _rows(store, word, source, today) if r["day"][:4] == str(year)]
    items: list[TrendWordItem]
    if source == "agenda":
        by_subject: dict[str, TrendWordItem] = {}
        for r in rows:
            item = _item({**r, "title": r["text"]})
            own = by_subject.setdefault(subject_key(item["title"]),
                                        cast(TrendWordItem, {**item, "contributions": None, "sessions": []}))
            if all(s["ksinr"] != item["ksinr"] for s in own["sessions"]):
                own["sessions"].append(_session(item))
        items = list(by_subject.values())
    else:
        numbers = _agenda_numbers(store, {r["ksinr"] for r in rows})
        said = Counter((r["ksinr"], r["top"]) for r in rows)
        first = {(r["ksinr"], r["top"]): r for r in reversed(rows)}
        items = []
        for key, n in said.most_common():
            item = _spoken(first[key], numbers.get((key[0], top_nummer(key[1]))))
            items.append(cast(TrendWordItem, {**item, "contributions": n, "sessions": [_session(item)]}))
    return {"word": word.text, "source": source, "year": year, "items": items}
