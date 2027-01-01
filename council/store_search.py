"""Search over decisions: one resolved filter for list, count and groups.

``CouncilStore.search_decisions`` (the list), ``count_decisions`` (the number
above it) and the search by matter (``council/decision_groups.py``) must agree
on what a query finds — including the fallbacks for a query without hits
(``council/decision_search.py``). All three go through ``_resolve_search``.
"""
from __future__ import annotations

from typing import TYPE_CHECKING

from council.decision_search import resolve_search_where, split_street
from council.store_basis import StoreBasis
from kern import person_lock


class SearchMixin(StoreBasis):
    """The filter behind list, count and groups, and the reads of the groups."""

    if TYPE_CHECKING:
        def _decision_where(self, *args, **kwargs) -> tuple[str, list]:
            """The filters as SQL (in ``CouncilStore``)."""
            ...

        def decision_ids_for_party(self, party: str) -> list[int]:
            """Decisions of motions by this party (in ``CouncilStore``)."""
            ...

        @staticmethod
        def _decision_row(r) -> dict:
            """One row as the API hands it out (in ``CouncilStore``)."""
            ...

    def _resolve_search(
        self, query: str, committee: str, outcome: str, faction: str, date_from: str, date_to: str,
        kind: str, category: str, field: str, party: str, include_subvotes: bool,
        only_ids: list[int] | None, district: str, location_slug: str,
    ) -> tuple[str, list, int, str | None]:
        """The filters of the decision search as SQL, with the fallbacks of
        ``resolve_search_where`` — one place, so list, count and groups can
        never disagree: ``(where, params, number of hits, corrected query)``."""
        if person_lock.search_blocked(query):
            return "WHERE 0", [], 0, None
        party_ids = self.decision_ids_for_party(party) if party else None

        def where_for(q_text: str, relaxed: bool):
            return self._decision_where(q_text, committee, outcome, faction,
                                        date_from, date_to, kind, category, field, party_ids,
                                        include_subvotes=include_subvotes, only_ids=only_ids,
                                        district=district, location_slug=location_slug,
                                        relaxed=relaxed)

        return resolve_search_where(self._conn, where_for, query)

    def street_split(self, query: str) -> str:
        """The words with „Cloppenburgerstraße“ read as „Cloppenburger Straße“ —
        for what stands next to the hits (topic pages, the line naming the
        search); the hits themselves do it in ``resolve_search_where``."""
        return split_street(self._conn, query)

    def matching_decision_ids(
        self, query="", committee="", outcome="", faction="", date_from="", date_to="",
        kind="", category="", field="", party="", include_subvotes=False,
        only_ids: list[int] | None = None, district: str = "", location_slug: str = "",
    ) -> list[int]:
        """Every decision the search finds, unsorted — for the search by matter
        (``council/decision_groups.py``), which sorts and pages over groups."""
        where, params, n, _corrected = self._resolve_search(
            query, committee, outcome, faction, date_from, date_to, kind, category, field, party,
            include_subvotes, only_ids, district, location_slug)
        if not n:
            return []
        return [r[0] for r in self._conn.execute(
            f"SELECT d.id FROM council_decisions d JOIN council_sessions cs ON cs.ksinr = d.ksinr {where}",
            params)]

    def decision_rows(self, ids: list[int]) -> list[dict]:
        """The rows ``search_decisions`` returns, for these ids and in their order."""
        if not ids:
            return []
        rows = {r["id"]: r for r in self._conn.execute(
            f"""SELECT d.*, cs.committee, cs.session_date, p.document_url AS protocol_url
                FROM council_decisions d
                JOIN council_sessions cs ON cs.ksinr = d.ksinr
                LEFT JOIN council_protocols p ON p.ksinr = d.ksinr
                WHERE d.id IN ({",".join("?" * len(ids))})""", ids)}
        return [self._decision_row(rows[i]) for i in ids if i in rows]
