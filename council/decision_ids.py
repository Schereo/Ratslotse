"""Stable decision ids: which stored decision a newly read one is, and what
becomes of an id whose row goes away.

A decision id is public. It stands in shared links, in mails, in saved answers
and in the index of every search engine. Until 12/2026 reading a session's
minutes again deleted all its decisions and inserted them anew, so every id of
the session led nowhere afterwards (64 of them on 23. and 27.12.2026).

Two halves:

* ``match`` pairs the decisions of a session before and after a new reading;
  ``save_protocol`` keeps the id of every pair.
* ``retire`` is the ONLY way a decision row is deleted. It clears what hangs on
  the id and leaves a row in ``council_decision_redirects``: ``new_id`` is the
  successor, ``NULL`` means gone for good. Deleted by hand without it, an id is
  simply unknown.

``new_id`` never points at a retired id: ``record`` rewrites older rows when
their successor is retired in turn, so one lookup is always enough.
"""
from __future__ import annotations

import re
import sqlite3
from collections import defaultdict
from collections.abc import Callable, Hashable, Iterable, Mapping, Sequence
from datetime import datetime

#: What the pipeline derives from a decision's text. Emptied when the text
#: changes, so that the next run computes it again.
DERIVED_COLUMNS = (
    "policy_field", "policy_tags", "summary", "seo_title", "seo_description", "amount_eur",
    "importance", "simple_summary", "interest", "interest_reason", "impact", "impact_reason",
    "deviation", "official_text_exact")

#: Derived rows the pipeline would not renew by itself: it asks "is there a row
#: already?". Embeddings, places and district reviews compare a hash of the text
#: and need no help.
DERIVED_TABLES = ("council_goal_links", "council_entity_obs", "council_entity_scanned")

#: The columns whose change makes the derived ones wrong.
TEXT_COLUMNS = ("title", "official_text", "outcome", "vote", "no_votes", "abstentions", "template_number")

#: Rows that move to the successor instead of being deleted: nothing builds
#: them again (the find of a day that is over).
_MOVED = ("council_daily_finds",)

#: Tables where the decision is only a link on a row of its own (the budget's
#: supplementary approvals): the link goes, the row stays.
_UNLINKED = ("council_supplementary_approvals",)

_NUMBER = re.compile(r"\d+(?:\.\d+)*")
#: "(CDU-Fraktion vom 02.03.2023)", also cut off before the closing bracket.
_MOTION_BY = re.compile(r"\s*\([^()]*\bvom\s+\d{1,2}\.\d{1,2}\.\d{2,4}[^()]*\)?\s*$")
_TRAILER = re.compile(r"\s*[-–]\s*(?:Bericht|Beschluss|Beschlussantrag)\s*$", re.I)


def _norm(title: str | None) -> str:
    return re.sub(r"[\W_]+", " ", (title or "").casefold()).strip()


def _core(title: str | None) -> str:
    """The title without "- Bericht" and without who asked for it."""
    text, before = title or "", None
    while text != before:
        before, text = text, _TRAILER.sub("", _MOTION_BY.sub("", text))
    return _norm(text) or _norm(title)


def _item(number: str | None) -> str:
    """"Ö 9" and "9" are the same item."""
    m = _NUMBER.search(number or "")
    return m.group(0) if m else _norm(number)


def _template(number: str | None) -> str:
    """"15/0288/1" → "15/0288": a later version is the same business."""
    return "/".join((number or "").split("/")[:2]).strip()


def _same_business(a: Mapping, b: Mapping) -> bool:
    """Two different templates are two decisions, however alike the titles."""
    x, y = _template(a["template_number"]), _template(b["template_number"])
    return not x or not y or x == y


_Key = Callable[[Mapping], Hashable]
_TITLE: _Key = lambda r: _norm(r["title"])  # noqa: E731
_CORE: _Key = lambda r: _core(r["title"])  # noqa: E731
_TEMPLATE: _Key = lambda r: _template(r["template_number"])  # noqa: E731


def _groups(rows: Sequence[Mapping], indexes: Iterable[int], key: _Key) -> dict[Hashable, list[int]]:
    out: dict[Hashable, list[int]] = defaultdict(list)
    for i in indexes:
        if k := key(rows[i]):
            out[k].append(i)
    return out


def match(old: Sequence[Mapping], new: Sequence[Mapping]) -> dict[int, int]:
    """``{index in new: id in old}`` for the decisions of ONE session.

    Both sides carry ``kind``, ``parent_item``, ``item_number``, ``title`` and
    ``template_number``, in the order of the minutes. First the same item with
    the same title; then a title or template that is left exactly once on both
    sides. Whatever stays ambiguous stays unpaired: a wrong pair would put one
    decision under the address of another."""
    pairs: dict[int, int] = {}      # index in new → index in old
    free_old = [i for i, r in enumerate(old) if r["kind"] == "decision"]
    free_new = [i for i, r in enumerate(new) if r["kind"] == "decision"]

    def take(found: Iterable[tuple[int, int]]) -> None:
        for n, o in found:
            pairs[n] = o
            free_new.remove(n)
            free_old.remove(o)

    def unique(key: _Key) -> list[tuple[int, int]]:
        theirs = _groups(old, free_old, key)
        return [(mine[0], theirs[k][0]) for k, mine in _groups(new, free_new, key).items()
                if len(mine) == 1 and len(theirs.get(k, ())) == 1
                and _same_business(old[theirs[k][0]], new[mine[0]])]

    def item_and_title(r: Mapping) -> Hashable:
        return (_item(r["item_number"]), _norm(r["title"])) if _norm(r["title"]) else None

    # One item can carry the same title twice; the order tells them apart.
    theirs = _groups(old, free_old, item_and_title)
    take([pair for k, mine in _groups(new, free_new, item_and_title).items()
          for pair in zip(mine, theirs.get(k, ()))])
    take(unique(lambda r: (_item(r["item_number"]), _core(r["title"])) if _core(r["title"]) else None))
    for key in (_TITLE, _CORE, _TEMPLATE):
        take(unique(key))

    # A vote on an amendment belongs to its item, wherever that stands now.
    moved = {_item(old[o]["item_number"]): _item(new[n]["item_number"]) for n, o in pairs.items()}

    def amendments(rows: Sequence[Mapping], places: Mapping[str, str]) -> dict[Hashable, list[int]]:
        def key(r: Mapping) -> Hashable:
            place = _item(r["parent_item"] or r["item_number"])
            return (places.get(place, place), _norm(r["title"])) if _norm(r["title"]) else None
        return _groups(rows, [i for i, r in enumerate(rows) if r["kind"] == "subvote"], key)

    votes = amendments(old, moved)
    for k, mine in amendments(new, {}).items():
        pairs.update(zip(mine, votes.get(k, ())))
    return {n: old[o]["id"] for n, o in pairs.items()}


def successor(row: Mapping, now: Sequence[Mapping]) -> int | None:
    """The decision that took over from ``row``, a duplicate the new reading no
    longer has. ``now`` are the session's decisions with their ids."""
    if row["kind"] != "decision":
        return None
    for key in (_TITLE, _CORE, _TEMPLATE):
        found = [r["id"] for r in now if r["kind"] == "decision" and key(row)
                 and key(r) == key(row) and _same_business(row, r)]
        if found:
            return found[0] if len(found) == 1 else None
    return None


# ---- the table ---------------------------------------------------------------

def _chunks(ids: Iterable[int], size: int = 500) -> Iterable[list[int]]:
    ids = list(ids)
    for i in range(0, len(ids), size):
        yield ids[i:i + size]


def _marks(ids: Sequence) -> str:
    return ",".join("?" * len(ids))


def resolve(conn: sqlite3.Connection, ids: Iterable[int]) -> dict[int, int | None]:
    """The retired ones among ``ids`` with their successor (``None``: gone)."""
    out: dict[int, int | None] = {}
    for part in _chunks(set(ids)):
        out.update((r[0], r[1]) for r in conn.execute(
            f"SELECT old_id, new_id FROM council_decision_redirects WHERE old_id IN ({_marks(part)})", part))
    return out


def existing(conn: sqlite3.Connection, ids: Iterable[int]) -> set[int]:
    out: set[int] = set()
    for part in _chunks(set(ids)):
        out |= {r[0] for r in conn.execute(
            f"SELECT id FROM council_decisions WHERE id IN ({_marks(part)})", part)}
    return out


def record(conn: sqlite3.Connection, retired: Mapping[int, int | None]) -> None:
    """Note where retired ids lead. Runs inside the caller's transaction."""
    now = datetime.utcnow().isoformat(timespec="seconds")
    for old, new in retired.items():
        while new is not None and new in retired:
            if new == old:
                raise ValueError(f"decision {old} would lead to itself")
            new = retired[new]
        conn.execute("UPDATE council_decision_redirects SET new_id = ? WHERE new_id = ?", (new, old))
        conn.execute(
            "INSERT INTO council_decision_redirects (old_id, new_id, created_at) VALUES (?, ?, ?) "
            "ON CONFLICT(old_id) DO UPDATE SET new_id = excluded.new_id", (old, new, now))


# ---- what hangs on an id -----------------------------------------------------

def tables(conn: sqlite3.Connection) -> list[tuple[str, list[str]]]:
    """Every ordinary table with its columns (without the search index)."""
    return [(name, [r[1] for r in conn.execute(f"PRAGMA table_info('{name}')")])
            for (name,) in conn.execute(
                "SELECT name FROM sqlite_master WHERE type = 'table' ORDER BY name").fetchall()
            if "_fts" not in name and not name.startswith("sqlite_")]


def _references(conn: sqlite3.Connection) -> Iterable[tuple[str, str, str]]:
    """``(table, column, condition)`` for everything that names a decision.

    Found by the column, not from a list, so a new table is covered at once:
    ``decision_id``, ``neighbor_id`` (the other direction of the similarities)
    and ``item_type``/``item_id`` (matters and mentions)."""
    for name, columns in tables(conn):
        for column in ("decision_id", "neighbor_id"):
            if column in columns:
                yield name, column, ""
        if "item_type" in columns and "item_id" in columns:
            yield name, "item_id", " AND item_type = 'decision'"


def delete_references(conn: sqlite3.Connection, ids: Sequence[int]) -> dict[str, int]:
    """Clear everything that hangs on these ids. ``{table: rows}``. Works on
    both databases; the decisions themselves stay."""
    counted: dict[str, int] = defaultdict(int)
    for name, column, only in list(_references(conn)):
        verb = f"UPDATE '{name}' SET {column} = NULL" if name in _UNLINKED else f"DELETE FROM '{name}'"
        for part in _chunks(ids):
            counted[name] += conn.execute(f"{verb} WHERE {column} IN ({_marks(part)}){only}", part).rowcount
    return {name: n for name, n in counted.items() if n}


def orphans(conn: sqlite3.Connection) -> dict[str, set[int]]:
    """Ids of decisions that no longer exist, per table that still names them."""
    alive = {r[0] for r in conn.execute("SELECT id FROM council_decisions")}
    out: dict[str, set[int]] = defaultdict(set)
    for name, column, only in list(_references(conn)):
        out[name] |= {r[0] for r in conn.execute(
            f"SELECT DISTINCT {column} FROM '{name}' WHERE {column} IS NOT NULL{only}")} - alive
    return {name: ids for name, ids in out.items() if ids}


def move_references(conn: sqlite3.Connection, retired: Mapping[int, int | None]) -> None:
    """Hand over what nothing would build again."""
    present = {name for name, _ in tables(conn)}
    pairs = [(new, old) for old, new in retired.items() if new is not None]
    for name in _MOVED:
        if name in present:
            conn.executemany(f"UPDATE '{name}' SET decision_id = ? WHERE decision_id = ?", pairs)


def retire(conn: sqlite3.Connection, retired: Mapping[int, int | None]) -> dict[str, int]:
    """Delete decisions for good: ``{id: successor or None}``.

    Returns the dependent rows cleared per table. Runs inside the caller's
    transaction; whoever deletes outside a protocol run rebuilds the search
    index afterwards (``CouncilStore.rebuild_fts``)."""
    if not retired:
        return {}
    move_references(conn, retired)
    counted = delete_references(conn, list(retired))
    for part in _chunks(retired):
        conn.execute(f"DELETE FROM council_decisions WHERE id IN ({_marks(part)})", part)
    record(conn, retired)
    return counted


# ---- saved answers -----------------------------------------------------------

#: Shown for a source whose decision was removed for good. No title: some were
#: removed because they were never meant to be public.
GONE_TITLE = "Beschluss nicht mehr verfügbar"


def current_sources(conn: sqlite3.Connection, sources: list[dict]) -> list[dict]:
    """The sources of a saved answer with the address they have today.

    ``id`` stays: the footnotes in the text name it. A source whose decision
    moved gets ``link_id``, the id to link to. ``gone`` means: show it without
    a link. An id nobody recorded keeps its title and loses only the link."""
    ids = [s["id"] for s in sources if isinstance(s.get("id"), int)]
    missing = set(ids) - existing(conn, ids)
    if not missing:
        return sources
    known = resolve(conn, missing)
    out = []
    for s in sources:
        if s.get("id") not in missing:
            out.append(s)
        elif s["id"] in known and known[s["id"]] is None:
            out.append({"id": s["id"], "title": GONE_TITLE, "summary": None, "policy_field": None,
                        "outcome": None, "session_date": s.get("session_date") or "",
                        "committee": s.get("committee") or "", "gone": True})
        else:
            out.append({**s, "link_id": known[s["id"]]} if s["id"] in known else {**s, "gone": True})
    return out


def current_answer(conn: sqlite3.Connection, answer: dict) -> dict:
    """``current_sources`` for everything a saved answer links to decisions."""
    out = dict(answer)
    for key in ("sources", "more_sources"):
        if isinstance(out.get(key), list):
            out[key] = current_sources(conn, out[key])
    timeline = out.get("timeline")
    if isinstance(timeline, dict) and isinstance(timeline.get("stations"), list):
        out["timeline"] = {**timeline, "stations": _current_stations(conn, timeline["stations"])}
    if isinstance(out.get("key_facts"), dict):
        out["key_facts"] = _current_key_facts(conn, out["key_facts"])
    return out


def _current_key_facts(conn: sqlite3.Connection, facts: dict) -> dict | None:
    """The key facts without what is gone; no card without its main decision."""
    parts = [facts.get("decision"), facts.get("latest"), *(facts.get("amounts") or [])]
    ids = [p["decision_id"] for p in parts if p and isinstance(p.get("decision_id"), int)]
    missing = set(ids) - existing(conn, ids)
    if not missing:
        return facts
    known = resolve(conn, missing)

    def current(part: dict | None) -> dict | None:
        if not part or part.get("decision_id") not in missing:
            return part
        new = known.get(part["decision_id"])
        return {**part, "decision_id": new} if new else None

    main = current(facts.get("decision"))
    return main and {**facts, "decision": main, "latest": current(facts.get("latest")),
                     "amounts": [a for a in map(current, facts.get("amounts") or []) if a]}


def _current_stations(conn: sqlite3.Connection, stations: list[dict]) -> list[dict]:
    """The stations of the timeline block, and the members of a group in it."""
    ids = [e["decision_id"] for s in stations for e in (s, *(s.get("members") or []))
           if isinstance(e.get("decision_id"), int)]
    missing = set(ids) - existing(conn, ids)
    if not missing:
        return stations
    known = resolve(conn, missing)

    def current(e: dict) -> dict:
        if e.get("decision_id") not in missing:
            return e
        new = known.get(e["decision_id"])
        gone = e["decision_id"] in known and new is None
        return {**e, "decision_id": new, **({"title": GONE_TITLE, "detail": None} if gone and "title" in e else {})}

    return [{**current(s), **({"members": [current(m) for m in s["members"]]} if s.get("members") else {})}
            for s in stations]
