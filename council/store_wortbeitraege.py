"""Wortbeiträge und Videos: wer im Rat was gesagt hat.

Achter Schnitt an ``store.py``. Die Beiträge stammen aus zwei Quellen — dem
Protokoll (mit Seitenzahl) und dem Transkript des Livestreams — und werden
über dieselben Tabellen abgefragt.

``wortbeitraege_person`` liegt hier und nicht bei den Personen: Sie fragt
ÜBER eine Person, aber sie fragt nach Wortbeiträgen. Die Namensregeln, die
sie dafür braucht, kommen aus ``PersonenMixin`` — beide sitzen auf derselben
Klasse.
"""
from __future__ import annotations

import json
import re
import sqlite3
from collections.abc import Iterator
from datetime import datetime
from pathlib import Path

from kern import person_lock
from kern.dbfehler import tabelle_fehlt
from council import person_lock_apply
from council.agenda_results import RESULT_SUFFIX
from council.matters import top_nummer
from council.store_basis import StoreBasis

#: The number before an item's title: "14.13 ", "TOP 6 – ", also several
#: ("8.4 / 8.5 ", "4 und 5", "10.2–10.4"). After a dash only what is clearly a
#: number of the agenda — "5 – 100 Jahre Frauenwahlrecht" keeps its hundred.
_NUMMER_VORN = re.compile(
    r"^\s*(?:TOP\s*)?\d+(?:\.\d+)*\.?"
    r"(?:\s*(?:/|,|\bund\b|\bbis\b)\s*\d+(?:\.\d+)*(?![\d.])"
    r"|\s*[–-]\s*(?:\d+(?:\.\d+)+(?![\d.])|\d+\s*$))*"
    r"\s*[–—:-]?\s*")
#: What the administration puts behind a title: "… - Bericht".
_ART_HINTEN = re.compile(
    r"\s+[-–]\s+(?:(?:mündl\w*\.?|schriftl\w*\.?)\s+)?"
    r"(?:Beschluss|Bericht|Beschlussantrag|Antrag)(?:\s+mit\s+Bericht)?(?:\s+der\s+Verwaltung)?\s*$")


def speech_title(top: str | None, official: str | None) -> str:
    """The title of the agenda item someone spoke to, without its number.

    The protocol often gives only the number or breaks off at the end of a
    line ("… zur Stark-"); then the official title fills in."""
    eigen = _NUMMER_VORN.sub("", top or "").strip()
    amtlich = _ART_HINTEN.sub("", RESULT_SUFFIX.sub("", official or "")).strip()

    def kern(t: str) -> str:
        return re.sub(r"[\W_]+", "", t.lower())
    if amtlich and kern(amtlich).startswith(kern(eigen)):
        return amtlich
    if eigen:
        return eigen
    nummer = top_nummer(top)
    return f"Punkt {nummer}" if nummer else "Ohne Tagesordnungspunkt"


def live_claim_quote_key(quote: str | None) -> str:
    """Normalise a transcript quote into the per-session dedup key.

    Lowercase, collapsed whitespace, capped at 200 characters.
    """
    return " ".join((quote or "").lower().split())[:200]


def _clean_live_item_number(value: str | None) -> str | None:
    """Strip public/non-public prefix (``Ö``/``N``) from an agenda item number."""
    text = " ".join(str(value or "").split())
    if not text:
        return None
    m = re.match(r"^(?:ö|n|ö\.|n\.)?\s*(\d+(?:\.\d+)*)$", text, re.I)
    return m.group(1) if m else text


class WortbeitraegeMixin(StoreBasis):
    """Die Wortbeitrags-Abfragen — nur zum Mitvererben."""

    #: Was ein vorläufiges Videoergebnis sagen kann — die Quelle der
    #: Aufzählung, an der Prompt, Parser und Vertrag hängen.
    #:
    #: NICHT dasselbe Vokabular wie ``council_decisions``: ``removed`` gibt es
    #: nur hier (ein abgesetzter Punkt hinterlässt im Protokoll gar keinen
    #: Beschluss), ``no_decision`` nur dort. Bis 09/2026 trug der Vertrag
    #: trotzdem die Beschluss-Aufzählung, und jede Sitzung mit einem
    #: abgesetzten TOP antwortete mit einem 500er.
    #:
    #: ``withdrawn`` setzt nur die Live-Erkennung der Tagesordnung
    #: (``council/live_agenda.py``): „der Antrag ist zurückgezogen“ heißt für
    #: den Abend dasselbe wie abgesetzt, sagt aber, WER ihn heruntergenommen hat.
    _VIDEO_OUTCOMES = ("accepted", "rejected", "postponed", "noted", "removed", "withdrawn")

    # Sammel-TOPs: Hier landet alles, was sonst nirgends hingehört. Ein Treffer
    # darauf koppelt keine Debatte ZUR SACHE, sondern eine Wundertüte.
    _SAMMEL_TOPS = ("anfragen und anregungen", "einwohnerfragestunde",
                    "genehmigung der tagesordnung", "mitteilungen",
                    "verschiedenes", "niederschrift")

    def save_video_results(self, ksinr: int, video_id: str, model: str,
                           results: list[dict]) -> int:
        """Replace the stored video results for one session.

        Ein Lauf ersetzt den Bestand der Sitzung komplett — der Extraktor
        liefert immer das Gesamtbild eines Videos, und ein zweiter Lauf
        (z. B. nachdem YouTube die Untertitel nachgereicht hat) soll alte
        Teilstände nicht überleben lassen."""
        now = datetime.now().isoformat(timespec="seconds")
        with self.transaktion():
            self._conn.execute("DELETE FROM council_video_results WHERE ksinr = ?", (ksinr,))
            for r in results:
                self._conn.execute(
                    """INSERT INTO council_video_results
                       (ksinr, item_number, outcome, vote, no_votes,
                        abstentions, quote, video_id, video_seconds, model, created_at)
                       VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)""",
                    (ksinr, r["item_number"], r["outcome"], r.get("vote"),
                     r.get("no_votes"), r.get("abstentions"), r["quote"],
                     video_id, r.get("video_seconds"), model, now),
                )
        return len(results)

    def get_video_results(self, ksinr: int) -> list[dict]:
        rows = self._conn.execute(
            "SELECT * FROM council_video_results WHERE ksinr = ? ORDER BY id", (ksinr,)
        ).fetchall()
        return [dict(r) for r in rows]

    def sessions_needing_video_check(self, since: str) -> list[dict]:
        """Rat-Sitzungen ohne Protokoll-Beschlüsse und YouTube-Ergebnisse.

        Nur der Stadtrat — O1 überträgt kein anderes Gremium (s. lib/live.ts
        im Frontend). Sobald das Protokoll da ist, übernehmen dessen
        Beschlüsse; die Sitzung fällt dann von selbst aus dieser Liste.

        Ergebnisse aus dem direkten Livestream tragen absichtlich eine leere
        ``video_id``. Sie bleiben Kandidaten, damit die spätere
        YouTube-Fassung Sprung-Links und genauere Zeitmarken nachreichen kann.
        Erst mindestens eine nichtleere Video-ID schließt die Sitzung aus."""
        rows = self._conn.execute(
            """SELECT s.ksinr, s.committee, s.session_date, s.session_time
               FROM council_sessions s
               WHERE s.committee IN ('Rat', 'Stadtrat', 'Rat der Stadt Oldenburg')
                 AND s.session_date >= ?
                 AND s.session_date <= date('now')
                 AND NOT EXISTS (SELECT 1 FROM council_decisions d WHERE d.ksinr = s.ksinr)
                 AND NOT EXISTS (
                       SELECT 1 FROM council_video_results v
                       WHERE v.ksinr = s.ksinr AND v.video_id <> ''
                 )
               ORDER BY s.session_date DESC""",
            (since,),
        ).fetchall()
        return [dict(r) for r in rows]

    # ------------------------------------------------------------ Live-Stand

    def save_live_state(self, ksinr: int, state: dict, model: str) -> None:
        """Den Live-Stand einer laufenden Sitzung ersetzen (eine Zeile je
        Sitzung). ``state`` trägt die Felder der Tabelle ohne ksinr/model/
        updated_at; was fehlt, wird NULL bzw. Vorgabe."""
        now = datetime.now().isoformat(timespec="seconds")
        with self.transaktion():
            self._conn.execute(
                """INSERT INTO council_live_state
                   (ksinr, item_number, item_title, block_start, phase, speaker,
                    party, evidence, since, as_of, updated_at, finished, model)
                   VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
                   ON CONFLICT(ksinr) DO UPDATE SET
                     item_number = excluded.item_number,
                     item_title = excluded.item_title,
                     block_start = excluded.block_start,
                     phase = excluded.phase,
                     speaker = excluded.speaker,
                     party = excluded.party,
                     evidence = excluded.evidence,
                     since = excluded.since,
                     as_of = excluded.as_of,
                     updated_at = excluded.updated_at,
                     finished = excluded.finished,
                     model = excluded.model""",
                (ksinr, state.get("item_number"), state.get("item_title"),
                 state.get("block_start"), state.get("phase") or "unklar",
                 state.get("speaker"), state.get("party"), state.get("evidence"),
                 state.get("since") or now, state.get("as_of") or now, now,
                 1 if state.get("finished") else 0, model),
            )

    def add_live_events(self, ksinr: int, events: list[dict]) -> int:
        """Die Wechsel eines Fensters anhängen (Sekunde seit Aufnahmestart)."""
        if not events:
            return 0
        now = datetime.now().isoformat(timespec="seconds")
        with self.transaktion():
            self._conn.executemany(
                """INSERT INTO council_live_events
                   (ksinr, at_seconds, kind, item_number, speaker, party, evidence, created_at)
                   VALUES (?, ?, ?, ?, ?, ?, ?, ?)""",
                [(ksinr, int(e.get("at_seconds") or 0), e.get("kind") or "top",
                  e.get("item_number"), e.get("speaker"), e.get("party"),
                  e.get("evidence"), now) for e in events],
            )
        return len(events)

    def clear_live_state(self, ksinr: int) -> None:
        """Vor einer neuen Aufnahme: Stand und Wechsel der Sitzung löschen —
        ein abgebrochener Vorgängerlauf darf nicht als „gerade" stehen."""
        with self.transaktion():
            self._conn.execute("DELETE FROM council_live_state WHERE ksinr = ?", (ksinr,))
            self._conn.execute("DELETE FROM council_live_events WHERE ksinr = ?", (ksinr,))

    def withdraw_live_state(self, ksinr: int) -> None:
        """Den gezeigten Stand zurückziehen, die Wechsel behalten: Die
        Übertragung zeigt gerade keine Ratssitzung (s. ``livetracker``)."""
        with self.transaktion():
            self._conn.execute("DELETE FROM council_live_state WHERE ksinr = ?", (ksinr,))

    def live_states(self, ksinrs: list[int]) -> dict[int, dict]:
        """ksinr → Live-Stand, in der Form der API (``finished`` als bool,
        ohne ksinr/model). Sitzungen ohne Zeile fehlen im Ergebnis."""
        ksinrs = [k for k in ksinrs if k is not None]
        if not ksinrs:
            return {}
        ph = ",".join("?" * len(ksinrs))
        rows = self._conn.execute(
            f"SELECT * FROM council_live_state WHERE ksinr IN ({ph})", ksinrs
        ).fetchall()
        out: dict[int, dict] = {}
        for r in rows:
            d = dict(r)
            out[d.pop("ksinr")] = {
                "item_number": d["item_number"], "item_title": d["item_title"],
                "block_start": d["block_start"], "phase": d["phase"],
                "speaker": d["speaker"], "party": d["party"],
                "since": d["since"], "as_of": d["as_of"],
                "updated_at": d["updated_at"], "finished": bool(d["finished"]),
            }
        return out

    def get_live_state(self, ksinr: int) -> dict | None:
        return self.live_states([ksinr]).get(ksinr)

    def add_live_agenda_changes(self, ksinr: int, changes: list[dict], model: str) -> int:
        """Belegte Änderungen der Tagesordnung (``council/live_agenda.py``)
        anhängen. Je Punkt gilt die erste Meldung."""
        if not changes:
            return 0
        now = datetime.now().isoformat(timespec="seconds")
        with self.transaktion():
            cur = self._conn.executemany(
                """INSERT OR IGNORE INTO council_live_agenda_changes
                   (ksinr, item_number, change, evidence, at_seconds, model, created_at)
                   VALUES (?, ?, ?, ?, ?, ?, ?)""",
                [(ksinr, c["item_number"], c["change"], c.get("evidence") or "",
                  c.get("at_seconds"), model, now) for c in changes],
            )
        return cur.rowcount

    def live_agenda_changes(self, ksinr: int) -> list[dict]:
        rows = self._conn.execute(
            "SELECT * FROM council_live_agenda_changes WHERE ksinr = ? ORDER BY id",
            (ksinr,)).fetchall()
        return [dict(r) for r in rows]

    def save_session_report(self, ksinr: int, headline: str | None, items: list[dict],
                            version: int, model: str) -> None:
        """Replace the evening report of one session
        (``council/session_highlight.py``). Its wording for Instagram goes with
        it: that belonged to the texts that are replaced."""
        now = datetime.now().isoformat(timespec="seconds")
        with self.transaktion():
            self._conn.execute(
                "INSERT OR REPLACE INTO council_session_reports "
                "(ksinr, headline, items, version, model, created_at) VALUES (?, ?, ?, ?, ?, ?)",
                (ksinr, headline, json.dumps(items, ensure_ascii=False), version, model, now))

    def get_session_report(self, ksinr: int) -> dict | None:
        """The stored evening report: ``headline``, ``items`` (parsed),
        ``version``, ``model``, ``created_at``, ``instagram`` (parsed, or
        ``None``) — or ``None``."""
        row = self._conn.execute(
            "SELECT * FROM council_session_reports WHERE ksinr = ?", (ksinr,)).fetchone()
        if not row:
            return None
        return self._session_report(row)

    @staticmethod
    def _session_report(row) -> dict:
        d = dict(row)
        return {**d, "items": json.loads(d["items"]),
                "instagram": json.loads(d["instagram"]) if d.get("instagram") else None}

    def save_session_report_instagram(self, ksinr: int, wording: dict) -> None:
        """Keep the wording for Instagram (``council/session_instagram.py``)
        with the stored report of the session."""
        with self.transaktion():
            self._conn.execute("UPDATE council_session_reports SET instagram = ? WHERE ksinr = ?",
                               (json.dumps(wording, ensure_ascii=False), int(ksinr)))

    def latest_session_report(self, since: str) -> dict | None:
        """The evening report of the latest session held on or after ``since``
        (ISO date), with ``committee`` and ``session_date`` — or ``None``.
        ``first`` says that no earlier session has a report: the very first
        one may introduce itself."""
        row = self._conn.execute(
            "SELECT r.*, s.committee, s.session_date FROM council_session_reports r "
            "JOIN council_sessions s ON s.ksinr = r.ksinr WHERE s.session_date >= ? "
            "ORDER BY s.session_date DESC, r.ksinr DESC LIMIT 1", (since,)).fetchone()
        if not row:
            return None
        earlier = self._conn.execute(
            "SELECT 1 FROM council_session_reports r JOIN council_sessions s ON s.ksinr = r.ksinr "
            "WHERE s.session_date < ? LIMIT 1", (row["session_date"],)).fetchone()
        return {**self._session_report(row), "first": earlier is None}

    def live_events(self, ksinr: int) -> list[dict]:
        rows = self._conn.execute(
            "SELECT * FROM council_live_events WHERE ksinr = ? ORDER BY at_seconds, id",
            (ksinr,)).fetchall()
        return [dict(r) for r in rows]

    def db_path(self) -> str | Path:
        """Return the path of the underlying council SQLite database."""
        return self._path

    # ------------------------------------------------------- Live fact check

    _LIVE_CLAIM_REVIEWS = (None, "ok", "false_alarm")
    _LIVE_CLAIM_SOURCE_KEYS = ("document_id", "label", "url", "page", "quote", "scope")

    def add_live_claim(self, ksinr: int, row: dict) -> int | None:
        """Store one checked live claim for ``ksinr``.

        Returns its id, or ``None`` when a claim with the same normalised
        ``quote_key`` already exists for this session.
        """
        quote = str(row.get("quote") or "").strip()
        quote_key = live_claim_quote_key(quote)
        if not quote_key:
            return None
        raw_source = row.get("source")
        source_json: str | None = None
        if isinstance(raw_source, dict):
            trimmed = {k: raw_source.get(k) for k in self._LIVE_CLAIM_SOURCE_KEYS}
            source_json = json.dumps(trimmed, ensure_ascii=False)
        elif isinstance(raw_source, str) and raw_source.strip():
            source_json = raw_source.strip()
        now = datetime.now().isoformat(timespec="seconds")
        with self.transaktion():
            cur = self._conn.execute(
                """INSERT OR IGNORE INTO council_live_claims
                   (ksinr, at_seconds, item_number, speaker, party, quote, quote_key,
                    statement, kind, verdict, guard, note, source, verdict_ms, model,
                    created_at, said_at)
                   VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)""",
                (
                    int(ksinr),
                    int(row.get("at_seconds") or 0),
                    _clean_live_item_number(row.get("item_number")),
                    row.get("speaker") or None,
                    row.get("party") or None,
                    quote,
                    quote_key,
                    str(row.get("statement") or "").strip(),
                    str(row.get("kind") or "other").strip(),
                    str(row.get("verdict") or "not_found").strip(),
                    row.get("guard") or None,
                    row.get("note") or None,
                    source_json,
                    int(row["verdict_ms"]) if row.get("verdict_ms") is not None else None,
                    row.get("model") or None,
                    str(row.get("created_at") or now),
                    row.get("said_at") or None,
                ),
            )
        return int(cur.lastrowid) if cur.rowcount > 0 and cur.lastrowid else None

    def set_live_claim_speaker(self, claim_id: int, speaker: str | None, party: str | None) -> None:
        """Rename a stored claim after the chair's thanks corrected who spoke."""
        with self.transaktion():
            self._conn.execute(
                "UPDATE council_live_claims SET speaker = ?, party = ? WHERE id = ?",
                (speaker or None, party or None, int(claim_id)))

    def live_claims(self, ksinr: int) -> list[dict]:
        """Return all checked live claims of ``ksinr``, newest first, with ``source`` decoded."""
        rows = self._conn.execute(
            "SELECT * FROM council_live_claims WHERE ksinr = ? "
            "ORDER BY said_at DESC, at_seconds DESC, id DESC",
            (int(ksinr),),
        ).fetchall()
        out: list[dict] = []
        for r in rows:
            d = dict(r)
            raw_source = d.get("source")
            if isinstance(raw_source, str) and raw_source.strip():
                try:
                    decoded = json.loads(raw_source)
                    d["source"] = decoded if isinstance(decoded, dict) else None
                except (ValueError, TypeError):
                    d["source"] = None
            else:
                d["source"] = None
            out.append(d)
        return out

    def live_claim_quote_keys(self, ksinr: int) -> set[str]:
        """Return the set of normalised ``quote_key`` values already stored for ``ksinr``."""
        rows = self._conn.execute(
            "SELECT quote_key FROM council_live_claims WHERE ksinr = ?",
            (int(ksinr),),
        ).fetchall()
        return {str(r[0]) for r in rows if r[0]}

    def save_live_claim_run(self, ksinr: int, *, started_at: str, updated_at: str, windows: int,
                            errors: int, usd: float, capped: bool, finished: bool) -> None:
        """Write how far the live fact check of ``ksinr`` has come (replaces the row)."""
        with self.transaktion():
            self._conn.execute(
                "INSERT OR REPLACE INTO council_live_claim_runs "
                "(ksinr, started_at, updated_at, windows, errors, usd, capped, finished) "
                "VALUES (?, ?, ?, ?, ?, ?, ?, ?)",
                (int(ksinr), started_at, updated_at, windows, errors, usd, int(capped), int(finished)))

    def live_claim_run(self, ksinr: int) -> dict | None:
        """The state written by ``save_live_claim_run`` — or ``None``."""
        row = self._conn.execute(
            "SELECT * FROM council_live_claim_runs WHERE ksinr = ?", (int(ksinr),)).fetchone()
        return {**dict(row), "capped": bool(row["capped"]), "finished": bool(row["finished"])} if row else None

    def save_live_floor(self, ksinr: int, *, kind: str, speaker: str | None, party: str | None,
                        since: str, by_hand: bool, queue: list[str], people: list[dict]) -> None:
        """Write who has the floor in the running session (replaces the row)."""
        with self.transaktion():
            self._conn.execute(
                "INSERT OR REPLACE INTO council_live_floor "
                "(ksinr, kind, speaker, party, since, by_hand, queue, people, updated_at) "
                "VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?)",
                (int(ksinr), kind, speaker, party, since, int(by_hand),
                 json.dumps(queue, ensure_ascii=False), json.dumps(people, ensure_ascii=False),
                 datetime.now().astimezone().isoformat(timespec="seconds")))

    def live_floor(self, ksinr: int) -> dict | None:
        """The row of ``save_live_floor`` with ``queue`` and ``people`` parsed — or ``None``."""
        row = self._conn.execute(
            "SELECT * FROM council_live_floor WHERE ksinr = ?", (int(ksinr),)).fetchone()
        if not row:
            return None
        return {**dict(row), "by_hand": bool(row["by_hand"]),
                "queue": json.loads(row["queue"]), "people": json.loads(row["people"])}

    def add_speaker_fix(self, ksinr: int, kind: str, name: str | None, at: str) -> int:
        """Hand a speaker set by hand to the recorder."""
        with self.transaktion():
            cur = self._conn.execute(
                "INSERT INTO council_live_speaker_fixes (ksinr, kind, name, at) VALUES (?, ?, ?, ?)",
                (int(ksinr), kind, name, at))
        return int(cur.lastrowid or 0)

    def open_speaker_fixes(self, ksinr: int, since: str) -> list[dict]:
        """Fixes set at or after ``since`` that the recorder has not taken over, oldest first."""
        rows = self._conn.execute(
            "SELECT * FROM council_live_speaker_fixes WHERE ksinr = ? AND taken_at IS NULL AND at >= ? "
            "ORDER BY id", (int(ksinr), since)).fetchall()
        return [dict(r) for r in rows]

    def take_speaker_fix(self, fix_id: int) -> None:
        """Mark a fix as taken over."""
        with self.transaktion():
            self._conn.execute("UPDATE council_live_speaker_fixes SET taken_at = ? WHERE id = ?",
                               (datetime.now().astimezone().isoformat(timespec="seconds"), int(fix_id)))

    def live_claim_sessions(self, limit: int = 20) -> list[dict]:
        """Sessions with a live fact check, latest first: claims, corrections and
        corrections nobody has looked at yet."""
        rows = self._conn.execute(
            "SELECT s.ksinr, s.committee, s.session_date, s.session_time, COUNT(c.id) AS claims, "
            "COALESCE(SUM(c.verdict = 'differs'), 0) AS corrections, "
            "COALESCE(SUM(c.verdict = 'differs' AND c.review IS NULL), 0) AS open "
            "FROM council_sessions s LEFT JOIN council_live_claims c ON c.ksinr = s.ksinr "
            "WHERE s.ksinr IN (SELECT ksinr FROM council_live_claims "
            "                  UNION SELECT ksinr FROM council_live_claim_runs) "
            "GROUP BY s.ksinr ORDER BY s.session_date DESC, s.session_time DESC LIMIT ?",
            (int(limit),)).fetchall()
        return [dict(r) for r in rows]

    def review_live_claim(self, claim_id: int, review: str | None) -> bool:
        """Set or clear the admin review on a stored live claim.

        ``review`` must be ``"ok"``, ``"false_alarm"`` or ``None``.
        Returns ``False`` if no claim with ``claim_id`` exists.
        """
        if review not in self._LIVE_CLAIM_REVIEWS:
            raise ValueError(f"Invalid review value: {review!r}")
        reviewed_at = datetime.now().isoformat(timespec="seconds") if review is not None else None
        with self.transaktion():
            cur = self._conn.execute(
                "UPDATE council_live_claims SET review = ?, reviewed_at = ? WHERE id = ?",
                (review, reviewed_at, int(claim_id)),
            )
        return cur.rowcount > 0

    def wortbeitraege_von_sprecher(self, nachname: str, limit: int = 120) -> list[dict]:
        """Alle Wortbeiträge, deren Sprecher-Feld den Nachnamen trägt —
        Kandidaten für den Personen-Fragetyp (der Cross-Encoder wählt daraus
        die zur Frage passenden). Zwei LIKE-Varianten, weil Protokolle
        Umlaute mal ausschreiben („Luekermann") und SQLite-lower() bei
        Umlauten nichts tut."""
        varianten = {nachname}
        gefaltet = nachname
        for a, b in (("ä", "ae"), ("ö", "oe"), ("ü", "ue"), ("ß", "ss"),
                     ("Ä", "Ae"), ("Ö", "Oe"), ("Ü", "Ue")):
            gefaltet = gefaltet.replace(a, b)
        varianten.add(gefaltet)
        teile = " OR ".join(["w.speaker LIKE ?"] * len(varianten))
        rows = self._conn.execute(
            f"SELECT w.id, w.ksinr, w.page, w.speaker, w.party, w.kind, w.top, w.text, "
            f"       cs.committee, cs.session_date "
            f"FROM council_speeches w JOIN council_sessions cs ON cs.ksinr = w.ksinr "
            f"WHERE {teile} ORDER BY cs.session_date DESC LIMIT ?",
            [f"%{v}%" for v in varianten] + [limit]).fetchall()
        return [dict(r) for r in rows]

    def speeches_since(self, since: str) -> list[dict]:
        """Every speech from ``since`` (ISO date) on, whoever held it — the
        rows ``speeches_of_person(among=…)`` picks from. Without the questions
        of residents."""
        rows = self._conn.execute(
            # CROSS JOIN: the few hundred sessions first, then their speeches.
            "SELECT w.id, w.ksinr, w.page, w.speaker, w.party, w.kind, w.top, w.text, "
            "       cs.committee, cs.session_date "
            "FROM council_sessions cs CROSS JOIN council_speeches w ON w.ksinr = cs.ksinr "
            "WHERE cs.session_date >= ? AND w.kind != 'citizen_question'", (since,)).fetchall()
        return [dict(r) for r in rows]

    def items_of(self, speeches: list[dict]) -> list[dict]:
        """For each speech the item it belongs to: ``title`` and
        ``decision_id`` (``None`` while there is no decision)."""
        found = self._items_at(speeches)
        out: list[dict] = []
        for w in speeches:
            item = found.get((w["ksinr"], top_nummer(w["top"]))) or {}
            out.append({"decision_id": item.get("decision_id"), "title": speech_title(w["top"], item.get("title"))})
        return out

    def speeches_of_person(self, name: str, among: list[dict] | None = None) -> list[dict]:
        """ALLE Wortbeiträge genau dieser Person, neueste zuerst.

        ``among``: pick from these rows (:meth:`speeches_since`) instead of
        searching the whole table. Whoever asks for the whole council saves 52
        searches through 109,000 speeches (4 s).

        Über alle Namensformen (s. :data:`council.namensformen.GRUPPEN`). Die
        Personen-Seite blättert darin; die KI-Frage wählt daraus die zur Frage
        passenden (``embeddings.search_wortbeitraege_von_person``).

        **Der Nachname allein ist keine Person.** „Schilling" sind im Bestand
        Rita, Michael und Daniel Schilling. Bis 12/2026 bekam jeder von ihnen
        jeden solchen Beitrag: Auf der Seite von Daniel Schilling (Volt), eine
        Sitzung im Rat, standen 1.490 — fast alle von Rita Schilling (Grüne).
        Über alle Ratsmitglieder waren es rund 6.500 Beiträge von jemand
        anderem. Wer gemeint ist, sagt die Anwesenheitsliste der Sitzung
        (:meth:`_bare_speaker`).

        Einwohnerfragen zählen nicht mit: Ein Ratsmitglied fragt dort nicht,
        ein gleichnamiger Einwohner schon.
        """
        def zerlegen(n: str) -> tuple[str, str] | None:
            teile = [t for t in n.replace(".", " ").replace(",", " ").split()
                     if t.lower().rstrip(".") not in self._HONORIFICS
                     and t.lower() not in self._ANREDEN]
            return (teile[-1], teile[0] if len(teile) > 1 else "") if teile else None

        eigen = zerlegen(name)
        if not eigen:
            return []
        formen: list[tuple[str, str]] = [eigen]
        bekannte_teile: set[str] = set()
        for weitere in self.personen_namensformen(self._person_slug(name)):
            z = zerlegen(weitere)
            if z and z not in formen:
                formen.append(z)
            for t in weitere.replace(".", " ").replace(",", " ").split():
                bekannte_teile.add(t.lower())
                bekannte_teile.add(self._falte_namen(t))
        bekannt = frozenset(bekannte_teile)

        slug = self.person_slug(name)
        meine: dict[int, dict] = {}
        for nachname in dict.fromkeys(n for n, _ in formen):
            vornamen = [v for n, v in formen if n == nachname]
            namesakes = self._people_named(nachname)
            # Ein paar Dutzend Schreibweisen auf Tausende Beiträge: je
            # Schreibweise einmal vergleichen.
            arten: dict[str, set[str | None]] = {}
            rows = self.wortbeitraege_von_sprecher(nachname, limit=5000) if among is None else among
            for w in rows:
                if w["kind"] == "citizen_question":
                    continue
                speaker = w.get("speaker") or ""
                if speaker not in arten:
                    arten[speaker] = {self._name_match(speaker, v, nachname, bekannt) for v in vornamen}
                if "full" in arten[speaker] or (
                        "bare" in arten[speaker] and self._bare_speaker(w, namesakes, slug)):
                    meine[w["id"]] = w
        return sorted(meine.values(), key=lambda w: (w.get("session_date") or "", w["id"]), reverse=True)

    def speeches_of_surname(self, surname: str) -> list[dict]:
        """Die Beiträge aller mit diesem Nachnamen, neueste zuerst — für eine
        Frage, die nur „Schilling" sagt. Wo die Anwesenheitsliste es hergibt,
        trägt ``speaker`` den vollen Namen: So kann die Antwort die
        Namensvettern auseinanderhalten."""
        rows = self.wortbeitraege_von_sprecher(surname, limit=5000)
        namesakes = self._people_named(surname)
        for w in rows:
            if self._name_match(w.get("speaker") or "", "", surname) != "bare":
                continue
            who = [slug for slug in namesakes.people if self._bare_speaker(w, namesakes, slug)]
            if len(who) == 1:
                w["speaker"] = namesakes.names[who[0]]
        return rows

    def wortbeitraege_person(self, name: str, committee: str | None = None,
                             offset: int = 0, limit: int = 20) -> dict:
        """Wortbeiträge einer Person — seitenweise und nach Gremium filterbar.

        Gefiltert wird in Python statt in SQL: Die Zuordnung Sprecher→Person
        kennt Schreibvarianten (s. ``_spricht_diese_person``), die keine
        LIKE-Bedingung abbildet. Der Rohbestand je Person ist klein genug
        (Vielredner kommen auf ~800 Beiträge), um ihn einmal zu holen.

        Rückgabe: ``items`` (die angeforderte Seite), ``total`` (nach
        Gremien-Filter), ``overall`` (ohne Filter) und ``committees`` als Facetten
        mit Anzahl — damit die Oberfläche gleich sagen kann, wo etwas zu holen
        ist.

        Gesucht wird über **alle** Namensformen der Person (s.
        :data:`council.namensformen.GRUPPEN`): Die Protokolle schreiben denselben
        Menschen in einer Sitzung „Tim Harms" und in der nächsten „Ratsherr
        Ebbeke Harms" — beides gehört auf dieselbe Seite.
        """
        meine = self.speeches_of_person(name)

        from collections import Counter
        zaehler = Counter(w["committee"] for w in meine if w.get("committee"))
        gefiltert = [w for w in meine if not committee or w.get("committee") == committee]
        page = gefiltert[max(0, offset): max(0, offset) + max(1, min(limit, 100))]
        items = [{"kind": w["kind"], "agenda_item": w["top"], "text": w["text"],
                  "committee": w["committee"], "session_date": w["session_date"],
                  "ksinr": w["ksinr"], **item}
                 for w, item in zip(page, self.items_of(page))]
        return {
            "items": items,
            "total": len(gefiltert),
            "overall": len(meine),
            "committees": [{"committee": k, "n": n} for k, n in zaehler.most_common()],
        }

    def _items_at(self, speeches: list[dict]) -> dict[tuple[int, str], dict]:
        """(session, item number) → decision and official title, for the
        sessions of these speeches: the way from what someone said to what
        came of it. About four fifths of all speeches have a decision
        (measured 21.12.2026: 87,107 of 109,208); of the 19,314 that carry
        nothing but a number, 106 find no title."""
        sitzungen = sorted({int(w["ksinr"]) for w in speeches})
        if not sitzungen:
            return {}
        ph = ",".join("?" * len(sitzungen))
        out: dict[tuple[int, str], dict] = {}
        # Decisions first: they carry the numbering of the protocol, like the
        # speeches; the agenda may have been renumbered in the session.
        for r in self._conn.execute(
                f"SELECT id, ksinr, item_number, title FROM council_decisions "
                f"WHERE ksinr IN ({ph}) ORDER BY id", sitzungen):
            nummer = top_nummer(r["item_number"])
            if nummer:
                out.setdefault((r["ksinr"], nummer), {"decision_id": r["id"], "title": r["title"]})
        for r in self._conn.execute(
                f"SELECT ksinr, item_number, title FROM council_agenda_items "
                f"WHERE ksinr IN ({ph}) AND is_public = 1 ORDER BY id", sitzungen):
            nummer = top_nummer(r["item_number"])
            if nummer:
                out.setdefault((r["ksinr"], nummer), {"decision_id": None, "title": r["title"]})
        return out

    def save_wortbeitraege(self, ksinr: int, rows: list[dict]) -> int:
        """Beiträge einer Sitzung ersetzen (ein Protokoll = eine Wahrheit) —
        FTS und Embeddings der alten Zeilen werden mit abgeräumt. Auch ein
        LEERES Ergebnis markiert das Protokoll als erledigt (Formalien-
        Niederschriften), sonst kostete es jede Nacht erneut einen LLM-Call."""
        now = datetime.utcnow().isoformat(timespec="seconds")
        # The speech stays, the speaker whose lock is final does not.
        rows = person_lock_apply.for_storage(rows)
        with self._conn:
            # DELETEs per Subquery über ksinr, NICHT über eine vorab gelesene
            # ID-Liste: Läuft ein zweiter Save desselben Protokolls parallel,
            # wäre die Liste beim eigenen BEGIN schon veraltet und FTS-/
            # Embedding-Zeilen des anderen blieben als Waisen zurück
            # (Review-Befund zu #387).
            self._conn.execute(
                "DELETE FROM council_speeches_fts WHERE rowid IN "
                "(SELECT id FROM council_speeches WHERE ksinr = ?)", (ksinr,))
            self._conn.execute(
                "DELETE FROM council_speeches_embeddings WHERE contribution_id IN "
                "(SELECT id FROM council_speeches WHERE ksinr = ?)", (ksinr,))
            self._conn.execute("DELETE FROM council_speeches WHERE ksinr = ?", (ksinr,))
            self._conn.execute(
                "UPDATE council_protocols SET contributions_extracted_at = ? WHERE ksinr = ?",
                (now, ksinr))
            n = 0
            # Nennt das Protokoll beim Beitrag keine Fraktion, steht sie in der
            # Anwesenheitsliste desselben Protokolls. Bis 12/2026 füllte das nur
            # die Punkt-Seite beim Lesen; Personenseite, Frag den Rat und Quiz
            # sahen 5.460 Beiträge von Ratsmitgliedern ohne Partei.
            from council.arguments import faction_from_roster
            roster = [dict(a) for a in self._conn.execute(
                "SELECT name, party, role FROM council_attendance WHERE ksinr = ?", (ksinr,))]
            for pos, r in enumerate(rows):
                text = (r.get("text") or "").strip()
                if not text:
                    continue
                if not (r.get("party") or "").strip() and r.get("kind") in (None, "", "speech", "inquiry"):
                    r = {**r, "party": faction_from_roster(r.get("speaker"), roster)}
                cur = self._conn.execute(
                    "INSERT INTO council_speeches "
                    "(ksinr, position, kind, top, speaker, party, text, answer, extracted_at) "
                    "VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?)",
                    (ksinr, pos, r.get("kind") or "speech", r.get("top"),
                     r.get("speaker"), r.get("party"), text[:2000],
                     (r.get("answer") or "").strip()[:2000] or None, now))
                inhalt = " ".join(x for x in (r.get("speaker"), r.get("party"), r.get("top"),
                                              text, r.get("answer")) if x)
                self._conn.execute(
                    "INSERT INTO council_speeches_fts(rowid, content) VALUES (?, REPLACE(?, 'ß', 'ss'))",
                    (cur.lastrowid, person_lock.mask(inhalt)))
                n += 1
            return n

    def speeches_containing(self, ksinr: int, top_number: str, speaker: str, part: str) -> list[dict]:
        """The speeches of one speaker at one agenda item whose summary
        contains ``part`` word for word."""
        return [dict(r) for r in self._conn.execute(
            "SELECT id, speaker, party, top, text, answer FROM council_speeches "
            "WHERE ksinr = ? AND top LIKE ? AND speaker LIKE ? AND instr(text, ?) > 0",
            (ksinr, f"{top_number} %", f"%{speaker}%", part))]

    def correct_speech(self, speech: dict, text: str) -> None:
        """Give a speech (row of ``speeches_containing``) a new summary, with
        its search row. The vector is dropped; ``embeddings.
        embed_wortbeitraege_missing`` computes it anew."""
        content = " ".join(x for x in (speech["speaker"], speech["party"], speech["top"],
                                       text, speech["answer"]) if x)
        with self._conn:
            self._conn.execute("UPDATE council_speeches SET text = ? WHERE id = ?",
                               (text, speech["id"]))
            self._conn.execute(
                "UPDATE council_speeches_fts SET content = REPLACE(?, 'ß', 'ss') WHERE rowid = ?",
                (person_lock.mask(content), speech["id"]))
            self._conn.execute("DELETE FROM council_speeches_embeddings WHERE contribution_id = ?",
                               (speech["id"],))

    def speeches_with_bare_number(self) -> dict[int, list[dict]]:
        """Speeches whose ``top`` is a number without a title, per session."""
        out: dict[int, list[dict]] = {}
        for r in self._conn.execute(
                "SELECT id, ksinr, speaker, party, top, text, answer FROM council_speeches "
                "WHERE top GLOB '*[0-9]*' AND top NOT GLOB '*[a-zA-Z][a-zA-Z]*' ORDER BY ksinr, id"):
            out.setdefault(r["ksinr"], []).append(dict(r))
        return out

    def set_speech_titles(self, changed: list[tuple[dict, str]]) -> None:
        """Give speeches (rows of ``speeches_with_bare_number``) their title,
        with the search row. The vectors are dropped as in ``correct_speech``."""
        with self._conn:
            for speech, top in changed:
                content = " ".join(x for x in (speech["speaker"], speech["party"], top,
                                               speech["text"], speech["answer"]) if x)
                self._conn.execute("UPDATE council_speeches SET top = ? WHERE id = ?", (top, speech["id"]))
                self._conn.execute(
                    "UPDATE council_speeches_fts SET content = REPLACE(?, 'ß', 'ss') WHERE rowid = ?",
                    (person_lock.mask(content), speech["id"]))
                self._conn.execute(
                    "DELETE FROM council_speeches_embeddings WHERE contribution_id = ?", (speech["id"],))

    def protocol_raw_text(self, ksinr: int) -> str | None:
        row = self._conn.execute(
            "SELECT raw_text FROM council_protocols WHERE ksinr = ?", (ksinr,)).fetchone()
        return row[0] if row else None

    def ksinr_ohne_wortbeitraege(self, limit: int = 0) -> list[int]:
        """Protokolle mit Text, deren Wortbeitrags-Extraktion noch aussteht.
        Marker-Spalte statt NOT EXISTS: auch ein leeres Ergebnis gilt als
        erledigt; nur echte Fehlschläge (kein Save) kommen wieder dran."""
        sql = ("SELECT p.ksinr FROM council_protocols p "
               "WHERE p.raw_text IS NOT NULL AND p.status = 'ok' "
               "AND p.contributions_extracted_at IS NULL "
               "ORDER BY p.ksinr DESC")
        if limit:
            sql += f" LIMIT {int(limit)}"
        return [r[0] for r in self._conn.execute(sql).fetchall()]

    def ksinr_wortbeitraege_vor(self, stichtag: str, limit: int = 0) -> list[int]:
        """Protokolle, deren Wortbeiträge VOR ``stichtag`` extrahiert wurden —
        die Nachextraktion nach einer Prompt-Änderung. Wiederaufsetzbar: Der
        Save setzt den Marker neu, ein abgebrochener Lauf macht beim nächsten
        Mal mit dem Rest weiter."""
        sql = ("SELECT p.ksinr FROM council_protocols p "
               "WHERE p.raw_text IS NOT NULL AND p.status = 'ok' "
               "AND p.contributions_extracted_at < ? "
               "ORDER BY p.ksinr DESC")
        if limit:
            sql += f" LIMIT {int(limit)}"
        return [r[0] for r in self._conn.execute(sql, (stichtag,)).fetchall()]

    def wortbeitrag_ids_nach_art(self, kind: str) -> list[int]:
        """Alle Wortbeitrags-ids einer Art — Filter für den Zusagen-Kanal.
        Klein genug (1.437 Zusagen), um sie je Frage zu holen."""
        return [r[0] for r in self._conn.execute(
            "SELECT id FROM council_speeches WHERE kind = ?", (kind,))]

    def wortbeitrag_ids_with_text_words(self, words: list[str], limit: int = 30) -> list[int]:
        """Contributions whose text or agenda item contains EVERY word, newest first."""
        if not words:
            return []
        conds, params = [], []
        for w in words:
            conds.append("(w.text LIKE ? OR w.text LIKE ? OR w.top LIKE ? OR w.top LIKE ?)")
            cap = f"%{w[:1].upper()}{w[1:]}%"
            params += [f"%{w}%", cap, f"%{w}%", cap]
        rows = self._conn.execute(
            f"""SELECT w.id FROM council_speeches w
                LEFT JOIN council_sessions cs ON cs.ksinr = w.ksinr
                WHERE {' AND '.join(conds)}
                ORDER BY cs.session_date DESC, w.id LIMIT ?""", [*params, limit]).fetchall()
        return [int(r[0]) for r in rows]

    def wortbeitraege_by_ids(self, ids: list[int]) -> list[dict]:
        if not ids:
            return []
        ph = ",".join("?" * len(ids))
        rows = self._conn.execute(
            f"""SELECT w.id, w.ksinr, w.page, w.kind, w.top, w.speaker, w.party,
                       w.text, w.answer, cs.committee, cs.session_date
                FROM council_speeches w
                LEFT JOIN council_sessions cs ON cs.ksinr = w.ksinr
                WHERE w.id IN ({ph})""", ids).fetchall()
        by_id = {r["id"]: dict(r) for r in rows}
        return [by_id[i] for i in ids if i in by_id]

    def speech_ids_since(self, day: str) -> set[int]:
        """The ids of all speeches held on or after ``day`` (ISO date)."""
        return {r[0] for r in self._conn.execute(
            """SELECT w.id FROM council_sessions cs
               JOIN council_speeches w ON w.ksinr = cs.ksinr
               WHERE cs.session_date >= ?""", (day,))}

    def wortbeitraege_am_punkt(self, ksinr: int, top: str) -> list[dict]:
        """The speeches of one session at one agenda point, in the order of
        the minutes. ``top`` is the bare number ("6.1"); the minutes write it
        in front of the title ("6.1 Stadion Oldenburg …")."""
        nummer = str(top or "").strip()
        if not nummer:
            return []
        rows = self._conn.execute(
            """SELECT w.id, w.ksinr, w.top, w.speaker, w.party, w.text, w.page,
                      cs.committee, cs.session_date
               FROM council_speeches w
               LEFT JOIN council_sessions cs ON cs.ksinr = w.ksinr
               WHERE w.ksinr = ? AND w.kind = 'speech'
               ORDER BY w.position""", (int(ksinr),)).fetchall()
        return [dict(r) for r in rows
                if str(r["top"] or "").strip() == nummer
                or str(r["top"] or "").strip().startswith(nummer + " ")]

    def protokoll_seiten_grundlage(self, ksinr: int) -> tuple[str, list[int]] | None:
        """(raw_text, page_offsets) eines Protokolls — oder None, wenn die
        Offsets fehlen (Altbestand vor dem Backfill)."""
        row = self._conn.execute(
            "SELECT raw_text, page_offsets FROM council_protocols WHERE ksinr = ?",
            (ksinr,)).fetchone()
        if row is None or not row["raw_text"] or not row["page_offsets"]:
            return None
        try:
            offsets = json.loads(row["page_offsets"])
        except (ValueError, TypeError):
            return None
        if not isinstance(offsets, list) or not offsets:
            return None
        return row["raw_text"], [int(o) for o in offsets]

    def wortbeitraege_ohne_seite(self, ksinr: int) -> list[dict]:
        """Beiträge eines Protokolls, deren Fundstellen-Seite noch fehlt."""
        return [dict(r) for r in self._conn.execute(
            "SELECT id, speaker, text FROM council_speeches "
            "WHERE ksinr = ? AND page IS NULL", (ksinr,))]

    def set_wortbeitrag_seite(self, contribution_id: int, page: int) -> None:
        with self._conn:
            self._conn.execute("UPDATE council_speeches SET page = ? WHERE id = ?",
                               (page, contribution_id))

    def ksinr_mit_beitraegen_ohne_offsets(self, limit: int = 0) -> list[int]:
        """Protokolle mit Wortbeiträgen, aber ohne Seiten-Offsets — die
        Arbeitsliste des Backfills (Re-Download nötig)."""
        sql = ("SELECT DISTINCT w.ksinr FROM council_speeches w "
               "JOIN council_protocols p ON p.ksinr = w.ksinr "
               "WHERE p.page_offsets IS NULL AND p.document_url IS NOT NULL "
               "ORDER BY w.ksinr DESC")
        if limit:
            sql += f" LIMIT {int(limit)}"
        return [r[0] for r in self._conn.execute(sql)]

    @staticmethod
    def _top_schluessel(text: str | None) -> tuple[str | None, str]:
        """TOP-Angabe → (Nummer, normalisierter Titel).

        Die Extraktion schreibt mal „10 Fliegerhorst …“, mal nur den Titel, mal
        „Ö 6.1“ — und die Tagesordnung führt denselben Punkt gern mit Zusatz
        („- Bericht“, „- Beschluss“). Beides wird hier eingeebnet, damit
        Beschluss und Wortbeitrag über dieselbe Station zusammenfinden.
        """
        t = " ".join((text or "").split())
        m = re.match(r"^(?:ö|n|ö\.|n\.)?\s*(\d+(?:\.\d+)*)\b[\s.:-]*(.*)$", t, re.I)
        nummer, rest = (m.group(1), m.group(2)) if m else (None, t)
        rest = re.sub(r"\s*[-–]\s*(bericht|beschluss|sachstandsbericht|antrag|"
                      r"vorlage|sachstand)\s*$", "", rest, flags=re.I)
        rest = re.sub(r"[^0-9a-zäöüß]+", " ", rest.lower().replace("ß", "ss")).strip()
        return nummer, rest

    def title_frequencies(self, words: list[str]) -> dict[str, int]:
        """How many decision titles contain each word (case-insensitive for the
        first letter, so „trinkwasserspender" matches the noun in a title).
        Used to tell a carrying term of a question from a common one."""
        out: dict[str, int] = {}
        for w in words:
            row = self._conn.execute(
                "SELECT COUNT(*) FROM council_decisions WHERE title LIKE ? OR title LIKE ?",
                (f"%{w}%", f"%{w[:1].upper()}{w[1:]}%")).fetchone()
            out[w] = int(row[0]) if row else 0
        return out

    def decision_ids_mit_titelwort(self, word: str, limit: int = 12) -> list[int]:
        """Beschlüsse, deren Titel ``word`` als Wortteil trägt (wie
        :meth:`title_frequencies`: „gutscheinsystem“ trifft „des
        Gutscheinsystems“), neueste zuerst — für ``qa.titel_anker_ids``."""
        return [r[0] for r in self._conn.execute(
            "SELECT d.id FROM council_decisions d JOIN council_sessions cs ON cs.ksinr = d.ksinr "
            "WHERE d.kind = 'decision' AND (d.title LIKE ? OR d.title LIKE ?) "
            "ORDER BY cs.session_date DESC LIMIT ?",
            (f"%{word}%", f"%{word[:1].upper()}{word[1:]}%", limit))]

    def wortbeitraege_zu_beschluessen(self, decisions: list[dict], max_gesamt: int = 6,
                                      max_je_top: int = 4,
                                      speaker: str = "", person: str = "") -> list[dict]:
        """Die Debatte, die zu diesen Beschlüssen GEHÖRT — über die Station,
        nicht über Wortähnlichkeit.

        Warum es das braucht: Die semantische Suche findet nur Beiträge, die im
        Wortfeld der Frage liegen. Die Aussprache zu einem Bericht benutzt aber
        die Sprache der Sache — auf die Frage „Sondermüll im Schießstand?“
        antwortet das Protokoll mit Vinylchlorid, Zu- und Abstrom, Messpunkten.
        Diese Beiträge fielen durch jedes Wortfeld-Raster, obwohl sie zum
        zitierten Bericht gehören (Befund an der Fliegerhorst-Antwort vom
        10.08.2026). Zugehörigkeit ist hier das bessere Signal als Ähnlichkeit.

        Gekoppelt wird über Sitzung (ksinr) UND Tagesordnungspunkt; Sammel-TOPs
        („Anfragen und Anregungen“) bleiben außen vor, und die Menge ist hart
        gedeckelt — der Kanal soll ergänzen, nicht den Kontext fluten.
        """
        stationen: dict[int, list[tuple[str | None, str, int]]] = {}
        for d in decisions:
            ks = d.get("ksinr")
            if not ks:
                continue
            nummer, title = self._top_schluessel(d.get("title"))
            # item_number ist die verlässlichere Nummer (title trägt sie selten).
            nr = str(d.get("item_number") or "").strip() or nummer
            if not title or any(s in title for s in self._SAMMEL_TOPS):
                continue
            stationen.setdefault(int(ks), []).append((nr, title, d["id"]))
        if not stationen:
            return []
        ph = ",".join("?" * len(stationen))
        sprecher_filter = " AND w.speaker LIKE ?" if speaker.strip() else ""
        params: list = list(stationen)
        if sprecher_filter:
            params.append(f"%{speaker.strip()}%")
        rows = self._conn.execute(
            f"""SELECT w.id, w.ksinr, w.page, w.kind, w.top, w.speaker, w.party,
                       w.text, w.answer, cs.committee, cs.session_date
                FROM council_speeches w
                LEFT JOIN council_sessions cs ON cs.ksinr = w.ksinr
                WHERE w.ksinr IN ({ph}) AND w.top IS NOT NULL{sprecher_filter}
                ORDER BY cs.session_date DESC, w.id""", params).fetchall()
        if person:
            # Der Nachname allein nähme die Namensvettern mit.
            eigene = {w["id"] for w in self.speeches_of_person(person)}
            rows = [r for r in rows if r["id"] in eigene]
        treffer: list[dict] = []
        je_top: dict[tuple[int, str], int] = {}
        for r in rows:
            w_nr, w_titel = self._top_schluessel(r["top"])
            # Ein TOP nur als Nummer („7") passt über die Nummer. Ein
            # Sammel-TOP kann so nicht durchrutschen: Die Stationen oben
            # führen keine.
            if (not w_titel and not w_nr) or any(s in w_titel for s in self._SAMMEL_TOPS):
                continue
            for d_nr, d_titel, did in stationen[r["ksinr"]]:
                # Titel-Enthaltensein in beide Richtungen: Die Tagesordnung
                # kürzt mal den Beschluss-, mal den Protokoll-Titel.
                passt = (bool(w_titel) and (d_titel in w_titel or w_titel in d_titel)) or (
                    bool(w_nr) and bool(d_nr) and w_nr == d_nr)
                if not passt:
                    continue
                key = (r["ksinr"], d_titel)
                if je_top.get(key, 0) >= max_je_top:
                    break
                je_top[key] = je_top.get(key, 0) + 1
                treffer.append({**dict(r), "zu_beschluss": did})
                break
            if len(treffer) >= max_gesamt:
                break
        return treffer

    def search_wortbeitraege_fts(self, query: str, limit: int = 20) -> list[tuple]:
        """BM25 über die Beiträge → ``[(contribution_id, score)]``; Fehler → leer.
        Term-Aufbereitung wie bei search_presse_fts (OR-Verknüpfung)."""
        terms = [t for t in re.findall(r"[0-9a-zäöü]+", query.lower().replace("ß", "ss"))
                 if len(t) >= 3][:12]
        if not terms:
            return []
        try:
            rows = self._conn.execute(
                "SELECT rowid, rank FROM council_speeches_fts "
                "WHERE council_speeches_fts MATCH ? ORDER BY rank LIMIT ?",
                (" OR ".join(terms), limit)).fetchall()
            return [(r[0], -float(r[1])) for r in rows]
        except sqlite3.OperationalError as fehler:
            if not tabelle_fehlt(fehler):
                raise
            return []

    def wortbeitraege_missing_embeddings(self) -> list[dict]:
        rows = self._conn.execute(
            """SELECT w.id, w.text, w.speaker, w.top FROM council_speeches w
               LEFT JOIN council_speeches_embeddings e ON e.contribution_id = w.id
               WHERE e.contribution_id IS NULL""").fetchall()
        return [dict(r) for r in rows]

    def replace_wortbeitrag_embedding(self, contribution_id: int, text_hash: str, vector: bytes) -> None:
        from council.vector_mmap import bump_generation
        with self._conn:
            self._conn.execute(
                "INSERT OR REPLACE INTO council_speeches_embeddings (contribution_id, text_hash, vector) "
                "VALUES (?, ?, ?)", (contribution_id, text_hash, vector))
            bump_generation(self._conn, "wortbeitraege", -1)

    def wortbeitraege_embedding_rows(self) -> list[tuple]:
        return self._conn.execute(
            "SELECT contribution_id, vector FROM council_speeches_embeddings").fetchall()

    def iter_wortbeitraege_embeddings(self) -> tuple[int, Iterator[tuple[int, bytes]]]:
        """Stream ``(contribution_id, vector)`` tuples without buffering all rows in RAM."""
        count = int(self._conn.execute("SELECT COUNT(*) FROM council_speeches_embeddings").fetchone()[0])

        def _gen() -> Iterator[tuple[int, bytes]]:
            cur = self._conn.cursor()
            cur.row_factory = None  # type: ignore[assignment]
            try:
                cur.execute(
                    "SELECT contribution_id, vector FROM council_speeches_embeddings "
                    "ORDER BY contribution_id"
                )
                while batch := cur.fetchmany(1024):
                    yield from batch
            finally:
                cur.close()

        return count, _gen()

    def wortbeitraege_sitzungsdaten(self) -> dict[int, str]:
        """Sitzungsdatum je eingebettetem Wortbeitrag — damit die Suche alte
        Reden dämpfen kann (``embeddings._wb_daten``)."""
        return dict(self._conn.execute(
            "SELECT e.contribution_id, s.session_date FROM council_speeches_embeddings e "
            "JOIN council_speeches w ON w.id = e.contribution_id "
            "JOIN council_sessions s ON s.ksinr = w.ksinr").fetchall())

    def wortbeitraege_embeddings_version(self) -> str:
        """Billiger Cache-Schlüssel für die In-Memory-Matrix."""
        from council.vector_mmap import read_generation_str
        row = self._conn.execute(
            "SELECT COUNT(*), COALESCE(MAX(contribution_id), 0) "
            "FROM council_speeches_embeddings").fetchone()
        return read_generation_str(self._conn, "wortbeitraege", f"{row[0]}-{row[1]}")
