"""The person lock in the stored data: find, anonymise, keep it that way.

``kern/person_lock.py`` decides who is meant and hides the name on the way
out. This module changes what is *stored*:

* **Derived data** — search indexes, text pieces, vectors, cached answers —
  is cleaned in both active states. All of it can be computed again.
* **Attributions** — attendance, speeches, mentions in our own texts, rows of
  the person register — are anonymised only when a lock is ``final``. That
  cannot be undone except by reading the city's documents again.
* **Copies of the city's documents** (:data:`ORIGINALS`) are never changed.
  They are hidden on the way out like everything else.

Everything here can run again and again: the nightly run
(``scripts/person_lock.py enforce``) catches whatever an import, a mirror or a
restored backup brought back.
"""
from __future__ import annotations

import hashlib
import json
import re
import sqlite3
from collections.abc import Iterable, Iterator
from contextlib import contextmanager
from dataclasses import dataclass
from datetime import UTC, datetime
from typing import Any

from kern import person_lock
from kern.person_lock import Lock, Matcher

#: Unchanged copies of what the city published. Not ``raw_objects``: for
#: Oldenburg these are built from our own rows (``cities/adapters/oldenburg``).
ORIGINALS = frozenset({
    ("council_protocols", "raw_text"), ("council_templates", "raw_text"),
    ("council_attachments", "raw_text"), ("council_agenda_attachments", "raw_text"),
    ("council_press", "title"), ("council_press", "text"),
    ("texts", "text"),
})
#: Text pieces and caches: cleaned as soon as a lock is active.
DERIVED = frozenset({
    "council_anlage_embeddings", "council_template_embeddings", "council_press_embeddings",
    "council_attachment_passages", "council_attachment_docs", "council_partei_meinungen_cache", "chunks",
})
#: Text pieces with their vector, by the document they belong to. All pieces
#: of a document go; the embedding run sees the missing ones and writes them
#: again from the hidden text.
_PIECES = (
    ("council_anlage_embeddings", "document_id", "anlagen"),
    ("council_template_embeddings", "template_number", "vorlagen"),
    ("council_press_embeddings", "press_id", "presse"),
)
#: Vectors computed from rows that stay: (vectors, key, source, text columns, channel).
_VECTORS_OF = (
    ("council_speeches_embeddings", "contribution_id", "council_speeches",
     ("speaker", "text", "answer", "top"), "wortbeitraege"),
    ("council_embeddings", "decision_id", "council_decisions",
     ("title", "official_text", "summary"), "decisions"),
)
_KEYS = re.compile(r"(?:^|_)(?:hash|url|id|key|at|sha256)$")


@dataclass(frozen=True)
class Found:
    table: str
    column: str
    kind: str       # original | derived | index | stored
    named: int      # rows with the name of a locked person
    shown: int      # of these, outside the sentences about the mandate


# ---------------------------------------------------------------------------
# Reading the tables
# ---------------------------------------------------------------------------

def _table_sql(conn: sqlite3.Connection) -> dict[str, str]:
    return {r[0]: r[1] or "" for r in conn.execute(
        "SELECT name, sql FROM sqlite_master WHERE type = 'table' AND name NOT LIKE 'sqlite_%'")}


def _tables(conn: sqlite3.Connection) -> tuple[list[str], list[str]]:
    """(ordinary tables, full-text tables that keep their own text)."""
    sql = _table_sql(conn)
    virtual = {n for n, s in sql.items() if "VIRTUAL TABLE" in s.upper()}
    shadow = {v + end for v in virtual for end in ("_data", "_idx", "_docsize", "_config", "_content")}
    own_text = [v for v in sorted(virtual) if not re.search(r"\bcontent\s*=", sql[v])]
    return sorted(set(sql) - virtual - shadow), own_text


def _text_columns(conn: sqlite3.Connection, table: str, *, index: bool = False) -> list[str]:
    return [r[1] for r in conn.execute(f'PRAGMA table_info("{table}")')
            if (index or "TEXT" in (r[2] or "").upper()) and not (not index and _KEYS.search(r[1]))]


class _Tally:
    """Aggregate: how many values name the person, and how many of them
    outside the sentences about the mandate — packed into one number, because
    an aggregate returns a single value (see `_unpack`)."""
    matcher: Matcher

    def __init__(self) -> None:
        self.named = self.shown = 0

    def step(self, value: Any) -> None:
        if isinstance(value, str) and self.matcher.count(value):
            self.named += 1
            self.shown += bool(self.matcher.count(value, shown=True))

    def finalize(self) -> int:
        return self.named << 32 | self.shown


def _unpack(tally: int | None) -> tuple[int, int]:
    """(named, shown); an empty table yields NULL."""
    return (tally or 0) >> 32, (tally or 0) & 0xFFFFFFFF


def _maybe(m: Matcher, column: str) -> str:
    """SQL that is false for texts that cannot hold the name. Without it every
    text of the database would pass through Python (30 s instead of 8 s)."""
    if m.needles is None:
        return "1"
    return ("(" + " OR ".join(f"instr(lower({column}), '{n.decode()}') > 0" for n in m.needles)
            + f" OR (substr({column}, 1, 1) IN ('[', '{{') AND instr({column}, '\\u00') > 0))")


def _register(conn: sqlite3.Connection, m: Matcher) -> None:
    conn.create_aggregate("lock_tally", 1, type("Tally", (_Tally,), {"matcher": m}))

    def named(value: Any) -> int:
        return int(isinstance(value, str) and m.may_contain(value.encode("utf-8", "replace"))
                   and bool(m.count(value)))

    def shown(value: Any) -> int:
        return int(isinstance(value, str) and m.may_contain(value.encode("utf-8", "replace"))
                   and bool(m.count(value, shown=True)))

    conn.create_function("lock_named", 1, named, deterministic=True)
    conn.create_function("lock_shown", 1, shown, deterministic=True)
    conn.create_function("lock_mask", 1, lambda v: m.mask(v) if isinstance(v, str) else v, deterministic=True)


@contextmanager
def plain_texts(conn: sqlite3.Connection) -> Iterator[None]:
    """Read the stored texts as they are, without hiding anybody."""
    before = conn.text_factory
    conn.text_factory = str
    try:
        yield
    finally:
        conn.text_factory = before


def scan(conn: sqlite3.Connection, m: Matcher) -> Iterator[Found]:
    """Where do the names stand? Changes nothing, works on a read-only
    connection."""
    with plain_texts(conn):
        _register(conn, m)
        ordinary, indexes = _tables(conn)
        for table in [*ordinary, *indexes]:
            index = table in indexes
            columns = _text_columns(conn, table, index=index)
            if not columns:
                continue
            counts = conn.execute("SELECT " + ", ".join(
                f"""lock_tally(CASE WHEN {_maybe(m, f'"{c}"')} THEN "{c}" END)""" for c in columns)
                + f' FROM "{table}"').fetchone()
            for column, tally in zip(columns, counts, strict=True):
                hits, shown = _unpack(tally)
                if hits:
                    kind = ("index" if index else "original" if (table, column) in ORIGINALS
                            else "derived" if table in DERIVED else "stored")
                    yield Found(table, column, kind, hits, shown)


# ---------------------------------------------------------------------------
# Changing them
# ---------------------------------------------------------------------------

def _has(conn: sqlite3.Connection, table: str) -> bool:
    return conn.execute("SELECT 1 FROM sqlite_master WHERE name = ?", (table,)).fetchone() is not None


def _bump(conn: sqlite3.Connection, channel: str) -> None:
    """Tell running services that vectors are gone."""
    from council.vector_mmap import bump_generation
    if _has(conn, "council_vector_generations"):
        bump_generation(conn, channel, -1)


def _clean_derived(conn: sqlite3.Connection, m: Matcher) -> dict[str, int]:
    """Indexes, text pieces and vectors. Call before the rows themselves are
    anonymised — afterwards nothing tells which vectors knew the name."""
    done: dict[str, int] = {}
    for vectors, key, source, columns, channel in _VECTORS_OF:
        if not (_has(conn, vectors) and _has(conn, source)):
            continue
        where = " OR ".join(f"({_maybe(m, c)} AND lock_shown({c}))" for c in columns)
        n = conn.execute(
            f"DELETE FROM {vectors} WHERE {key} IN (SELECT id FROM {source} WHERE {where})").rowcount
        if n:
            done[vectors] = n
            _bump(conn, channel)
    for table, key, channel in _PIECES:
        if not _has(conn, table):
            continue
        n = conn.execute(f"DELETE FROM {table} WHERE {key} IN "
                         f"(SELECT {key} FROM {table} WHERE {_maybe(m, 'chunk_text')} "
                         "AND lock_shown(chunk_text))").rowcount
        if n:
            done[table] = n
            _bump(conn, channel)
    if _has(conn, "council_attachment_passages"):
        from council.attachment_passages import _drop_text
        hashes = [r[0] for r in conn.execute(
            "SELECT text_hash FROM council_attachment_passages "
            f"WHERE ({_maybe(m, 'text')} AND lock_shown(text)) OR lock_shown(chapter) OR lock_shown(label) "
            "UNION "
            "SELECT text_hash FROM council_attachment_docs "
            "WHERE lock_shown(label) OR lock_shown(template_title) OR lock_shown(outline) OR lock_shown(card)")]
        for h in hashes:
            _drop_text(conn, h, index=False)
            conn.execute("DELETE FROM council_attachment_doc_ids WHERE text_hash = ?", (h,))
        if hashes:
            # Rebuilt instead of row by row: a delete fails as soon as the index
            # does not match its table (a snapshot ships it empty), and it
            # leaves the old words in the segments.
            conn.execute("INSERT INTO council_attachment_passages_fts"
                         "(council_attachment_passages_fts) VALUES ('rebuild')")
            done["council_attachment_passages"] = len(hashes)
    if _has(conn, "council_partei_meinungen_cache"):
        if n := conn.execute("DELETE FROM council_partei_meinungen_cache "
                             "WHERE lock_shown(question) OR lock_shown(result)").rowcount:
            done["council_partei_meinungen_cache"] = n
    if _has(conn, "chunks") and _has(conn, "chunk_embeddings"):
        rows = conn.execute("SELECT file_id, chunk_idx, lock_mask(chunk_text) FROM chunks "
                            f"WHERE {_maybe(m, 'chunk_text')} AND lock_shown(chunk_text)").fetchall()
        for file_id, idx, text in rows:
            conn.execute("DELETE FROM chunk_embeddings WHERE file_id = ? AND chunk_idx = ?", (file_id, idx))
            conn.execute("UPDATE chunks SET chunk_text = ?, text_hash = ? WHERE file_id = ? AND chunk_idx = ?",
                         (text, hashlib.sha256(text.encode("utf-8")).hexdigest(), file_id, idx))
        if rows:
            done["chunks"] = len(rows)
    for index in _tables(conn)[1]:
        columns = _text_columns(conn, index, index=True)
        hit = [(c, n) for c in columns
               if (n := conn.execute(f'UPDATE "{index}" SET "{c}" = lock_mask("{c}") '
                                     f"""WHERE {_maybe(m, f'"{c}"')} AND lock_shown("{c}")""").rowcount)]
        if hit:
            done[index] = sum(n for _, n in hit)
    return done


def _anonymise(conn: sqlite3.Connection, m: Matcher) -> tuple[dict[str, int], list[str]]:
    """Take the person out of our own rows. Returns what was changed and what
    could not be (a name inside a unique key)."""
    done: dict[str, int] = {}
    left: list[str] = []

    def count(name: str, n: int) -> None:
        if n:
            done[name] = done.get(name, 0) + n

    if _has(conn, "council_attendance"):
        # Party stays for the totals, the office goes: it would name the
        # person again. The note is about them alone.
        count("council_attendance", conn.execute(
            "UPDATE council_attendance SET name = ?, note = NULL, "
            "role = CASE WHEN role = 'chair' THEN 'member' ELSE role END "
            "WHERE lock_named(name)", (person_lock.PLACEHOLDER,)).rowcount)
    if _has(conn, "council_company_people"):
        conn.execute("UPDATE council_company_people SET note = NULL WHERE lock_named(name)")
    if _has(conn, "council_persons"):
        ids = [r[0] for r in conn.execute("SELECT kpenr FROM council_persons WHERE lock_named(name)")]
        for kpenr in ids:
            conn.execute("DELETE FROM council_memberships WHERE kpenr = ?", (kpenr,))
            conn.execute("DELETE FROM council_persons WHERE kpenr = ?", (kpenr,))
            conn.execute("UPDATE council_committee_seats SET kpenr = NULL WHERE kpenr = ?", (kpenr,))
        count("council_persons", len(ids))
    for table in _tables(conn)[0]:
        for column in _text_columns(conn, table):
            if (table, column) in ORIGINALS:
                continue
            try:
                count(f"{table}.{column}", conn.execute(
                    f'UPDATE "{table}" SET "{column}" = lock_mask("{column}") '
                    f"""WHERE {_maybe(m, f'"{column}"')} AND lock_shown("{column}")""").rowcount)
            except sqlite3.IntegrityError:
                left.append(f"{table}.{column}")
    return done, left


def _stamp(conn: sqlite3.Connection, locks: Iterable[Lock]) -> None:
    """Note which locks these data know — without a name. Also makes every
    answer cache of the running service start over."""
    if not _has(conn, "council_person_locks"):
        return
    now = datetime.now(UTC).isoformat(timespec="seconds")
    conn.execute("DELETE FROM council_person_locks")
    conn.executemany("INSERT INTO council_person_locks (lock_id, status, applied_at) VALUES (?, ?, ?)",
                     [(x.id, x.status, now) for x in locks])


def apply(conn: sqlite3.Connection, locks: Iterable[Lock]) -> dict[str, Any]:
    """Bring one database in line with the list, in one transaction. Returns
    what changed — nothing, if it already was."""
    active = [x for x in locks if x.status in person_lock.ACTIVE]
    final = [x for x in active if x.status == "final"]
    # Deleted content is overwritten, not only released: the file goes into
    # every backup.
    conn.execute("PRAGMA secure_delete = ON")
    report: dict[str, Any] = {"derived": {}, "stored": {}, "left": []}
    with plain_texts(conn), conn:
        if active:
            _register(conn, Matcher(active))
            report["derived"] = _clean_derived(conn, Matcher(active))
        if final:
            _register(conn, Matcher(final))
            report["stored"], report["left"] = _anonymise(conn, Matcher(final))
        for index in _tables(conn)[1]:
            if index in report["derived"]:
                # The old words live on in the segments until they are merged.
                conn.execute(f'INSERT INTO "{index}"("{index}") VALUES (\'optimize\')')
        _stamp(conn, active)
    return report


def known_locks(conn: sqlite3.Connection) -> dict[str, str]:
    """Which locks these data were cleaned for: ``{id: status}``."""
    if not _has(conn, "council_person_locks"):
        return {}
    return {r[0]: r[1] for r in conn.execute("SELECT lock_id, status FROM council_person_locks")}


def restore_indexes(conn: sqlite3.Connection, m: Matcher) -> int:
    """After lifting a lock: the search rows of speeches and press releases
    that name the person. (The index of the decisions is rebuilt as a whole,
    the one of the other cities notices the change by itself.)"""
    def joined(*parts: Any) -> str:
        return " ".join(p for p in parts if p).replace("ß", "ss")

    with plain_texts(conn), conn:
        _register(conn, m)
        rows = [("council_speeches_fts", r[0], joined(*r[1:])) for r in conn.execute(
            "SELECT id, speaker, party, top, text, answer FROM council_speeches "
            "WHERE lock_named(speaker) OR lock_named(text) OR lock_named(top) OR lock_named(answer)")]
        rows += [("council_press_fts", r[0], joined(r[1], r[2][:8000])) for r in conn.execute(
            "SELECT id, title, text FROM council_press WHERE lock_named(title) OR lock_named(text)")]
        for table, rowid, content in rows:
            conn.execute(f"UPDATE {table} SET content = ? WHERE rowid = ?", (content, rowid))
    return len(rows)


def sessions_to_read_again(conn: sqlite3.Connection, m: Matcher) -> list[int]:
    """After lifting a lock: sessions whose minutes name the person, but whose
    attendance was written anonymously meanwhile."""
    with plain_texts(conn):
        _register(conn, m)
        return [r[0] for r in conn.execute(
            "SELECT p.ksinr FROM council_protocols p WHERE lock_named(p.raw_text) AND EXISTS "
            "(SELECT 1 FROM council_attendance a WHERE a.ksinr = p.ksinr AND a.name = ?) ORDER BY p.ksinr",
            (person_lock.PLACEHOLDER,))]


# ---------------------------------------------------------------------------
# Stored answers in the accounts database
# ---------------------------------------------------------------------------

#: (table, text columns, owner column). A row that names the person goes as a
#: whole: an answer with a hole in it helps nobody.
_ANSWERS = (
    ("qa_conversation_turns", ("question", "answer", "sources"), "user_id"),
    ("qa_answer_records", ("question", "answer", "sources", "extras"), "owner_id"),
    ("qa_shares", ("question", "answer", "sources", "extras"), "user_id"),
    ("deep_research_jobs", ("question", "report", "sources"), "user_id"),
    ("assistant_checks", ("question", "answer", "reasons"), "user_id"),
)


def scan_answers(conn: sqlite3.Connection, m: Matcher) -> list[dict[str, Any]]:
    """Stored answers that name the person: how many rows, of how many
    accounts, and how many of them ask about the person."""
    out = []
    with plain_texts(conn):
        _register(conn, m)
        for table, columns, owner in _ANSWERS:
            if not _has(conn, table):
                continue
            where = " OR ".join(f"lock_shown({c})" for c in columns)
            n, accounts, asked = conn.execute(
                f"SELECT COUNT(*), COUNT(DISTINCT {owner}), COALESCE(SUM(lock_named(question)), 0) "
                f"FROM {table} WHERE {where}").fetchone()
            if n:
                out.append({"table": table, "rows": n, "accounts": accounts, "asked_about": asked})
        if _has(conn, "person_statements"):
            n = sum(person_lock.slug_locked(r[0]) for r in conn.execute("SELECT slug FROM person_statements"))
            if n:
                out.append({"table": "person_statements", "rows": n, "accounts": 0, "asked_about": 0})
        if _has(conn, "mcp_calls"):
            n = conn.execute("SELECT COUNT(*) FROM mcp_calls WHERE lock_named(query) OR lock_named(arg_values)"
                             ).fetchone()[0]
            if n:
                out.append({"table": "mcp_calls", "rows": n, "accounts": 0, "asked_about": n})
    return out


def delete_answers(conn: sqlite3.Connection, locks: Iterable[Lock]) -> dict[str, int]:
    """Delete stored answers about people whose lock is final, and what they
    had us publish about themselves."""
    final = [x for x in locks if x.status == "final"]
    done: dict[str, int] = {}
    if not final:
        return done
    m = Matcher(final)
    conn.execute("PRAGMA secure_delete = ON")
    with plain_texts(conn), conn:
        _register(conn, m)
        talks: set[int] = set()
        for table, columns, _owner in _ANSWERS:
            if not _has(conn, table):
                continue
            where = " OR ".join(f"lock_shown({c})" for c in columns)
            if table == "deep_research_jobs":
                where = f"status != 'laeuft' AND ({where})"
            if table == "qa_conversation_turns":
                talks = {r[0] for r in conn.execute(f"SELECT DISTINCT conversation_id FROM {table} WHERE {where}")}
            done[table] = conn.execute(f"DELETE FROM {table} WHERE {where}").rowcount
        if _has(conn, "qa_conversations"):
            # A talk that lost its last answer goes too, the others keep the rest.
            for talk in talks:
                done["qa_conversations"] = done.get("qa_conversations", 0) + conn.execute(
                    "DELETE FROM qa_conversations WHERE id = ? AND NOT EXISTS "
                    "(SELECT 1 FROM qa_conversation_turns WHERE conversation_id = ?)", (talk, talk)).rowcount
            conn.execute("UPDATE qa_conversations SET title = lock_mask(title) WHERE lock_shown(title)")
        if _has(conn, "mcp_calls"):
            done["mcp_calls"] = conn.execute(
                "UPDATE mcp_calls SET query = NULL, arg_values = NULL "
                "WHERE lock_named(query) OR lock_named(arg_values)").rowcount
        if _has(conn, "person_statements"):
            slugs = [r[0] for r in conn.execute("SELECT slug FROM person_statements") if person_lock.slug_locked(r[0])]
            for slug in slugs:
                conn.execute("DELETE FROM person_statements WHERE slug = ?", (slug,))
            done["person_statements"] = len(slugs)
    return {k: v for k, v in done.items() if v}


# ---------------------------------------------------------------------------
# At the moment of writing
# ---------------------------------------------------------------------------

def _final_matcher() -> Matcher | None:
    m = person_lock.matcher()
    return m.final if m else None


def for_storage(rows: list[dict]) -> list[dict]:
    """Rows on their way into the database, without people whose lock is
    final. An import reads the city's documents, which still hold the name."""
    m = _final_matcher()
    if m is None:
        return rows

    def clean(value: Any) -> Any:
        if isinstance(value, str):
            return m.mask(value)
        if isinstance(value, list):
            return [clean(v) for v in value]
        if isinstance(value, dict):
            return {k: clean(v) for k, v in value.items()}
        return value
    return [clean(r) for r in rows]


def attendance_for_storage(rows: list[dict]) -> list[dict]:
    """The same for an attendance list: the anonymous row keeps the party for
    the totals, not the office and not the note."""
    m = _final_matcher()
    if m is None:
        return rows
    return [{**row, "name": person_lock.PLACEHOLDER, "note": None,
             "role": "member" if row.get("role") == "chair" else row.get("role")}
            if m.hits(row.get("name") or "") else {**row, "note": m.mask(row.get("note") or "") or None}
            for row in rows]


def is_final(name: str | None) -> bool:
    """Must this person not be written to the register again?"""
    m = _final_matcher()
    return bool(m and name and m.hits(name))


def dump(found: Iterable[Found]) -> str:
    return json.dumps([f.__dict__ for f in found], ensure_ascii=False)
