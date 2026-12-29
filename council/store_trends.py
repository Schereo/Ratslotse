"""Queries behind the page "Trends" (counting: ``council/trends.py``)."""
from __future__ import annotations

from collections.abc import Iterable, Iterator

from council.store_basis import StoreBasis

#: More rows than this hold the searched letters: then it is no word one can
#: follow through the years, and checking them all would take seconds.
WORD_ROW_LIMIT = 40_000


class TrendsMixin(StoreBasis):
    """Only to be inherited.

    The searches for a word start at the sessions (``CROSS JOIN`` holds SQLite to
    that order): the text of a debate is then only read for the years asked for,
    3 instead of 50 ms for a single one."""

    def trend_agenda(self, after: str, until: str) -> list[dict]:
        """Public agenda items of the sessions in ``(after, until]``, newest first."""
        return [dict(r) for r in self._conn.execute(
            "SELECT a.ksinr, a.item_number, a.title, s.committee, substr(s.session_date, 1, 10) AS day "
            "FROM council_agenda_items a JOIN council_sessions s ON s.ksinr = a.ksinr "
            "WHERE a.is_public = 1 AND substr(s.session_date, 1, 10) > ? "
            "  AND substr(s.session_date, 1, 10) <= ? "
            "ORDER BY day DESC, s.committee <> 'Rat', a.id", (after, until))]

    def agenda_with(self, like: str, glob: str, first_year: int, until: str) -> list[dict]:
        """Agenda items whose title holds the letters (``trends.Word``) — candidates for a word."""
        return [dict(r) for r in self._conn.execute(
            "SELECT a.ksinr, a.item_number, a.title AS text, s.committee, substr(s.session_date, 1, 10) AS day "
            "FROM council_sessions s CROSS JOIN council_agenda_items a ON a.ksinr = s.ksinr "
            "WHERE a.is_public = 1 AND a.title LIKE ? ESCAPE '\\' AND ' ' || a.title || ' ' GLOB ? "
            "  AND substr(s.session_date, 1, 10) BETWEEN ? AND ? "
            "ORDER BY s.session_date DESC, a.id LIMIT ?",
            (like, glob, f"{first_year}-01-01", until, WORD_ROW_LIMIT + 1))]

    def session_agendas(self, ksinrs: Iterable[int]) -> list[dict]:
        """The public agenda items of these sessions."""
        ids = sorted(ksinrs)
        marks = ",".join("?" * len(ids))
        return [dict(r) for r in self._conn.execute(
            "SELECT a.ksinr, a.item_number, a.title, s.committee, substr(s.session_date, 1, 10) AS day "
            "FROM council_agenda_items a JOIN council_sessions s ON s.ksinr = a.ksinr "
            f"WHERE a.is_public = 1 AND a.ksinr IN ({marks}) ORDER BY a.id", ids)]

    def speeches_with(self, like: str, glob: str, first_year: int, until: str = "9999-12-31") -> list[dict]:
        """Contributions to debates that hold the letters. Without the questions
        of residents: those are their words, not the council's."""
        return [dict(r) for r in self._conn.execute(
            "SELECT p.ksinr, p.top, p.text, s.committee, substr(s.session_date, 1, 10) AS day "
            "FROM council_sessions s CROSS JOIN council_speeches p ON p.ksinr = s.ksinr "
            "WHERE p.kind <> 'citizen_question' AND p.text LIKE ? ESCAPE '\\' AND ' ' || p.text || ' ' GLOB ? "
            "  AND substr(s.session_date, 1, 10) BETWEEN ? AND ? "
            "ORDER BY s.session_date DESC, p.position LIMIT ?",
            (like, glob, f"{first_year}-01-01", until, WORD_ROW_LIMIT + 1))]

    def minutes_until(self) -> str | None:
        """Day of the latest session whose minutes are read."""
        return self._conn.execute(
            "SELECT MAX(substr(s.session_date, 1, 10)) FROM council_sessions s "
            "WHERE EXISTS (SELECT 1 FROM council_speeches p WHERE p.ksinr = s.ksinr)").fetchone()[0]

    def council_vote_shares(self, since: str) -> list[dict]:
        """Decisions of the council with a recorded vote, per policy field:
        ``votes`` and how many of them were not unanimous (``divided``)."""
        return [dict(r) for r in self._conn.execute(
            "SELECT d.policy_field AS field, COUNT(*) AS votes, SUM(d.vote = 'majority') AS divided "
            "FROM council_decisions d JOIN council_sessions s ON s.ksinr = d.ksinr "
            "WHERE s.committee = 'Rat' AND d.kind = 'decision' AND d.vote IN ('unanimous', 'majority') "
            "  AND substr(s.session_date, 1, 10) >= ? GROUP BY d.policy_field", (since,))]

    def divided_decisions(self, since: str) -> list[dict]:
        """The council's decisions that were not unanimous, newest first."""
        return [dict(r) for r in self._conn.execute(
            "SELECT d.id, d.title, d.policy_field AS field, substr(s.session_date, 1, 10) AS day "
            "FROM council_decisions d JOIN council_sessions s ON s.ksinr = d.ksinr "
            "WHERE s.committee = 'Rat' AND d.kind = 'decision' AND d.vote = 'majority' "
            "  AND substr(s.session_date, 1, 10) >= ? "
            "ORDER BY day DESC, COALESCE(d.importance, 0) DESC, d.id", (since,))]

    def voted_decisions(self, since: str) -> list[dict]:
        """What council and committees adopted or rejected."""
        return [dict(r) for r in self._conn.execute(
            "SELECT d.id, d.kind, d.title, d.policy_field, d.outcome, d.vote, d.no_votes, d.importance, d.interest, "
            "       d.amount_eur, d.simple_summary, s.committee, substr(s.session_date, 1, 10) AS session_date "
            "FROM council_decisions d JOIN council_sessions s ON s.ksinr = d.ksinr "
            "WHERE d.kind = 'decision' AND d.outcome IN ('accepted', 'rejected') "
            "  AND substr(s.session_date, 1, 10) >= ?", (since,))]

    def subjects_of(self, decision_ids: Iterable[int], at_least: int) -> list[dict]:
        """Places and projects these decisions touch, each with ``at_least``
        decisions of its own, the most frequent first."""
        ids = sorted(decision_ids)
        marks = ",".join("?" * len(ids))
        return [dict(r) for r in self._conn.execute(
            "SELECT l.decision_id, e.slug, e.name FROM council_entity_links l "
            "JOIN council_entities e ON e.id = l.entity_id "
            f"WHERE l.decision_id IN ({marks}) AND e.kind IN ('place', 'project') AND e.n >= ? "
            "ORDER BY e.n DESC, e.id", (*ids, at_least))]

    def contested_decisions(self, since: str, limit: int) -> list[dict]:
        """What the council adopted against the most votes."""
        return [dict(r) for r in self._conn.execute(
            "SELECT d.id, d.title, d.no_votes, substr(s.session_date, 1, 10) AS day "
            "FROM council_decisions d JOIN council_sessions s ON s.ksinr = d.ksinr "
            "WHERE s.committee = 'Rat' AND d.kind = 'decision' AND d.outcome = 'accepted' "
            "  AND d.no_votes > 0 AND substr(s.session_date, 1, 10) >= ? "
            "ORDER BY d.no_votes DESC, COALESCE(d.importance, 0) DESC, s.session_date DESC, d.id LIMIT ?",
            (since, limit))]

    def longest_debates(self, since: str, limit: int) -> list[dict]:
        """Items with the most contributions in the minutes of one session, and
        by how many people."""
        return [dict(r) for r in self._conn.execute(
            "SELECT p.ksinr, p.top, s.committee, substr(s.session_date, 1, 10) AS day, "
            "       COUNT(*) AS contributions, COUNT(DISTINCT p.speaker) AS speakers "
            "FROM council_speeches p JOIN council_sessions s ON s.ksinr = p.ksinr "
            "WHERE p.kind <> 'citizen_question' AND p.top IS NOT NULL AND p.top NOT LIKE '%inwohnerfrage%' "
            "  AND substr(s.session_date, 1, 10) >= ? "
            "GROUP BY p.ksinr, p.top ORDER BY contributions DESC, day DESC, p.ksinr LIMIT ?", (since, limit))]

    def speaker_counts(self, ksinr: int, top: str) -> list[int]:
        """How the contributions to one item spread over the people, most first.
        Without names: the page shows the spread, not who."""
        return [r[0] for r in self._conn.execute(
            "SELECT COUNT(*) AS n FROM council_speeches WHERE ksinr = ? AND top = ? "
            "AND kind <> 'citizen_question' GROUP BY speaker ORDER BY n DESC", (ksinr, top))]

    def item_results(self, ksinrs: Iterable[int]) -> dict[tuple[int, str], dict]:
        """``(session, item number) ->`` policy field and outcome of what was
        decided or noted there."""
        ids = sorted(ksinrs)
        marks = ",".join("?" * len(ids))
        return {(r["ksinr"], r["item_number"]): dict(r) for r in self._conn.execute(
            "SELECT ksinr, item_number, policy_field AS field, outcome FROM council_decisions "
            f"WHERE ksinr IN ({marks}) AND kind = 'decision' AND item_number IS NOT NULL ORDER BY id DESC", ids)}

    def template_votes(self) -> list[dict]:
        """What council and committees adopted or rejected, with its template."""
        return [dict(r) for r in self._conn.execute(
            "SELECT d.id, d.title, COALESCE(d.template_number, 'k' || d.kvonr) AS template, d.outcome, s.committee, "
            "       substr(s.session_date, 1, 10) AS day "
            "FROM council_decisions d JOIN council_sessions s ON s.ksinr = d.ksinr "
            "WHERE d.kind = 'decision' AND d.outcome IN ('accepted', 'rejected') "
            "  AND COALESCE(d.template_number, d.kvonr) IS NOT NULL")]

    def decisions_at(self, items: Iterable[tuple[int, str]]) -> dict[tuple[int, str], dict]:
        """``(session, item number) ->`` the decision that fell there."""
        wanted = set(items)
        marks = ",".join("?" * len(wanted))
        rows = self._conn.execute(
            "SELECT d.id, d.ksinr, d.item_number, d.title, d.outcome, substr(s.session_date, 1, 10) AS day "
            "FROM council_decisions d JOIN council_sessions s ON s.ksinr = d.ksinr "
            f"WHERE d.kind = 'decision' AND d.ksinr IN ({marks}) ORDER BY d.id", [ksinr for ksinr, _ in wanted])
        return {(r["ksinr"], r["item_number"]): dict(r) for r in rows if (r["ksinr"], r["item_number"]) in wanted}

    def minutes_state(self) -> tuple[str, int, str]:
        """Changes when minutes are added or read again: what is counted in their
        text can be kept until then."""
        n, latest = self._conn.execute(
            "SELECT COUNT(*), COALESCE(MAX(extracted_at), '') FROM council_protocols WHERE raw_text IS NOT NULL").fetchone()
        return str(self._path), n, latest

    def minutes_texts(self, first_year: int) -> Iterator[tuple[int, str]]:
        """Year and original text of all minutes: 60 MB, so one after the other."""
        for r in self._conn.execute(
                "SELECT CAST(substr(s.session_date, 1, 4) AS INTEGER), p.raw_text FROM council_protocols p "
                "JOIN council_sessions s ON s.ksinr = p.ksinr WHERE p.raw_text IS NOT NULL "
                "  AND substr(s.session_date, 1, 4) >= ?", (str(first_year),)):
            yield r[0], r[1]

    def council_evenings(self, first_year: int) -> list[dict]:
        """Begin and end of the council's sessions, from the minutes."""
        return [dict(r) for r in self._conn.execute(
            "SELECT p.ksinr, p.session_start, p.session_end, substr(s.session_date, 1, 10) AS day "
            "FROM council_protocols p JOIN council_sessions s ON s.ksinr = p.ksinr "
            "WHERE s.committee = 'Rat' AND substr(s.session_date, 1, 10) >= ? ORDER BY day", (f"{first_year}-01-01",))]

    def subject_titles(self, slugs: Iterable[str], first_year: int) -> list[dict]:
        """What was decided or reported on these places and projects, the most
        important first."""
        names = sorted(slugs)
        marks = ",".join("?" * len(names))
        return [dict(r) for r in self._conn.execute(
            "SELECT e.slug, CAST(substr(s.session_date, 1, 4) AS INTEGER) AS year, d.id, d.title, "
            "       substr(s.session_date, 1, 10) AS day "
            "FROM council_entities e JOIN council_entity_links l ON l.entity_id = e.id "
            "JOIN council_decisions d ON d.id = l.decision_id JOIN council_sessions s ON s.ksinr = d.ksinr "
            f"WHERE e.slug IN ({marks}) AND d.kind = 'decision' AND substr(s.session_date, 1, 4) >= ? "
            "GROUP BY e.slug, d.id ORDER BY COALESCE(d.importance, 0) DESC, d.id DESC", (*names, str(first_year)))]

    def subject_years(self, first_year: int, limit: int) -> list[dict]:
        """Places and projects that kept coming back, those present in the most
        years first: decisions and reports per year and policy field. Years
        before ``first_year`` are in the numbers, but do not count as present."""
        rows = self._conn.execute(
            "WITH hits AS (SELECT l.entity_id AS id, CAST(substr(s.session_date, 1, 4) AS INTEGER) AS year, "
            "                     d.policy_field AS field, COUNT(DISTINCT d.id) AS n "
            "              FROM council_entity_links l JOIN council_decisions d ON d.id = l.decision_id "
            "              JOIN council_sessions s ON s.ksinr = d.ksinr "
            "              WHERE d.kind = 'decision' GROUP BY l.entity_id, year, field), "
            "top AS (SELECT h.id, COUNT(DISTINCT CASE WHEN h.year >= ? THEN h.year END) AS years, SUM(h.n) AS total FROM hits h "
            "        JOIN council_entities e ON e.id = h.id WHERE e.kind IN ('place', 'project') "
            "        GROUP BY h.id ORDER BY years DESC, total DESC, h.id LIMIT ?) "
            "SELECT e.slug, e.name, t.years, t.total, h.year, h.field, h.n FROM top t "
            "JOIN hits h ON h.id = t.id JOIN council_entities e ON e.id = t.id "
            "ORDER BY t.years DESC, t.total DESC, t.id, h.year", (first_year, limit)).fetchall()
        out: dict[str, dict] = {}
        for r in rows:
            row = out.setdefault(r["slug"], {"slug": r["slug"], "name": r["name"], "years": r["years"],
                                             "total": r["total"], "hits": []})
            row["hits"].append((r["year"], r["field"], r["n"]))
        return list(out.values())
