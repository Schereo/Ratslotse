"""Writing the minutes: a protocol with its decisions, votes and attendance.

Which stored decision a newly read one is, and what happens to the rest, is
decided in ``council/decision_ids.py``.
"""
from __future__ import annotations

import json
from datetime import datetime
from typing import TYPE_CHECKING

from council import decision_ids
from council.store_basis import StoreBasis
from council.store_helfer import _int_or_none


class ProtokolleMixin(StoreBasis):
    """Store protocols and their decisions."""

    if TYPE_CHECKING:  # in SitzungenMixin and HaushaltMixin
        def refresh_official_text_exact(self, ksinr: int) -> None: ...
        def refresh_abweichung(self, ksinr: int | None = None, template_number: str | None = None) -> int: ...

    @staticmethod
    def _decision_values(kind, parent_item, item_number, title, official_text, outcome, vote,
                         no_votes, abstentions, factions, template_number, kvonr, raw_result) -> dict:
        """The columns of a decision that come from the minutes, normalised."""
        from council.votes import normalize_outcome, normalize_vote, with_counted_votes
        no_votes, abstentions = with_counted_votes(_int_or_none(no_votes), _int_or_none(abstentions), raw_result)
        return {
            "kind": kind, "parent_item": parent_item, "item_number": item_number, "title": title,
            "official_text": official_text, "outcome": normalize_outcome(outcome, raw_result, kind),
            "vote": normalize_vote(vote, raw_result), "no_votes": no_votes, "abstentions": abstentions,
            "factions": json.dumps(factions or [], ensure_ascii=False),
            "template_number": template_number, "kvonr": _int_or_none(kvonr), "raw_result": raw_result}

    def _write_decision(self, decision_id: int | None, ksinr: int, position: int, values: dict) -> int:
        """Insert a decision, or rewrite the one with this id. Returns the id."""
        values = {"ksinr": ksinr, "position": position, **values}
        if decision_id is None:
            cur = self._conn.execute(
                f"INSERT INTO council_decisions ({', '.join(values)}) "
                f"VALUES ({', '.join('?' * len(values))})", tuple(values.values()))
            decision_id = int(cur.lastrowid or 0)
        else:
            self._conn.execute(
                f"UPDATE council_decisions SET {', '.join(f'{c} = ?' for c in values)} WHERE id = ?",
                (*values.values(), decision_id))
            self._conn.execute("DELETE FROM council_decision_votes WHERE decision_id = ?", (decision_id,))
        # Nennt der Abstimmungssatz Fraktionen ausdrücklich (Gegenstimmen/
        # Enthaltungen), landen sie strukturiert in council_decision_votes —
        # neue Protokolle tragen ihre Teilvoten damit ab Import.
        if values["raw_result"]:
            from council.votes import parse_raw_result
            self._conn.executemany(
                "INSERT OR IGNORE INTO council_decision_votes (decision_id, faction, stance) "
                "VALUES (?, ?, ?)",
                [(decision_id, f, s) for f, s in parse_raw_result(values["raw_result"]) or []])
        return decision_id

    def _insert_decision(self, ksinr, position, *values) -> None:
        """One new row; ``values`` as in ``_decision_values``."""
        self._write_decision(None, ksinr, position, self._decision_values(*values))

    def _replace_decisions(self, ksinr: int, rows: list[dict]) -> None:
        """Bring a session's decisions to ``rows``. What was there keeps its id;
        only what the new reading no longer has is retired."""
        old = [dict(r) for r in self._conn.execute(
            "SELECT * FROM council_decisions WHERE ksinr = ? ORDER BY position, id", (ksinr,))]
        kept = decision_ids.match(old, rows)
        before = {r["id"]: r for r in old}
        now = []
        for position, values in enumerate(rows):
            decision_id = kept.get(position)
            if decision_id is not None and any(
                    before[decision_id][c] != values[c] for c in decision_ids.TEXT_COLUMNS):
                self._conn.execute(
                    f"UPDATE council_decisions SET {', '.join(f'{c} = NULL' for c in decision_ids.DERIVED_COLUMNS)} "
                    "WHERE id = ?", (decision_id,))
                for table in decision_ids.DERIVED_TABLES:
                    self._conn.execute(f"DELETE FROM {table} WHERE decision_id = ?", (decision_id,))
            now.append({**values, "id": self._write_decision(decision_id, ksinr, position, values)})
        decision_ids.retire(self._conn, {
            r["id"]: decision_ids.successor(r, now) for r in old if r["id"] not in set(kept.values())})

    def save_agenda_decisions(self, ksinr: int, decisions: list[dict]) -> int:
        """Decisions of a session WITHOUT a protocol, built from the results the
        Ratsinfo prints in its agenda (``council/agenda_results.py``).

        Writes nothing if the session has a protocol or already has decisions:
        the protocol is the better source, and when one turns up later,
        ``save_protocol`` rewrites these rows under their ids. Returns the number
        of decisions written."""
        with self._conn:
            if self._conn.execute("SELECT 1 FROM council_protocols WHERE ksinr = ?", (ksinr,)).fetchone():
                return 0
            if self._conn.execute("SELECT 1 FROM council_decisions WHERE ksinr = ?", (ksinr,)).fetchone():
                return 0
            for pos, d in enumerate(decisions):
                self._insert_decision(
                    ksinr, pos, "decision", None, d.get("item_number"), d.get("title"), None,
                    d.get("outcome"), d.get("vote"), d.get("no_votes"), d.get("abstentions"),
                    [], d.get("template_number"), d.get("kvonr"), d.get("raw_result"))
        return len(decisions)

    def save_protocol(
        self,
        ksinr: int,
        document: dict,
        meta: dict,
        raw_text: str,
        n_pages: int,
        model: str,
        decisions: list[dict],
        attendance: list[dict],
        status: str = "ok",
        page_offsets: list[int] | None = None,
    ) -> None:
        """Persist a parsed protocol with its decisions + attendance. One
        transaction. A decision the session already had keeps its id
        (``council/decision_ids.py``); attendance is replaced."""
        now = datetime.utcnow().isoformat(timespec="seconds")
        with self._conn:
            self._conn.execute(
                "INSERT OR REPLACE INTO council_protocols "
                "(ksinr, document_id, document_url, protocol_nr, session_start, session_end, "
                " raw_text, n_pages, page_offsets, model, extracted_at, status, available_at) "
                "VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, "
                "COALESCE((SELECT available_at FROM council_protocols WHERE ksinr = ?), ?))",
                (ksinr, document.get("document_id"), document.get("url"), meta.get("protocol_nr"),
                 meta.get("session_start"), meta.get("session_end"), raw_text, n_pages,
                 json.dumps(page_offsets) if page_offsets else None, model, now, status,
                 ksinr, now if status == "ok" else None),
            )
            from council.applicants import main_item_factions

            rows: list[dict] = []
            for d in decisions:
                # Änderungsanträge stehen als eigene Teilabstimmung da; am
                # Hauptbeschluss machten sie ihre Fraktion zum „Antragsteller"
                # einer Verwaltungsvorlage (Stadion, 20947 — council/applicants.py).
                main_factions = main_item_factions(
                    d.get("factions"), d.get("title"),
                    [f for sv in d.get("sub_votes") or [] for f in sv.get("factions") or []])
                rows.append(self._decision_values(
                    "decision", None, d.get("item_number"), d.get("title"), d.get("official_text"),
                    d.get("outcome"), d.get("vote"), d.get("no_votes"), d.get("abstentions"),
                    main_factions, d.get("template_number"), d.get("kvonr"), d.get("raw_result")))
                for sv in d.get("sub_votes") or []:
                    rows.append(self._decision_values(
                        "subvote", d.get("item_number"), d.get("item_number"), sv.get("description"), None,
                        sv.get("outcome"), sv.get("vote"), sv.get("no_votes"), sv.get("abstentions"),
                        sv.get("factions"), None, None, sv.get("raw_result")))
            self._replace_decisions(ksinr, rows)
            self._conn.execute("DELETE FROM council_attendance WHERE ksinr = ?", (ksinr,))
            for a in attendance:
                self._conn.execute(
                    "INSERT INTO council_attendance (ksinr, name, party, role, note) VALUES (?, ?, ?, ?, ?)",
                    (ksinr, a.get("name"), a.get("party"), a.get("role"), a.get("note")),
                )
            # Regex-Ernte (council.ernte): Sitzungsort aus dem Protokollkopf in die
            # Session übernehmen (der Terminplan liefert ihn leer) und Beschlüsse
            # über die Vorlagen-Nummer an ihre kvonr hängen.
            from council import ernte

            ort = ernte.sitzungsort(raw_text)
            if ort:
                self._conn.execute(
                    "UPDATE council_sessions SET location = ? WHERE ksinr = ? AND location = ''",
                    (ort, ksinr),
                )
            # Auch Revisions-Zitate („22/0348/1") an die Basis-Vorlage
            # („22/0348") hängen — exakter Treffer gewinnt vor dem Präfix
            # (Review-Befund E2: sonst blieben kvonr und deviation NULL,
            # obwohl get_vorlage_by_nr die Vorlage längst auflöst).
            self._conn.execute(
                "UPDATE council_decisions SET kvonr = COALESCE("
                "(SELECT MAX(v.kvonr) FROM council_templates v WHERE v.template_number = council_decisions.template_number), "
                "(SELECT MAX(v.kvonr) FROM council_templates v "
                " WHERE instr(council_decisions.template_number, v.template_number || '/') = 1)) "
                "WHERE ksinr = ? AND kvonr IS NULL AND template_number IS NOT NULL",
                (ksinr,),
            )
        self.refresh_official_text_exact(ksinr)
        self.refresh_abweichung(ksinr=ksinr)

    def mark_protocol_failed(self, ksinr: int, document: dict) -> None:
        now = datetime.utcnow().isoformat(timespec="seconds")
        with self._conn:
            self._conn.execute(
                "INSERT OR REPLACE INTO council_protocols "
                "(ksinr, document_id, document_url, extracted_at, status, available_at) "
                "VALUES (?, ?, ?, ?, 'failed', "
                "(SELECT available_at FROM council_protocols WHERE ksinr = ?))",
                (ksinr, document.get("document_id"), document.get("url"), now, ksinr),
            )

    def is_retired_decision(self, decision_id: int) -> bool:
        """Was this the id of a decision that has been deleted?"""
        return decision_id in decision_ids.resolve(self._conn, [decision_id])

    def current_answer(self, answer: dict) -> dict:
        """A saved answer with its links to decisions as they are today."""
        return decision_ids.current_answer(self._conn, answer)
