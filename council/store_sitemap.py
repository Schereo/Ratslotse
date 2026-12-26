"""Sitemap: which public council pages exist, per year, and when they changed.

Search engines and AI search agents find Ratslotse through `/sitemap.xml`
(web/frontend/app/sitemap.xml). That index points to one file per calendar
year of the session date, so no file comes near the 50,000 URL limit and a
crawler can skip the years it has already seen.

What is listed, and what is not:

- **Sessions** — every session we hold.
- **Decisions** — only ``kind = 'decision'``. Sub-votes (amendments voted on
  separately) live on their decision's page; on their own they are thin.
- **Agenda items** — only public ones (``is_public = 1``), and only when the
  item page is switched on (flag ``punkt-seite``; the caller decides). Section
  headings have no page of their own (``_ITEM_WITH_PAGE``).
- **Topics** — entities with at least one decision, never of kind
  ``person``: the sitemap is not the place to decide about pages that carry
  names of people. People have their own list, next to the rest of what we
  know about them: ``store_personen.sitemap_people``.

``lastmod`` is a date (``YYYY-MM-DD``), shared by every page of a session:
the newer of the protocol extraction and the latest agenda snapshot, else
the time the session was fetched. A timestamp without time zone is not a
valid W3C datetime, a date is.
"""
from __future__ import annotations

from council.store_basis import StoreBasis

# One row per session with the date its pages last changed.
_SESSION_PAGES = """
WITH snap AS (
    SELECT ksinr, MAX(created_at) AS at FROM agenda_snapshots GROUP BY ksinr
)
SELECT s.ksinr AS ksinr, s.session_date AS session_date,
       substr(COALESCE(
           CASE WHEN p.extracted_at IS NULL THEN snap.at
                WHEN snap.at IS NULL THEN p.extracted_at
                WHEN p.extracted_at > snap.at THEN p.extracted_at
                ELSE snap.at END,
           s.fetched_at), 1, 10) AS lastmod
FROM council_sessions s
LEFT JOIN council_protocols p ON p.ksinr = s.ksinr AND p.status = 'ok'
LEFT JOIN snap ON snap.ksinr = s.ksinr
"""

# One row per session with the full time of its last change — the two events
# behind `lastmod` above, without the fallback to `fetched_at`: that one moves
# on every scrape and would report a session as changed day after day.
_SESSION_CHANGES = """
WITH snap AS (
    SELECT ksinr, MAX(created_at) AS at FROM agenda_snapshots GROUP BY ksinr
)
SELECT s.ksinr AS ksinr,
       CASE WHEN p.extracted_at IS NULL THEN snap.at
            WHEN snap.at IS NULL THEN p.extracted_at
            WHEN p.extracted_at > snap.at THEN p.extracted_at
            ELSE snap.at END AS changed_at
FROM council_sessions s
LEFT JOIN council_protocols p ON p.ksinr = s.ksinr AND p.status = 'ok'
LEFT JOIN snap ON snap.ksinr = s.ksinr
"""

# A heading ("Anträge der Fraktionen …") is a row without a template that has
# sub-items, closed ones included — the rule of ``course.sections``. Its page
# answers 404.
_ITEM_WITH_PAGE = """a.is_public = 1 AND TRIM(a.item_number) <> ''
    AND (TRIM(COALESCE(a.template_number, '')) <> '' OR NOT EXISTS (
        SELECT 1 FROM council_agenda_items sub WHERE sub.ksinr = a.ksinr
         AND substr(sub.item_number, instr(sub.item_number, ' ') + 1)
             LIKE substr(a.item_number, instr(a.item_number, ' ') + 1) || '.%'))"""


class SitemapMixin(StoreBasis):
    """The sitemap queries — only for inheriting into ``CouncilStore``."""

    def sitemap_years(self, *, with_items: bool) -> list[dict]:
        """Per year: number of pages and the newest ``lastmod`` among them.

        Oldest year first; years without a single page do not appear."""
        sessions = self._conn.execute(
            f"""WITH pages AS ({_SESSION_PAGES})
                SELECT substr(session_date, 1, 4) AS year, COUNT(*) AS n, MAX(lastmod) AS lastmod
                FROM pages GROUP BY year""").fetchall()
        decisions = {r["year"]: r["n"] for r in self._conn.execute(
            """SELECT substr(s.session_date, 1, 4) AS year, COUNT(*) AS n
               FROM council_decisions d JOIN council_sessions s ON s.ksinr = d.ksinr
               WHERE d.kind = 'decision' GROUP BY year""")}
        items = {r["year"]: r["n"] for r in self._conn.execute(
            f"""SELECT substr(s.session_date, 1, 4) AS year, COUNT(*) AS n
               FROM council_agenda_items a JOIN council_sessions s ON s.ksinr = a.ksinr
               WHERE {_ITEM_WITH_PAGE} GROUP BY year""")} if with_items else {}
        out = [{"year": int(r["year"]), "lastmod": r["lastmod"],
                "pages": r["n"] + decisions.get(r["year"], 0) + items.get(r["year"], 0)}
               for r in sessions if str(r["year"]).isdigit()]
        return sorted(out, key=lambda y: y["year"])

    def sitemap_year(self, year: int, *, with_items: bool) -> dict:
        """All pages of one year: decisions, sessions and (optionally) items."""
        start, end = f"{year:04d}-01-01", f"{year + 1:04d}-01-01"
        sessions = self._conn.execute(
            f"""WITH pages AS ({_SESSION_PAGES})
                SELECT ksinr, lastmod FROM pages
                WHERE session_date >= ? AND session_date < ?
                ORDER BY session_date, ksinr""", (start, end)).fetchall()
        decisions = self._conn.execute(
            f"""WITH pages AS ({_SESSION_PAGES})
                SELECT d.id AS id, pg.lastmod AS lastmod
                FROM council_decisions d JOIN pages pg ON pg.ksinr = d.ksinr
                WHERE d.kind = 'decision' AND pg.session_date >= ? AND pg.session_date < ?
                ORDER BY pg.session_date, d.ksinr, d.position, d.id""", (start, end)).fetchall()
        items = self._conn.execute(
            f"""WITH pages AS ({_SESSION_PAGES})
                SELECT a.ksinr AS ksinr, a.item_number AS item_number, pg.lastmod AS lastmod
                FROM council_agenda_items a JOIN pages pg ON pg.ksinr = a.ksinr
                WHERE {_ITEM_WITH_PAGE}
                  AND pg.session_date >= ? AND pg.session_date < ?
                ORDER BY pg.session_date, a.ksinr, a.id""", (start, end)).fetchall() if with_items else []
        return {
            "year": year,
            "sessions": [{"ksinr": r["ksinr"], "lastmod": r["lastmod"]} for r in sessions],
            "decisions": [{"id": r["id"], "lastmod": r["lastmod"]} for r in decisions],
            "items": [{"ksinr": r["ksinr"], "item_number": r["item_number"].strip(),
                       "lastmod": r["lastmod"]} for r in items],
        }

    def sitemap_topics(self) -> list[dict]:
        """Topic pages with at least one decision; never people."""
        rows = self._conn.execute(
            f"""WITH pages AS ({_SESSION_PAGES})
                SELECT e.slug AS slug, MAX(pg.lastmod) AS lastmod
                FROM council_entities e
                JOIN council_entity_links l ON l.entity_id = e.id
                JOIN council_decisions d ON d.id = l.decision_id
                JOIN pages pg ON pg.ksinr = d.ksinr
                WHERE COALESCE(e.kind, '') <> 'person' AND TRIM(e.slug) <> ''
                GROUP BY e.id
                ORDER BY e.slug""").fetchall()
        return [{"slug": r["slug"], "lastmod": r["lastmod"]} for r in rows]

    def sitemap_newest_change(self) -> str:
        """Time of the newest change among all sessions (``YYYY-MM-DDTHH:MM:SS``);
        empty without any."""
        row = self._conn.execute(
            f"WITH ch AS ({_SESSION_CHANGES}) SELECT MAX(changed_at) AS at FROM ch").fetchone()
        return row["at"] or ""

    def sitemap_changes(self, since: str, *, with_items: bool) -> list[dict]:
        """Sessions whose pages changed after ``since``, oldest change first,
        each with the pages the sitemap lists for it (council/indexnow.py)."""
        sessions = self._conn.execute(
            f"""WITH ch AS ({_SESSION_CHANGES})
                SELECT ksinr, changed_at FROM ch WHERE changed_at > ?
                ORDER BY changed_at, ksinr""", (since,)).fetchall()
        out = []
        for s in sessions:
            decisions = self._conn.execute(
                """SELECT id FROM council_decisions WHERE ksinr = ? AND kind = 'decision'
                   ORDER BY position, id""", (s["ksinr"],)).fetchall()
            items = self._conn.execute(
                f"""SELECT item_number FROM council_agenda_items a
                   WHERE ksinr = ? AND {_ITEM_WITH_PAGE}
                   ORDER BY id""", (s["ksinr"],)).fetchall() if with_items else []
            out.append({"ksinr": s["ksinr"], "changed_at": s["changed_at"],
                        "decisions": [r["id"] for r in decisions],
                        "items": [r["item_number"].strip() for r in items]})
        return out

    # ---- The council archive (public overview pages) -------------------------
    # The pages anyone can read without an account need a way IN that is not
    # the sitemap: a crawler and an agent follow links, and before 12/2026 a
    # session page was only reachable from a decision or from the sitemap.
    # `/council/archiv` lists the committees and years, each with its
    # sessions (web/frontend/app/(app)/council/archiv).

    def archive_committees(self) -> list[dict]:
        """Every committee with sessions in the holdings: count and the span of
        its session dates. The council first, then alphabetically."""
        rows = self._conn.execute(
            """SELECT committee AS name, COUNT(*) AS sessions,
                      MIN(session_date) AS first_date, MAX(session_date) AS last_date
               FROM council_sessions
               WHERE TRIM(COALESCE(committee, '')) <> '' AND TRIM(COALESCE(session_date, '')) <> ''
               GROUP BY committee
               ORDER BY committee <> 'Rat', committee""").fetchall()
        return [dict(r) for r in rows]

    def archive_years(self) -> list[dict]:
        """Every year with sessions: sessions and decisions, newest first."""
        sessions = self._conn.execute(
            """SELECT substr(session_date, 1, 4) AS year, COUNT(*) AS n
               FROM council_sessions WHERE TRIM(COALESCE(session_date, '')) <> ''
               GROUP BY year""").fetchall()
        decisions = {r["year"]: r["n"] for r in self._conn.execute(
            """SELECT substr(s.session_date, 1, 4) AS year, COUNT(*) AS n
               FROM council_decisions d JOIN council_sessions s ON s.ksinr = d.ksinr
               WHERE d.kind = 'decision' GROUP BY year""")}
        out = [{"year": int(r["year"]), "sessions": r["n"], "decisions": decisions.get(r["year"], 0)}
               for r in sessions if str(r["year"]).isdigit()]
        return sorted(out, key=lambda y: -y["year"])

    def archive_sessions(self, *, committee: str | None = None, year: int | None = None) -> list[dict]:
        """The sessions of one committee or one year (or both), newest first,
        each with its number of decisions and public agenda items and whether
        the protocol is read."""
        filters, params = ["TRIM(COALESCE(s.session_date, '')) <> ''"], []
        if committee is not None:
            filters.append("s.committee = ?")
            params.append(committee)
        if year is not None:
            filters.append("s.session_date >= ? AND s.session_date < ?")
            params += [f"{year:04d}-01-01", f"{year + 1:04d}-01-01"]
        rows = self._conn.execute(
            f"""SELECT s.ksinr AS ksinr, s.committee AS committee, s.session_date AS session_date,
                       (SELECT COUNT(*) FROM council_decisions d
                         WHERE d.ksinr = s.ksinr AND d.kind = 'decision') AS decisions,
                       (SELECT COUNT(*) FROM council_agenda_items a
                         WHERE a.ksinr = s.ksinr AND a.is_public = 1
                           AND TRIM(COALESCE(a.item_number, '')) <> '') AS items,
                       EXISTS (SELECT 1 FROM council_protocols p
                                WHERE p.ksinr = s.ksinr AND p.status = 'ok') AS has_protocol
                FROM council_sessions s
                WHERE {" AND ".join(filters)}
                ORDER BY s.session_date DESC, s.ksinr DESC""", params).fetchall()
        return [{**dict(r), "has_protocol": bool(r["has_protocol"])} for r in rows]

    def committee_decisions(self, committees: list[str], *, since: str, limit: int = 40) -> list[dict]:
        """What these committees decided since ``since`` and what matters
        beyond the day (``impact``), newest first. Reports that were only
        noted are left out: they are most of what a committee does and no
        decision."""
        marks = ",".join("?" * len(committees))
        rows = self._conn.execute(
            f"""SELECT d.id AS id, d.title AS title, d.outcome AS outcome, s.ksinr AS ksinr,
                       s.session_date AS session_date
                FROM council_decisions d JOIN council_sessions s ON s.ksinr = d.ksinr
                WHERE s.committee IN ({marks}) AND s.session_date >= ? AND d.kind = 'decision'
                  AND d.outcome IN ('accepted', 'rejected') AND d.impact >= 50
                ORDER BY s.session_date DESC, d.impact DESC, d.id LIMIT ?""",
            (*committees, since, limit)).fetchall()
        return [dict(r) for r in rows]

    def committee_topics(self, committees: list[str], *, since: str, limit: int = 8) -> list[dict]:
        """The topics these committees came back to since ``since`` — on the
        agenda of at least two sessions, the most frequent first."""
        marks = ",".join("?" * len(committees))
        rows = self._conn.execute(
            f"""SELECT e.slug AS slug, e.name AS name, COUNT(DISTINCT d.ksinr) AS sessions
                FROM council_entities e
                JOIN council_entity_links l ON l.entity_id = e.id
                JOIN council_decisions d ON d.id = l.decision_id
                JOIN council_sessions s ON s.ksinr = d.ksinr
                WHERE s.committee IN ({marks}) AND s.session_date >= ?
                  AND COALESCE(e.kind, '') <> 'person' AND TRIM(e.slug) <> ''
                GROUP BY e.id HAVING sessions >= 2
                ORDER BY sessions DESC, COUNT(*) DESC, e.name LIMIT ?""",
            (*committees, since, limit)).fetchall()
        return [dict(r) for r in rows]

    def decision_feed(self, *, committee: str | None = None, limit: int = 50) -> list[dict]:
        """The newest decisions for the feed (`/feed.xml`), by session date.

        Not by the time a session last changed: re-reading old protocols
        (the 2006–2017 backfill, 12/2026) touched hundreds of sessions at
        once, and a feed ordered by change put decisions from 2006 on top.
        ``changed_at`` is still returned — it is an entry's `updated`, the
        moment its page last changed (protocol read or agenda changed),
        else the session date."""
        where, params = ["d.kind = 'decision'"], []
        if committee is not None:
            where.append("s.committee = ?")
            params.append(committee)
        rows = self._conn.execute(
            f"""WITH ch AS ({_SESSION_CHANGES})
                SELECT d.id AS id, d.title AS title, d.outcome AS outcome, d.summary AS summary,
                       s.ksinr AS ksinr, s.committee AS committee, s.session_date AS session_date,
                       COALESCE(ch.changed_at, s.session_date) AS changed_at
                FROM council_decisions d
                JOIN council_sessions s ON s.ksinr = d.ksinr
                LEFT JOIN ch ON ch.ksinr = d.ksinr
                WHERE {" AND ".join(where)} AND TRIM(COALESCE(s.session_date, '')) <> ''
                ORDER BY s.session_date DESC, s.ksinr DESC, d.position, d.id
                LIMIT ?""", [*params, limit]).fetchall()
        return [dict(r) for r in rows]

    def topics_by_name(self, query: str, *, limit: int = 6, at_least: int = 1) -> list[dict]:
        """Topic pages whose name contains every word of ``query`` — the same
        boundary as the sitemap (at least one decision, never a person). The
        topic called exactly that comes first, then the ones with most decisions.

        A name merged into another topic counts as well: "VWG" finds "Verkehr
        und Wasser GmbH". It has to match as whole words, since nobody sees it
        in the hit."""
        from council.entities import slug
        words = [w for w in query.lower().split() if len(w) >= 2][:5]
        if not words:
            return []
        # SQLite's LOWER only knows ASCII: "ÖPNV" would stay "Öpnv" and never match.
        name = "REPLACE(REPLACE(REPLACE(LOWER(e.name), 'Ä', 'ä'), 'Ö', 'ö'), 'Ü', 'ü')"
        conditions = " AND ".join(f"{name} LIKE ? ESCAPE '\\'" for _ in words)
        params = ["%" + w.replace("\\", "\\\\").replace("%", "\\%").replace("_", "\\_") + "%"
                  for w in words]
        key = slug(query)
        aliases = self.entity_aliases() if key else {}
        parts = set(key.split("-"))
        merged = sorted({canon for alias, canon in aliases.items() if parts <= set(alias.split("-"))})
        rows = self._conn.execute(
            f"""SELECT e.slug AS slug, e.name AS name, e.kind AS kind, e.n AS n
                FROM council_entities e
                WHERE COALESCE(e.kind, '') <> 'person' AND TRIM(e.slug) <> ''
                  AND COALESCE(e.n, 0) >= ?
                  AND (({conditions}) OR e.slug IN ({",".join("?" * len(merged))}))
                ORDER BY ({name} = ? OR e.slug = ?) DESC, e.n DESC, e.name LIMIT ?""",
            [at_least, *params, *merged, " ".join(query.lower().split()), aliases.get(key, ""),
             limit]).fetchall()
        return [dict(r) for r in rows]
