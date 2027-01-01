"""The short versions („Das Wichtigste in Kürze“): what they are written from,
which are missing, and saving them. Written in :mod:`council.simple_summary`."""
from __future__ import annotations

from council.store_basis import StoreBasis


class SimpleSummaryMixin(StoreBasis):
    """Nur zum Mitvererben."""

    #: What a short version is written from. ``council_decides``: the committee
    #: only recommends, the council votes on the same template afterwards.
    _SIMPLE_SUMMARY_SOURCE = """
        SELECT d.id, d.title, d.official_text, d.summary, d.simple_summary, d.outcome, d.raw_result,
               cs.committee, cs.session_date, t.raw_text AS template_text,
               cs.committee <> 'Rat' AND EXISTS (
                   SELECT 1 FROM council_deliberations b WHERE b.kvonr = d.kvonr AND b.committee = 'Rat'
                      AND b.result = 'Entscheidung' AND b.date >= cs.session_date) AS council_decides
        FROM council_decisions d
        JOIN council_sessions cs ON cs.ksinr = d.ksinr
        LEFT JOIN council_templates t ON t.kvonr = d.kvonr AND t.kind NOT LIKE 'Personal%' """

    def recommendations_with_simple_summary(self) -> list[dict]:
        """Accepted in a committee, decided by the council — with their short
        version, the newest first."""
        return [dict(r) for r in self._conn.execute(
            self._SIMPLE_SUMMARY_SOURCE + "WHERE d.kind = 'decision' AND d.outcome = 'accepted' "
            "AND council_decides AND trim(coalesce(d.simple_summary, '')) <> '' "
            "ORDER BY cs.session_date DESC, d.id")]

    def decisions_needing_simple_summary(self, limit: int | None = None) -> list[dict]:
        """Decisions without a short version that have something to tell, the
        newest first: a wording of substance, or a template that carries the
        content („zur Kenntnis genommen" says nothing about the report)."""
        sql = self._SIMPLE_SUMMARY_SOURCE + """
                 WHERE d.kind = 'decision' AND d.simple_summary IS NULL
                   AND (length(d.official_text) >= 200 OR length(t.raw_text) >= 1200)
                   AND d.title NOT LIKE 'Beratung von nichtöffentlichen%'
                 ORDER BY cs.session_date DESC, d.id"""
        args: tuple = ()
        if limit is not None:
            sql += " LIMIT ?"
            args = (limit,)
        return [dict(r) for r in self._conn.execute(sql, args).fetchall()]

    def save_simple_summary(self, decision_id: int, text: str) -> None:
        with self._conn:
            self._conn.execute(
                "UPDATE council_decisions SET simple_summary = ? WHERE id = ?",
                (text, decision_id),
            )
