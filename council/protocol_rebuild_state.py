"""Change-detection fingerprints for daily derived rebuilds in ``check_protocols.py``.

``scripts/check_protocols.py`` historically rebuilt three derived structures on
every daily run regardless of whether any underlying data changed:

1. ``importance`` — ``CouncilStore.backfill_importance`` (``council/importance.py``)
2. ``fts`` — ``CouncilStore.rebuild_fts`` (``council_decisions_fts``)
3. ``matters`` — ``council.matters.build`` (base files, entity links/mentions,
   and curated dossiers via ``council/themenakten.py``)

Each fingerprint hashes compact SQL aggregates over every source table and
column read by its builder. Combined with a sanity check on the derived target
(e.g. non-empty target / zero missing scores), unchanged runs skip the rebuild
safely while any relevant mutation invalidates only the affected builder(s).
"""
from __future__ import annotations

import hashlib
import json
import sqlite3
from datetime import UTC, datetime


def _sha256(payload: object) -> str:
    raw = json.dumps(payload, separators=(",", ":"), sort_keys=True).encode("utf-8")
    return hashlib.sha256(raw).hexdigest()


def _one_row(conn: sqlite3.Connection, sql: str) -> list[object]:
    row = conn.execute(sql).fetchone()
    return list(row) if row is not None else []


def _one_int(conn: sqlite3.Connection, sql: str) -> int:
    row = conn.execute(sql).fetchone()
    return int(row[0]) if row is not None and row[0] is not None else 0


def count_decisions(conn: sqlite3.Connection) -> int:
    """Total rows in ``council_decisions`` (decisions and subvotes)."""
    return _one_int(conn, "SELECT COUNT(*) FROM council_decisions")


def count_main_decisions(conn: sqlite3.Connection) -> int:
    """Main decisions (``kind = 'decision'``) indexed by FTS and matters."""
    return _one_int(
        conn,
        "SELECT COUNT(*) FROM council_decisions WHERE kind = 'decision'",
    )


def count_missing_importance(conn: sqlite3.Connection) -> int:
    """Rows in ``council_decisions`` still missing an ``importance`` score."""
    return _one_int(
        conn,
        "SELECT COUNT(*) FROM council_decisions WHERE importance IS NULL",
    )


def count_fts_rows(conn: sqlite3.Connection) -> int:
    """Current row count of the FTS5 index ``council_decisions_fts``."""
    return _one_int(conn, "SELECT COUNT(*) FROM council_decisions_fts")


def count_matters(conn: sqlite3.Connection) -> int:
    """Current row count of ``council_matters``."""
    return _one_int(conn, "SELECT COUNT(*) FROM council_matters")


def importance_fingerprint(conn: sqlite3.Connection) -> str:
    """Fingerprint of all inputs read by ``CouncilStore.backfill_importance``.

    Covers ``council_decisions`` (title, outcome, raw_result, vote, kind,
    no_votes, abstentions, amount_eur, impact, interest, importance null-count,
    kvonr, ksinr), ``council_sessions`` (committee, ksinr), and
    ``council_deliberations`` (count, max id, kvonr sum).
    """
    decisions = _one_row(
        conn,
        "SELECT "
        "COUNT(*), "
        "COALESCE(MAX(id), 0), "
        "COALESCE(SUM(CASE WHEN importance IS NULL THEN 1 ELSE 0 END), 0), "
        "COALESCE(SUM(COALESCE(impact, -1)), 0), "
        "COALESCE(SUM(CASE WHEN impact IS NOT NULL THEN 1 ELSE 0 END), 0), "
        "COALESCE(SUM(COALESCE(interest, -1)), 0), "
        "COALESCE(SUM(COALESCE(amount_eur, 0)), 0), "
        "COALESCE(SUM(CASE WHEN amount_eur IS NOT NULL THEN 1 ELSE 0 END), 0), "
        "COALESCE(SUM(COALESCE(no_votes, -1)), 0), "
        "COALESCE(SUM(COALESCE(abstentions, -1)), 0), "
        "COALESCE(SUM(COALESCE(kvonr, 0)), 0), "
        "COALESCE(SUM(COALESCE(ksinr, 0)), 0), "
        "COALESCE(SUM("
        "  LENGTH(COALESCE(title, '')) + LENGTH(COALESCE(outcome, '')) "
        "  + LENGTH(COALESCE(raw_result, '')) + LENGTH(COALESCE(vote, '')) "
        "  + LENGTH(COALESCE(kind, ''))"
        "), 0), "
        "COALESCE(SUM("
        "  COALESCE(UNICODE(title), 0) + COALESCE(UNICODE(outcome), 0) "
        "  + COALESCE(UNICODE(vote), 0) + COALESCE(UNICODE(kind), 0)"
        "), 0), "
        "COALESCE(SUM(CASE outcome "
        "  WHEN 'accepted' THEN 1 WHEN 'rejected' THEN 2 WHEN 'postponed' THEN 3 "
        "  WHEN 'noted' THEN 4 WHEN 'no_decision' THEN 5 WHEN 'settled' THEN 6 "
        "  ELSE 0 END), 0), "
        "COALESCE(SUM(CASE LOWER(TRIM(COALESCE(vote, ''))) "
        "  WHEN 'unanimous' THEN 1 WHEN 'majority' THEN 2 ELSE 0 END), 0), "
        "COALESCE(SUM(CASE WHEN kind = 'subvote' THEN 1 ELSE 0 END), 0) "
        "FROM council_decisions",
    )
    sessions = _one_row(
        conn,
        "SELECT "
        "COUNT(*), "
        "COALESCE(MAX(ksinr), 0), "
        "COALESCE(SUM(LENGTH(COALESCE(committee, ''))), 0), "
        "COALESCE(SUM(COALESCE(UNICODE(committee), 0)), 0), "
        "COALESCE(SUM(CASE WHEN LOWER(TRIM(COALESCE(committee, ''))) IN "
        "  ('rat', 'rat der stadt oldenburg', 'verwaltungsausschuss') "
        "  THEN 1 ELSE 0 END), 0) "
        "FROM council_sessions",
    )
    deliberations = _one_row(
        conn,
        "SELECT COUNT(*), COALESCE(MAX(id), 0), COALESCE(SUM(COALESCE(kvonr, 0)), 0) "
        "FROM council_deliberations",
    )
    return _sha256({
        "v": "v1",
        "decisions": decisions,
        "sessions": sessions,
        "deliberations": deliberations,
    })


def fts_fingerprint(conn: sqlite3.Connection) -> str:
    """Fingerprint of all inputs read by ``CouncilStore.rebuild_fts``.

    Covers ``council_decisions`` (main decisions + subvote titles),
    ``council_templates`` (``status = 'ok'``), and motion rows in
    ``council_attachments`` (``is_motion = 1 AND status = 'ok'``).
    """
    decisions = _one_row(
        conn,
        "SELECT "
        "COUNT(*), "
        "COALESCE(MAX(id), 0), "
        "COALESCE(SUM(CASE WHEN kind = 'decision' THEN 1 ELSE 0 END), 0), "
        "COALESCE(SUM(CASE WHEN kind = 'subvote' THEN 1 ELSE 0 END), 0), "
        "COALESCE(SUM("
        "  LENGTH(COALESCE(title, '')) + LENGTH(COALESCE(official_text, '')) "
        "  + LENGTH(COALESCE(summary, ''))"
        "), 0), "
        "COALESCE(SUM("
        "  CASE WHEN kind = 'subvote' AND parent_item IS NOT NULL "
        "  THEN LENGTH(COALESCE(title, '')) + LENGTH(COALESCE(parent_item, '')) "
        "  ELSE 0 END"
        "), 0), "
        "COALESCE(SUM("
        "  LENGTH(COALESCE(template_number, '')) + LENGTH(COALESCE(item_number, ''))"
        "), 0), "
        "COALESCE(SUM("
        "  COALESCE(UNICODE(title), 0) + COALESCE(UNICODE(official_text), 0) "
        "  + COALESCE(UNICODE(summary), 0) "
        "  + COALESCE(UNICODE(SUBSTR(COALESCE(title, ''), -1, 1)), 0) "
        "  + COALESCE(UNICODE(SUBSTR(COALESCE(official_text, ''), -1, 1)), 0) "
        "  + COALESCE(UNICODE(SUBSTR(COALESCE(summary, ''), -1, 1)), 0)"
        "), 0) "
        "FROM council_decisions",
    )
    templates = _one_row(
        conn,
        "SELECT "
        "COUNT(*), "
        "COALESCE(MAX(kvonr), 0), "
        "COALESCE(SUM(LENGTH(COALESCE(raw_text, '')) + LENGTH(COALESCE(template_number, ''))), 0), "
        "COALESCE(SUM("
        "  COALESCE(UNICODE(raw_text), 0) "
        "  + COALESCE(UNICODE(SUBSTR(COALESCE(raw_text, ''), -1, 1)), 0)"
        "), 0), "
        "COALESCE(MAX(fetched_at), '') "
        "FROM council_templates "
        "WHERE status = 'ok'",
    )
    attachments = _one_row(
        conn,
        "SELECT "
        "COUNT(*), "
        "COALESCE(MAX(document_id), 0), "
        "COALESCE(SUM(COALESCE(kvonr, 0)), 0), "
        "COALESCE(SUM(LENGTH(COALESCE(raw_text, ''))), 0), "
        "COALESCE(SUM("
        "  COALESCE(UNICODE(raw_text), 0) "
        "  + COALESCE(UNICODE(SUBSTR(COALESCE(raw_text, ''), -1, 1)), 0)"
        "), 0), "
        "COALESCE(MAX(fetched_at), '') "
        "FROM council_attachments "
        "WHERE is_motion = 1 AND status = 'ok'",
    )
    return _sha256({
        "v": "v1",
        "decisions": decisions,
        "templates": templates,
        "attachments": attachments,
    })


def matters_fingerprint(conn: sqlite3.Connection) -> str:
    """Fingerprint of all inputs read by ``council.matters.build``.

    Covers ``zuordnen``, ``entitaeten_verknuepfen``, and ``themenakten.build``:
    decisions, sessions, templates, agenda items, deliberations, speeches,
    press releases, entities, entity links, entity aliases, entity observations,
    and entity mentions.
    """
    decisions = _one_row(
        conn,
        "SELECT "
        "COUNT(*), "
        "COALESCE(MAX(id), 0), "
        "COALESCE(SUM("
        "  LENGTH(COALESCE(title, '')) + LENGTH(COALESCE(template_number, '')) "
        "  + LENGTH(COALESCE(item_number, '')) + LENGTH(COALESCE(parent_item, '')) "
        "  + LENGTH(COALESCE(kind, ''))"
        "), 0), "
        "COALESCE(SUM("
        "  COALESCE(UNICODE(title), 0) "
        "  + COALESCE(UNICODE(SUBSTR(COALESCE(title, ''), -1, 1)), 0) "
        "  + COALESCE(UNICODE(template_number), 0)"
        "), 0) "
        "FROM council_decisions",
    )
    sessions = _one_row(
        conn,
        "SELECT COUNT(*), COALESCE(MAX(ksinr), 0), "
        "COALESCE(MAX(session_date), ''), COALESCE(MIN(session_date), '') "
        "FROM council_sessions",
    )
    templates = _one_row(
        conn,
        "SELECT "
        "COUNT(*), "
        "COALESCE(MAX(kvonr), 0), "
        "COALESCE(SUM("
        "  LENGTH(COALESCE(raw_text, '')) + LENGTH(COALESCE(title, '')) "
        "  + LENGTH(COALESCE(template_number, ''))"
        "), 0), "
        "COALESCE(SUM("
        "  COALESCE(UNICODE(raw_text), 0) "
        "  + COALESCE(UNICODE(SUBSTR(COALESCE(raw_text, ''), -1, 1)), 0) "
        "  + COALESCE(UNICODE(title), 0)"
        "), 0) "
        "FROM council_templates",
    )
    agenda_items = _one_row(
        conn,
        "SELECT "
        "COUNT(*), "
        "COALESCE(MAX(id), 0), "
        "COALESCE(SUM("
        "  LENGTH(COALESCE(title, '')) + LENGTH(COALESCE(template_number, '')) "
        "  + LENGTH(COALESCE(item_number, ''))"
        "), 0), "
        "COALESCE(SUM(COALESCE(kvonr, 0)), 0) "
        "FROM council_agenda_items",
    )
    deliberations = _one_row(
        conn,
        "SELECT COUNT(*), COALESCE(MAX(id), 0), "
        "COALESCE(SUM(COALESCE(kvonr, 0)), 0), COALESCE(MAX(date), '') "
        "FROM council_deliberations",
    )
    speeches = _one_row(
        conn,
        "SELECT "
        "COUNT(*), "
        "COALESCE(MAX(id), 0), "
        "COALESCE(SUM("
        "  LENGTH(COALESCE(text, '')) + LENGTH(COALESCE(answer, '')) "
        "  + LENGTH(COALESCE(top, ''))"
        "), 0) "
        "FROM council_speeches",
    )
    press = _one_row(
        conn,
        "SELECT "
        "COUNT(*), "
        "COALESCE(MAX(id), 0), "
        "COALESCE(SUM(LENGTH(COALESCE(title, '')) + LENGTH(COALESCE(text, ''))), 0) "
        "FROM council_press",
    )
    entities = _one_row(
        conn,
        "SELECT "
        "COUNT(*), "
        "COALESCE(MAX(id), 0), "
        "COALESCE(SUM(COALESCE(n, 0)), 0), "
        "COALESCE(SUM(LENGTH(COALESCE(slug, '')) + LENGTH(COALESCE(name, ''))), 0) "
        "FROM council_entities",
    )
    entity_links = _one_row(
        conn,
        "SELECT COUNT(*), COALESCE(SUM(entity_id + decision_id), 0) "
        "FROM council_entity_links",
    )
    entity_aliases = _one_row(
        conn,
        "SELECT COUNT(*), "
        "COALESCE(SUM(LENGTH(COALESCE(slug, '')) + LENGTH(COALESCE(canonical_slug, ''))), 0) "
        "FROM council_entity_aliases",
    )
    entity_obs = _one_row(
        conn,
        "SELECT COUNT(*), "
        "COALESCE(SUM(LENGTH(COALESCE(slug, '')) + LENGTH(COALESCE(name, ''))), 0) "
        "FROM council_entity_obs",
    )
    entity_mentions = _one_row(
        conn,
        "SELECT COUNT(*) FROM council_entity_mentions",
    )
    return _sha256({
        "v": "v1",
        "decisions": decisions,
        "sessions": sessions,
        "templates": templates,
        "agenda_items": agenda_items,
        "deliberations": deliberations,
        "speeches": speeches,
        "press": press,
        "entities": entities,
        "entity_links": entity_links,
        "entity_aliases": entity_aliases,
        "entity_obs": entity_obs,
        "entity_mentions": entity_mentions,
    })


def needs_rebuild(
    conn: sqlite3.Connection,
    key: str,
    current_fp: str,
    *,
    extra_ok: bool = True,
    non_empty_check: bool = True,
) -> bool:
    """Return True if ``key`` must be rebuilt.

    Triggers a rebuild if ``non_empty_check`` is enabled and ``extra_ok`` is
    False, if ``council_build_meta`` has no entry for ``key``, or if the stored
    fingerprint differs from ``current_fp``.
    """
    if non_empty_check and not extra_ok:
        return True
    row = conn.execute(
        "SELECT fingerprint FROM council_build_meta WHERE key = ?",
        (key,),
    ).fetchone()
    if row is None:
        return True
    return str(row[0]) != current_fp


def mark_rebuilt(conn: sqlite3.Connection, key: str, fingerprint: str) -> None:
    """Record ``fingerprint`` for ``key`` in ``council_build_meta``."""
    now = datetime.now(UTC).isoformat(timespec="seconds")
    with conn:
        conn.execute(
            "INSERT INTO council_build_meta (key, fingerprint, updated_at) "
            "VALUES (?, ?, ?) "
            "ON CONFLICT(key) DO UPDATE SET "
            "fingerprint = excluded.fingerprint, updated_at = excluded.updated_at",
            (key, fingerprint, now),
        )
