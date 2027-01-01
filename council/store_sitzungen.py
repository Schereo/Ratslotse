"""Sitzungen: Termine, Tagesordnungen, Gremien, Wochenvorschau.

Siebter Schnitt an ``store.py``. Hier liegt der Kalender des Rats: was wann
wo tagt, was daraufsteht, was sich daran geändert hat — und die
Wochenvorschau, die aus all dem eine Seite macht.

Nicht mitgekommen sind die Wortbeitrags- und Video-Abfragen, obwohl sie über
Sitzungen gehen: Sie gehören dem, wonach sie fragen.
"""
from __future__ import annotations

import json
import logging
import re
from datetime import date, datetime, UTC
from typing import TYPE_CHECKING

from council import ris
from council.scraper import CouncilSession
from council.store_basis import StoreBasis
from council.store_wortbeitraege import WortbeitraegeMixin
from kern import features

if TYPE_CHECKING:
    from council.vorlage_felder import TemplateFields


def dokument_id(url: str | None) -> int | None:
    """Die getfile-Kennung aus einer Ratsinfo-URL."""
    m = ris.GETFILE_ID.search(url or "")
    return int(m.group(1)) if m else None


def _punkt_nummer(n: str | None) -> list[str]:
    """„Ö 6" → „6", „Ö9" → „9", „10.2/10.3" → beide."""
    return [re.sub(r"^\D+", "", t).strip() for t in (n or "").split("/") if t.strip()]


def _titel_je_nummer(punkte: list[dict]) -> dict[str, str]:
    """Nummer ohne Präfix → Titel, für ``course.decision_fits``."""
    out: dict[str, str] = {}
    for p in punkte:
        for n in _punkt_nummer(p["item_number"]):
            out.setdefault(n, p["title"])
    return out


class SitzungenMixin(StoreBasis):
    """Die Sitzungs-Abfragen — nur zum Mitvererben."""

    def decision_ids_im_zeitraum(self, von: str, bis: str) -> list[int]:
        """Beschlüsse (ohne Teilabstimmungen) aus Sitzungen zwischen ``von`` und
        ``bis`` (je ``YYYY-MM-DD``, beide eingeschlossen) — das Fenster für die
        Zeitanker der KI-Frage (``qa.zeit_anker_ids``)."""
        return [r[0] for r in self._conn.execute(
            "SELECT d.id FROM council_decisions d JOIN council_sessions cs ON cs.ksinr = d.ksinr "
            "WHERE d.kind = 'decision' AND cs.session_date BETWEEN ? AND ?", (von, bis))]

    def last_minutes_date(self) -> str | None:
        """Day of the latest session whose minutes have been read."""
        return self._conn.execute(
            """SELECT MAX(cs.session_date) FROM council_sessions cs
               WHERE EXISTS (SELECT 1 FROM council_decisions d WHERE d.ksinr = cs.ksinr)""").fetchone()[0]

    def archive_start(self) -> str | None:
        """Date of the earliest session in the archive (``YYYY-MM-DD``), or
        ``None`` on an empty database. Read from the data, not a constant: a
        backfill of older years moves it without anyone touching this."""
        row = self._conn.execute("SELECT MIN(session_date) FROM council_sessions").fetchone()
        return row[0] if row and row[0] else None

    def meldewuerdige_beschluss_ids(self, ids, *, sitzung_seit: str,
                                    protokoll_seit: str) -> set[int]:
        """Welche dieser Beschlüsse eine Mail wert sind — Sitzung nicht zu alt,
        Protokoll frisch da. Die Stichtage kommen aus
        ``council.topic_intel.meldestichtage``; dort steht, warum es beide
        braucht. Ohne ``available_at`` gilt ein Protokoll als alt."""
        ids = [int(i) for i in ids]
        if not ids:
            return set()
        ph = ",".join("?" * len(ids))
        return {r[0] for r in self._conn.execute(
            f"""SELECT d.id FROM council_decisions d
                JOIN council_sessions cs ON cs.ksinr = d.ksinr
                JOIN council_protocols p ON p.ksinr = d.ksinr
                WHERE d.id IN ({ph}) AND cs.session_date >= ?
                  AND COALESCE(p.available_at, '') >= ?""",
            (*ids, sitzung_seit, protokoll_seit))}

    #: Die Eimer eines Tagesordnungs-Diffs. NUR die oberste Ebene — `anlagen`
    #: ist dort ein Eimer, INNERHALB eines Punktes aber dessen Anlagenliste,
    #: und die heißt weiter so.
    _DIFF_EIMER = {
        "neu": "new", "entfernt": "removed", "verschoben": "moved",
        "umformuliert": "reworded", "vorlage": "template", "anlagen": "attachments",
    }

    # Kommende Sitzungen kommen aus ZWEI Quellen: echten Sitzungen mit
    # Tagesordnung und bloß terminierten aus dem Kalender. Liste und Zählung
    # müssen dieselbe Menge meinen — deshalb steht die Bedingung genau einmal
    # hier und wird von beiden benutzt.
    _UPCOMING_FROM = """
        FROM (
            SELECT cs.ksinr, cs.committee, cs.session_date, cs.session_time, cs.location,
                   COUNT(ci.id) AS n_items
            FROM council_sessions cs
            LEFT JOIN council_agenda_items ci ON ci.ksinr = cs.ksinr
            WHERE cs.session_date >= ?
            GROUP BY cs.ksinr
            UNION ALL
            SELECT NULL AS ksinr, ss.committee, ss.session_date, ss.session_time, ss.location,
                   0 AS n_items
            FROM council_scheduled_sessions ss
            WHERE ss.session_date >= ?
              AND NOT EXISTS (
                  SELECT 1 FROM council_sessions cs2
                  WHERE cs2.committee = ss.committee AND cs2.session_date = ss.session_date
              )
        )
    """

    #: Tagesordnungspunkte, die in jeder Sitzung stehen und niemanden
    #: interessieren. Am Bestand gemessen: 20 von 53 kommenden TOPs.
    #: „- Bericht der Verwaltung" ist ein ZUSATZ, kein Punkt: Er hängt an den
    #: spannendsten Titeln der Woche („Ermittlungen Abfallentsorgung
    #: Fliegerhorst (CDU-Fraktion) - Bericht der Verwaltung"). Ein auf das
    #: Zeilenende verankertes Muster warf davon neun weg, darunter fast alle
    #: Fraktionsanträge — deshalb greift die Formalie nur, wenn der Punkt
    #: NICHTS ANDERES ist als diese Floskel.
    _FORMALIE_RE = re.compile(
        r"Beschlussf[äa]higkeit|Genehmigung der Tagesordnung|Genehmigung des Protokolls|"
        r"Einwohnerfragestunde|^Mitteilungen|Anfragen und Anregungen|Verschiedenes|"
        r"^\s*Bericht(?:e)? der Verwaltung\s*$|Wahl der Schriftf[üu]hrung",
        re.IGNORECASE)

    #: „(CDU-Fraktion vom 10.06.2026)", „(Fraktionen BSW und SPD)", „(FDP-Fraktion …)"
    _ANTRAG_RE = re.compile(r"\(\s*(?:die\s+)?(?:Fraktion(?:en)?|Gruppe|Ratsherr|Ratsfrau)\b|"
                            r"[A-ZÄÖÜ][\wÄÖÜäöüß/. ]{1,24}-Fraktion\b", re.IGNORECASE)

    _PERSONALIE_RE = re.compile(
        r"Berufung|Umbesetzung|Bestellung\s+(?:eines|einer)|"
        r"Wahl\s+(?:des|der|eines|einer)\s+(?:stellv|Vorsitz|Schriftf)|"
        r"beratende[sn]?\s+Mitglied", re.IGNORECASE)

    #: Bindende Gegenstände: Was hier greift, wirkt über den Tag hinaus —
    #: Satzungen, Gebühren, Haushalt, Bauleitplanung, Verträge, Grundsätze.
    #: Genau die Rubrik „Bindungswirkung" des Tragweite-Prompts, nur als Regel.
    _BINDEND_RE = re.compile(
        r"Satzung|Geb[üu]hren|Beitrags|Entgelt|Haushalt|Nachtragshaushalt|"
        r"Bebauungsplan|Fl[äa]chennutzungsplan|Bauleitplan|Grundsatzbeschluss|"
        r"Vertrag|Vereinbarung|Konzession|Verordnung|Richtlinie", re.IGNORECASE)

    #: Wo entschieden wird, wiegt schwerer als wo vorberaten wird. Der Rat und
    #: der Verwaltungsausschuss binden die Stadt, ein Fachausschuss bereitet vor.
    _GREMIUM_GEWICHT = ((("stadtrat", "rat der stadt"), 1.5), (("verwaltungsausschuss",), 1.0))

    #: Ab hier gilt ein Punkt als Schwerpunkt der Woche und wird hervorgehoben.
    #: Darunter zeigt die Karte ihre Zeilen ohne Hervorhebung — lieber kein
    #: Schwerpunkt als ein behaupteter.
    TOP_MINDEST = 60

    #: Mehr als zwei Hervorhebungen entwerten sich gegenseitig.
    TOP_MAX = 2

    #: Unter diesem Wert kommt ein Punkt gar nicht auf die Karte. Skala ist die
    #: Tragweite (0–100, s. council/impact.py): 20 ≈ Bericht zur Kenntnis,
    #: 35 ≈ Maßnahme an einer Einrichtung. Darunter lohnt keine Zeile.
    WICHTIG_MINDEST = 30

    #: Lazy geladener Wiederkehr-Zähler (s. _wiederkehr).
    _wiederkehr_cache: dict[str, int] | None = None

    #: „(CDU-Fraktion vom 14.07.2026)" → Antragsteller „CDU-Fraktion"; der
    #: Zusatz frisst sonst die halbe Zeile auf der Karte (im Browser gesehen).
    _ANTRAGSTELLER_RE = re.compile(
        r"\s*\(\s*(?:die\s+)?(?P<wer>[^)]*?)\s*(?:vom\s+\d{1,2}\.\d{1,2}\.\d{2,4})?\s*\)")

    #: Verfahrens-Anhängsel am Titelende, die auf der Karte nichts erklären.
    _TITEL_ANHANG_RE = re.compile(
        r"\s*[-–]\s*(?:\w*[Aa]ntrag mit Bericht der Verwaltung|Bericht(?:e)? der Verwaltung|"
        r"Beschlussantrag|Berichtsantrag|Beschlussvorlage|Berichtsvorlage|Antrag|Bericht|Beschluss|Vorlage|"
        r"Kenntnisnahme)\s*$",
        re.IGNORECASE)

    #: „Ö 11.3" → Präfix „Ö", Nummer „11.3". Das Präfix ist zugleich der
    #: Öffentlichkeitsmarker (Ö/N) und gehört zur Nummer, nicht davor weg.
    _TOP_NUMMER_RE = re.compile(r"^\s*([A-Za-zÖÄÜöäü]+)\s+([\d.]+?)\.?\s*$")

    #: Wörter, die in Tagesordnungs-Überschriften stehen, ohne einen
    #: Gegenstand zu benennen — sie dürfen keine Gruppe begründen.
    _RUBRIK_WORTE = frozenset({
        "antraege", "antrag", "fraktionen", "fraktion", "gruppen", "gruppe",
        "ratsund", "ausschussmitglieder", "mitglieder", "berichte", "bericht",
        "anfragen", "anregungen", "mitteilungen", "verschiedenes", "verwaltung",
        "beschluss", "beschluesse", "vorlagen", "sonstiges", "genehmigung",
        "protokolle", "protokolls", "tagesordnung", "oeffentlicher", "teil",
    })

    #: Titel auf seinen Kern eindampfen, damit „Annahme von Zuwendungen durch
    #: den Rat - Beschluss (ungeändert beschlossen)" und dieselbe Zeile drei
    #: Sitzungen später als EIN Punkt zählen: Klammern raus, Zahlen zu #,
    #: Ergebniszusatz weg.
    _WIEDERKEHR_UNWICHTIG = re.compile(
        r"\([^)]*\)|\b(?:ungeändert|geändert)\s+beschlossen\b|"
        r"\s+-\s+(?:beschluss|bericht|antrag|vorlage)\b", re.IGNORECASE)

    # Zwei Muster, die nur die Wochenvorschau braucht — deshalb hier und
    # nicht im Kern (tests/test_store_groesse.py hält die Tür zu).
    #: „Änderungsantrag der CDU-Fraktion vom 10.06.2026" — der Absender als
    #: Titel, nicht in Klammern. ``art`` und ``wer`` bleiben, das Datum geht.
    _ANTRAG_IM_TITEL_RE = re.compile(
        r"^\s*(?P<art>(?:Änderungs|Ergänzungs|Zusatz)?[Aa]ntrag)\s+(?:der|des|von)\s+"
        r"(?P<wer>.+?)\s+vom\s+\d{1,2}\.\d{1,2}\.\d{2,4}\s*$")
    #: Ein Antrag, der einen anderen Antrag ändert — er hängt unter ihm und
    #: nennt den Gegenstand nicht selbst (s. ``wochenvorschau``).
    _AENDERUNGSANTRAG_RE = re.compile(r"^\s*(?:Änderungs|Ergänzungs|Zusatz)antrag\b", re.IGNORECASE)

    def _agenda_diff_schluessel_neu(self) -> None:
        """Die Eimer-Namen in `agenda_changes.diff_json` nachziehen — einmalig.

        Der Diff liegt als JSON in der Zeile; seine obersten Schlüssel sind
        das Vokabular, das die Chronik einer Sitzung liest. Zieht der Code auf
        Englisch um und der Bestand nicht, zeigt die Chronik zu jeder alten
        Änderung „nichts geändert" — ohne Fehler.
        """
        import json as _js
        with self._conn:
            self._conn.execute(
                "CREATE TABLE IF NOT EXISTS council_migration_marks ("
                "marke TEXT PRIMARY KEY, gesetzt_am TEXT NOT NULL)")
        marke = "agenda_diff_eimer_englisch"
        if self._conn.execute(
                "SELECT 1 FROM council_migration_marks WHERE marke = ?", (marke,)).fetchone():
            return
        spalten = {r[1] for r in self._conn.execute("PRAGMA table_info(agenda_changes)")}
        if "diff_json" not in spalten:
            # Noch keine Diffs (frische Datenbank; die Spalte kommt weiter
            # unten in `_migrate` leer dazu) — nichts umzuschreiben, also die
            # Marke gleich setzen. Sonst holt der ZWEITE Start sie nach und
            # schreibt, obwohl er nur lesen sollte
            # (Wächter: tests/test_store_start_neben_schreiber.py).
            with self._conn:
                self._conn.execute(
                    "INSERT OR REPLACE INTO council_migration_marks(marke, gesetzt_am) "
                    "VALUES (?, datetime('now'))", (marke,))
            return
        geaendert = []
        for rid, roh in self._conn.execute(
                "SELECT rowid, diff_json FROM agenda_changes WHERE diff_json IS NOT NULL"):
            try:
                daten = _js.loads(roh)
            except (ValueError, TypeError):
                continue
            if not isinstance(daten, dict):
                continue
            neu = {self._DIFF_EIMER.get(k, k): v for k, v in daten.items()}
            if neu != daten:
                geaendert.append((_js.dumps(neu, ensure_ascii=False), rid))
        with self._conn:
            if geaendert:
                self._conn.executemany(
                    "UPDATE agenda_changes SET diff_json = ? WHERE rowid = ?", geaendert)
            self._conn.execute(
                "INSERT OR REPLACE INTO council_migration_marks(marke, gesetzt_am) "
                "VALUES (?, datetime('now'))", (marke,))
        if geaendert:
            logging.getLogger("ratslotse.council.store").warning(
                "Tagesordnungs-Diffs umgeschrieben: %d Zeilen", len(geaendert))

    def _question_files_renamed(self) -> None:
        """Take the raw file names of question times out of the stock — once.

        They can hold the surname of the resident who asks. New ones never get
        in (``council/scraper.py``); this covers the rows, the kept versions of an
        agenda and the diffs between them from before 12/2026. The city's own page still has the original."""
        from council import citizen_questions as cq  # noqa: PLC0415

        with self._conn:
            self._conn.execute(
                "CREATE TABLE IF NOT EXISTS council_migration_marks ("
                "marke TEXT PRIMARY KEY, gesetzt_am TEXT NOT NULL)")
        mark = "question_files_neutral"
        if self._conn.execute("SELECT 1 FROM council_migration_marks WHERE marke = ?", (mark,)).fetchone():
            return
        groups: dict[tuple, list[dict]] = {}
        stored: list[tuple[str, str, str, int]] = []
        if self._conn.execute("SELECT 1 FROM sqlite_master WHERE name = 'council_agenda_attachments'").fetchone():
            for r in self._conn.execute(
                    "SELECT aa.id, aa.ksinr, aa.item_number, aa.label, i.title FROM council_agenda_attachments aa "
                    "JOIN council_agenda_items i ON i.ksinr = aa.ksinr AND i.item_number = aa.item_number "
                    "WHERE i.title LIKE '%inwohner%frage%' ORDER BY aa.id"):
                if cq.QUESTION_TIME_RE.match(r["title"] or ""):
                    groups.setdefault((r["ksinr"], r["item_number"]), []).append({"id": r["id"], "label": r["label"]})
        for table, column in (("agenda_changes", "diff_json"), ("agenda_snapshots", "items_json")):
            if column not in {r[1] for r in self._conn.execute(f"PRAGMA table_info({table})")}:
                continue
            for r in self._conn.execute(  # noqa: S608 — names from the line above
                    f"SELECT rowid AS rid, {column} AS js FROM {table} WHERE {column} LIKE '%inwohner%frage%'"):
                try:
                    old = json.loads(r["js"])
                except ValueError:
                    continue
                new = cq.neutral_items(old)
                if new != old:
                    stored.append((table, column, json.dumps(new, ensure_ascii=False), r["rid"]))
        with self._conn:
            # Only with rows: on a fresh database the tables do not exist yet.
            if groups:
                self._conn.executemany("UPDATE council_agenda_attachments SET label = ? WHERE id = ?",
                                       [(f["label"], f["id"]) for files in groups.values() for f in cq.neutral(files)])
            for table, column, js, rid in stored:
                self._conn.execute(f"UPDATE {table} SET {column} = ? WHERE rowid = ?", (js, rid))  # noqa: S608
            self._conn.execute("INSERT OR REPLACE INTO council_migration_marks (marke, gesetzt_am) "
                               "VALUES (?, datetime('now'))", (mark,))

    def save_session(self, session: CouncilSession) -> None:
        now = datetime.utcnow().isoformat(timespec="seconds")
        with self._conn:
            self._conn.execute(
                """INSERT OR REPLACE INTO council_sessions
                   (ksinr, committee, session_date, session_time, location, fetched_at)
                   VALUES (?, ?, ?, ?, ?, ?)""",
                (session.ksinr, session.committee, session.session_date,
                 session.session_time, session.location, now),
            )
            # An item that is still the same one keeps its id: files and plans
            # (council_matter_items, council_plan_items) point at it, and
            # check_protocols reads old sessions again every day.
            from council.course import strip_result  # noqa: PLC0415
            stored = {r[1]: r for r in self._conn.execute(
                "SELECT id, item_number, template_number, title FROM council_agenda_items WHERE ksinr = ?",
                (session.ksinr,))}

            def same(old, i) -> bool:
                return (old[2] == i.template_number if old[2] and i.template_number
                        else strip_result(old[3]) == strip_result(i.title))

            def same_id(i) -> int | None:
                old = stored.get(i.item_number)
                return old[0] if old is not None and same(old, i) else None

            self._texts_follow_items(session.ksinr, {
                nr: {"title": strip_result(r[3]), "template_number": r[2] or ""} for nr, r in stored.items()
            }, {i.item_number: {"title": strip_result(i.title), "template_number": i.template_number or ""}
                for i in session.agenda_items})
            self._conn.execute(
                "DELETE FROM council_agenda_items WHERE ksinr = ?", (session.ksinr,)
            )
            self._conn.executemany(
                """INSERT OR IGNORE INTO council_agenda_items
                   (id, ksinr, item_number, title, template_number, kvonr, is_public)
                   VALUES (?, ?, ?, ?, ?, ?, ?)""",
                [
                    (same_id(i), session.ksinr, i.item_number, i.title,
                     i.template_number, i.kvonr, int(i.is_public))
                    for i in session.agenda_items
                ],
            )
            # Schon gelesene Texte überleben das Neu-Einlesen: Jeder Lauf von
            # check_council ersetzt die Anlagen einer kommenden Sitzung, und
            # ohne diese Übernahme wäre ein Text, den der MCP-Server auf Zuruf
            # nachgeladen hat (``get_attachment``), am nächsten Morgen wieder
            # weg. ``""`` heißt „geladen, aber Scan“ und wird ebenso übernommen.
            gelesen = {r[0]: r[1] for r in self._conn.execute(
                "SELECT url, raw_text FROM council_agenda_attachments "
                "WHERE ksinr = ? AND raw_text IS NOT NULL", (session.ksinr,))}
            self._conn.execute(
                "DELETE FROM council_agenda_attachments WHERE ksinr = ?", (session.ksinr,)
            )
            self._conn.executemany(
                """INSERT OR IGNORE INTO council_agenda_attachments
                   (ksinr, item_number, label, url, raw_text, document_id) VALUES (?, ?, ?, ?, ?, ?)""",
                [
                    (session.ksinr, i.item_number, a.get("label") or "Anlage",
                     a.get("url") or "",
                     a.get("raw_text") or gelesen.get(a.get("url") or ""),
                     dokument_id(a.get("url")))
                    for i in session.agenda_items
                    for a in (getattr(i, "anlagen", None) or [])
                    if a.get("url")
                ],
            )

    #: Texts written per agenda item. They cost a model call and survive
    #: ``save_session``, which replaces the items themselves.
    ITEM_TEXT_TABLES = ("agenda_item_summaries", "agenda_item_impact", "agenda_item_social")

    def _texts_follow_items(self, ksinr: int, before: dict[str, dict], after: dict[str, dict]) -> dict[str, int]:
        """An item that got another number takes its texts along; a number that
        now belongs to another item loses them.

        An urgent motion added on the day moves everything below it by one. The
        texts hang on the number, and nobody writes new ones for a session that
        is over: on 28.09.2026 the council's donations carried the sentence on
        the building department's statutes, and „wichtig" sat on the wrong items
        (47 texts in six sessions until 24.12.2026).

        ``before`` and ``after``: number → ``title`` (without the result) and
        ``template_number``. Runs inside the caller's transaction. A moved text
        is dated to now, or ``scripts/realign_item_texts.py`` would take it for
        one of the old numbering and move it again."""
        from council.course import renumbered  # noqa: PLC0415
        where = renumbered(before, after)
        moved = {old: new for old, new in where.items() if new and new != old}
        # An agenda that lost most of its items is more likely a page read
        # halfway than a changed agenda: then only what is certainly wrong goes.
        complete = sum(1 for new in where.values() if new) * 2 >= len(before)
        gone = [old for old, new in where.items() if new is None and (complete or old in after)]
        count = {"moved": 0, "dropped": 0}
        if not moved and not gone:
            return count
        now = datetime.utcnow().isoformat(timespec="seconds")
        for table in self.ITEM_TEXT_TABLES:
            for old in gone:
                count["dropped"] += self._conn.execute(
                    f"DELETE FROM {table} WHERE ksinr = ? AND item_number = ?", (ksinr, old)).rowcount
            # Two steps: „Ö 7.1" → „Ö 8.1" while „Ö 8.1" → „Ö 9.1".
            for old, new in moved.items():
                count["moved"] += self._conn.execute(
                    f"UPDATE {table} SET item_number = ? WHERE ksinr = ? AND item_number = ?",
                    (f"→{new}", ksinr, old)).rowcount
            for new in moved.values():
                # Whatever still sits there belongs to neither agenda.
                self._conn.execute(f"DELETE FROM {table} WHERE ksinr = ? AND item_number = ?", (ksinr, new))
                self._conn.execute(
                    f"UPDATE {table} SET item_number = ?, created_at = ? WHERE ksinr = ? AND item_number = ?",
                    (new, now, ksinr, f"→{new}"))
        return count

    # ---- Anträge und Vorlagen-PDFs nachziehen (docs/plan-vorlagen-aufbereiten.md, PR 2) ----

    def anlagen_zur_neueinstufung(self) -> list[dict]:
        """Anlagen an Vorlagen, die (noch) nicht als Antrag gelten — für
        ``scripts/antraege_nachziehen.py``, das sie gegen die neue Erkennung hält."""
        return [dict(r) for r in self._conn.execute(
            "SELECT document_id, kvonr, label, url, status, substr(COALESCE(raw_text, ''), 1, 4000) AS kopf "
            "FROM council_attachments WHERE is_motion = 0 ORDER BY kvonr DESC")]

    def anlage_als_antrag(self, document_id: int, applicants: list[str], *, raw_text: str | None = None,
                          n_pages: int | None = None, status: str | None = None) -> None:
        """Eine Anlage zum Antrag hochstufen; ein frisch geholter Text kommt mit."""
        with self._conn:
            if raw_text is None:
                self._conn.execute(
                    "UPDATE council_attachments SET is_motion = 1, applicants = ? WHERE document_id = ?",
                    (json.dumps(applicants, ensure_ascii=False), document_id))
            else:
                self._conn.execute(
                    "UPDATE council_attachments SET is_motion = 1, applicants = ?, raw_text = ?, "
                    "n_pages = ?, status = ? WHERE document_id = ?",
                    (json.dumps(applicants, ensure_ascii=False), raw_text, n_pages, status, document_id))

    def vorlagen_aus_punkt(self, seit: str) -> list[dict]:
        """Vorlagen, deren Text am Punkt besser zu haben ist als an der Vorlage:
        ``no_pdf`` (der Ratsinfo-Link der Vorlage trug kein PDF, die Punkt-Anlage
        „Vorlage" schon) oder ausgetauscht (die Punkt-Anlage zeigt auf ein
        anderes Dokument als ``council_templates.document_id``). Nur Punkte von
        Sitzungen ab ``seit`` — ältere Austausche sind Geschichte."""
        rows = self._conn.execute(
            "SELECT DISTINCT t.kvonr, t.template_number, t.status, t.document_id, aa.url "
            "FROM council_agenda_attachments aa "
            "JOIN council_agenda_items a ON a.ksinr = aa.ksinr AND a.item_number = aa.item_number "
            "JOIN council_sessions s ON s.ksinr = a.ksinr "
            "JOIN council_templates t ON t.template_number = a.template_number "
            "WHERE aa.label = 'Vorlage' AND s.session_date >= ? AND aa.url LIKE '%getfile.%?id=%' "
            "ORDER BY s.session_date DESC", (seit,)).fetchall()
        out, gesehen = [], set()
        for r in rows:
            m = re.search(r"[?&]id=(\d+)", r["url"] or "")
            if not m or r["kvonr"] in gesehen:
                continue
            doc = int(m.group(1))
            if r["status"] == "no_pdf" or (r["document_id"] is not None and int(r["document_id"]) != doc):
                gesehen.add(r["kvonr"])
                out.append({"kvonr": r["kvonr"], "template_number": r["template_number"],
                            "status": r["status"], "alt_document_id": r["document_id"],
                            "document_id": doc, "url": r["url"]})
        return out

    def replace_scheduled_sessions(self, rows: list) -> None:
        """Terminplan komplett ersetzen (rows: ScheduledSession-Objekte).

        Voller Austausch statt Upsert: Der Kalender ist die Quelle der
        Wahrheit — verlegte oder abgesagte Termine verschwinden so mit.
        """
        now = datetime.utcnow().isoformat(timespec="seconds")
        with self._conn:
            self._conn.execute("DELETE FROM council_scheduled_sessions")
            self._conn.executemany(
                """INSERT OR REPLACE INTO council_scheduled_sessions
                   (committee, session_date, session_time, location, fetched_at)
                   VALUES (?, ?, ?, ?, ?)""",
                [(r.committee, r.session_date, r.session_time, r.location, now) for r in rows],
            )

    def live_windows(self, day: str) -> dict[str, str]:
        """Startzeit → Startzeit der NÄCHSTEN Sitzung desselben Tages.

        Zurück kommt ``{"16:00": "16:30", "16:30": "18:00"}`` — die letzte
        Startzeit des Tages fehlt, für sie greift der Deckel aus
        ``council.live``. Warum die Nachfolgerin überhaupt ein Ende ist, steht
        im Modul-Docstring dort; zusammengesetzt wird beides in
        ``council.live.window_end``.

        Gilt für heute und später; für vergangene Tage liefert die Abfrage
        nichts (``_UPCOMING_FROM`` blickt nur nach vorn).
        """
        rows = self._conn.execute(
            f"""SELECT DISTINCT NULLIF(session_time, '') AS start
                {self._UPCOMING_FROM}
                WHERE session_date = ? AND NULLIF(session_time, '') IS NOT NULL
                ORDER BY start""",
            (day, day, day),
        ).fetchall()
        starts = [r["start"] for r in rows]
        # Gleichzeitige Sitzungen teilen sich eine Zeile und damit ihr Fenster —
        # DISTINCT hält sie zusammen, statt sie sich gegenseitig beenden zu
        # lassen (das täte ein LEAD über die Zeilen).
        return dict(zip(starts, starts[1:]))

    def sessions_on(self, tag: str) -> list[dict]:
        """Alle Sitzungen an einem Kalendertag — für die Vorabend-Erinnerung
        (Design 30a, N5). Terminierte ohne Tagesordnung kommen mit; der Aufrufer
        entscheidet, ob er sie braucht."""
        return [dict(r) for r in self._conn.execute(
            "SELECT * FROM council_sessions WHERE session_date = ? ORDER BY session_time",
            (tag,))]

    def sessions_between(self, first: str, last: str) -> list[dict]:
        """All sessions in a range of days (ISO, both ends included), oldest first."""
        return [dict(r) for r in self._conn.execute(
            "SELECT * FROM council_sessions WHERE session_date BETWEEN ? AND ? "
            "ORDER BY session_date, session_time", (first, last))]

    def letzte_beschluss_sitzung(self) -> str | None:
        """Datum der jüngsten Sitzung, in der überhaupt etwas entschieden wurde.

        NICHT ``MAX(session_date)`` über alle Sitzungen: Im Kalender stehen
        auch künftige Termine, und in den Ferien steht dort oft eine Sitzung,
        die noch keine Tagesordnung hat. Gefragt ist der letzte Tag, an dem
        der Rat tatsächlich etwas beschlossen hat — die Bezugsgröße für die
        Frage „hat sich seitdem überhaupt etwas tun KÖNNEN?" (``qa.aktenstand``).
        """
        row = self._conn.execute(
            "SELECT MAX(cs.session_date) AS d FROM council_decisions d "
            "JOIN council_sessions cs ON cs.ksinr = d.ksinr"
        ).fetchone()
        return str(row["d"]) if row and row["d"] else None

    def council_sessions_without_minutes(self, after: str, today: date | None = None) -> list[str]:
        """Dates of the council meetings after ``after``, up to today, no decision
        of which is in yet — the minutes take weeks. What was decided there is
        missing from every answer of ``qa``. Only the ones since the last council
        meeting with decisions: an older one without any (29.08.2022) has its
        minutes, there was nothing to decide."""
        rows = self._conn.execute(
            "SELECT s.session_date AS d FROM council_sessions s "
            "WHERE s.committee = 'Rat' AND s.session_date > ? AND s.session_date <= ? "
            "  AND s.session_date > COALESCE((SELECT MAX(r.session_date) FROM council_sessions r "
            "    WHERE r.committee = 'Rat' "
            "      AND EXISTS (SELECT 1 FROM council_decisions c WHERE c.ksinr = r.ksinr)), '') "
            "ORDER BY s.session_date",
            (after, (today or date.today()).isoformat()),
        ).fetchall()
        return [str(r["d"]) for r in rows]

    def upcoming_sessions(self, limit: int = 20, offset: int = 0, today: date | None = None) -> list[dict]:
        """Kommende Sitzungen: echte (mit ksinr/Tagesordnung) plus terminierte
        aus dem Kalender (ksinr NULL), solange keine echte Sitzung desselben
        Gremiums am selben Tag existiert.

        ``today`` (ein ``date``) setzt den Stichtag — der Kalender-Feed rechnet
        mit seinem eigenen „jetzt" und muss dasselbe hier hineinreichen, sonst
        stimmen Feed und Auswahl nur am Tag des Tests überein."""
        stichtag = (today or date.today()).isoformat()
        rows = self._conn.execute(
            f"""SELECT * {self._UPCOMING_FROM}
                ORDER BY session_date ASC, session_time ASC
                LIMIT ? OFFSET ?""",
            (stichtag, stichtag, limit, offset),
        ).fetchall()
        return self._with_item_counts([dict(r) for r in rows])

    def kommende_punkte(self, schluessel: list[tuple[int, str]],
                        today: date | None = None) -> list[dict]:
        """The agenda items behind ``schluessel`` (ksinr, item_number) whose
        session is today or later, in the order they come up.

        For "Steht an" on the topic cards: the matches live in
        ratslotse.sqlite, date and title only here. The title is shortened as
        in the weekly preview (``_titel_zerlegen``) — the subject, not who
        filed it. An item number listed twice in one agenda comes once."""
        if not schluessel:
            return []
        stichtag = (today or date.today()).isoformat()
        gesucht = set(schluessel)
        ksinrs = sorted({k for k, _ in gesucht})
        ph = ",".join("?" * len(ksinrs))
        rows = self._conn.execute(
            f"""SELECT a.ksinr, a.item_number, a.title, cs.committee, cs.session_date,
                       NULLIF(cs.session_time, '') AS session_time
                FROM council_agenda_items a
                JOIN council_sessions cs ON cs.ksinr = a.ksinr
                WHERE a.ksinr IN ({ph}) AND cs.session_date >= ?
                ORDER BY cs.session_date, cs.session_time, a.id""",
            (*ksinrs, stichtag)).fetchall()
        out: list[dict] = []
        gesehen: set[tuple[int, str]] = set()
        for r in rows:
            schl = (r["ksinr"], r["item_number"])
            if schl not in gesucht or schl in gesehen:
                continue
            gesehen.add(schl)
            titel = (r["title"] or "").strip()
            out.append({
                "ksinr": r["ksinr"], "item_number": r["item_number"],
                "title": self._titel_zerlegen(titel)[1] or titel,
                "committee": r["committee"] or "", "session_date": r["session_date"],
                "session_time": r["session_time"],
            })
        return out

    def naechste_sitzung_je_gremium(self) -> dict[str, dict]:
        """Je Gremium der nächste anstehende Termin — für die Ausschuss-Abos,
        die zu jedem Gremium „nächste Sitzung: …" zeigen.

        Nimmt dieselbe Menge wie ``upcoming_sessions`` (``_UPCOMING_FROM``:
        echte Sitzungen plus terminierte aus dem Kalender, Dubletten am selben
        Tag verdeckt) — sonst nennt die Abo-Seite einen anderen Termin als die
        Sitzungsliste. Gremien ohne künftigen Termin fehlen im dict; der
        Aufrufer entscheidet, was er statt eines Datums schreibt.
        """
        from datetime import date
        today = date.today().isoformat()
        rows = self._conn.execute(
            f"""SELECT committee, session_date, session_time {self._UPCOMING_FROM}
                ORDER BY session_date ASC, COALESCE(NULLIF(session_time, ''), '99:99') ASC""",
            (today, today),
        ).fetchall()
        naechste: dict[str, dict] = {}
        for r in rows:
            # Erste Zeile je Gremium gewinnt — die Sortierung oben hat den
            # frühesten Termin nach vorne gelegt. Termine ohne Uhrzeit
            # (``session_time`` ist NOT NULL, aber oft leer) landen am Ende
            # des Tages, sonst verdeckt der Eintrag ohne Zeit den mit.
            naechste.setdefault(r["committee"], {
                "session_date": r["session_date"],
                "session_time": r["session_time"] or None,
            })
        return naechste

    @classmethod
    def _titel_worte(cls, title: str | None) -> set[str]:
        """Tragende Wörter eines Titels — die Handhabe für „ist das dieselbe
        Sache?". Kurzes und Rubrik-Vokabular fliegt raus, sonst gälte jede
        Überschrift mit dem Wort „Antrag" als Vorhaben."""
        gefaltet = cls._falte_namen(title or "")
        worte = "".join(c if c.isalnum() else " " for c in gefaltet).split()
        return {w for w in worte if len(w) >= 5 and not w.isdigit()
                and w not in cls._RUBRIK_WORTE}

    @classmethod
    def _top_sortierung(cls, item_number: str | None) -> tuple:
        """Sortierschlüssel für eine TOP-Nummer — „Ö 5" vor „Ö 16.4".

        Lexikografisch verglichen stand „Ö 16.4" vor „Ö 5" (und „Ö 10" vor
        „Ö 2"); die Karte listete ihre Punkte damit in einer Reihenfolge, die
        es auf der Tagesordnung nicht gibt. Dieselbe Falle steht schon im
        Frontend dokumentiert (`decision/view.tsx`: „4.10 käme sonst vor 4.2").
        """
        m = cls._TOP_NUMMER_RE.match(item_number or "")
        if not m:
            return (item_number or "",), ()
        return (m.group(1),), tuple(int(t) for t in m.group(2).split(".") if t.isdigit())

    @classmethod
    def _eltern_nummer(cls, item_number: str | None) -> str | None:
        """Nummer des übergeordneten Tagesordnungspunkts — „Ö 11.3" → „Ö 11".

        ``None`` für Punkte ohne Unterebene. Bewusst rein syntaktisch: Ob es
        den Elternpunkt wirklich gibt (und ob er eine Überschrift ist), prüft
        der Aufrufer am Bestand der Sitzung.
        """
        m = cls._TOP_NUMMER_RE.match(item_number or "")
        if not m:
            return None
        praefix, nummer = m.group(1), m.group(2)
        if "." not in nummer:
            return None
        return f"{praefix} {nummer.rsplit('.', 1)[0]}"

    def _tagesordnung_roh(self, ksinrs: list[int]) -> list:
        """Die öffentlichen Zeilen dieser Sitzungen samt Kurzfassung, Kartentext
        und Vorlagenart — die Rohform von ``wochenvorschau`` und
        ``gruppen_ohne_text``.

        ``v.kind`` unterscheidet Beschluss- von Berichtsvorlage — das stärkste
        verfügbare Signal dafür, ob überhaupt etwas entschieden werden soll.
        Es lag bis 19.08.26 ungenutzt in der Datenbank.
        """
        ph = ",".join("?" * len(ksinrs))
        return self._conn.execute(
            f"SELECT a.ksinr, a.item_number, a.title, a.template_number, a.kvonr, s.summary, "
            f"       v.kind, so.text AS social_text, so.headline AS social_headline "
            f"FROM council_agenda_items a "
            f"LEFT JOIN agenda_item_summaries s ON s.ksinr = a.ksinr AND s.item_number = a.item_number "
            f"LEFT JOIN agenda_item_social so ON so.ksinr = a.ksinr AND so.item_number = a.item_number "
            f"LEFT JOIN council_templates v ON v.kvonr = a.kvonr "
            f"WHERE a.ksinr IN ({ph}) AND a.is_public = 1 ORDER BY a.id",
            list(ksinrs)).fetchall()

    def gruppen_ohne_text(self, tage_voraus: int = 21) -> list[dict]:
        """Vorhaben-Gruppen kommender Sitzungen, die einen GEMEINSAMEN
        Kartentext brauchen.

        Eine Gruppe ist ein Thema mit mehreren Anträgen (Baumschutzsatzung:
        BSW/SPD, dazu der Änderungsantrag der CDU). Auf der Karte stand unter
        dem Gruppentitel bisher der Text des höchstbewerteten Mitglieds — also
        nur die CDU, und das ist nicht akkurat (Tims Befund 06.09.26). Der
        Gruppentext nennt alle. Er hängt an der Überschriften-Zeile selbst
        (``agenda_item_social`` unter deren item_number, source „group").

        Reif ist eine Gruppe, wenn mindestens zwei Mitglieder ihren eigenen
        Kartentext haben und die Überschrift noch keinen — der Gruppentext
        entsteht aus demselben Material wie die Einzeltexte.
        """
        sitzungen = self.sitzungen_im_fenster(tage_voraus)
        if not sitzungen:
            return []
        rohe = self._tagesordnung_roh([s["ksinr"] for s in sitzungen])
        eltern_von, kopfzeile, heading = self._ueberschriften(rohe)
        nach_sitzung = {s["ksinr"]: s for s in sitzungen}
        out = []
        for r in rohe:
            schl = (r["ksinr"], r["item_number"])
            if schl not in heading or (r["social_text"] or "").strip():
                continue
            mitglieder = [m["item_number"] for m in rohe
                          if m["ksinr"] == r["ksinr"]
                          and eltern_von.get((m["ksinr"], m["item_number"])) == r["item_number"]
                          and (m["ksinr"], m["item_number"]) not in kopfzeile
                          and (m["social_text"] or "").strip()]
            if len(mitglieder) < 2:
                continue
            sitz = nach_sitzung[r["ksinr"]]
            out.append({"ksinr": r["ksinr"], "item_number": r["item_number"],
                        "title": (r["title"] or "").strip(), "gruppe_titel": heading[schl],
                        "committee": sitz["committee"], "session_date": sitz["session_date"],
                        "mitglieder": mitglieder})
        return out

    def _ueberschriften(self, rohe) -> tuple[dict, set, dict]:
        """(eltern_von, kopfzeile, heading) einer rohen Tagesordnung.

        Herausgelöst aus ``wochenvorschau``, weil der Gruppentext-Lauf
        (``gruppen_ohne_text``) dieselbe Frage stellt: Welche Zeilen sind
        Überschriften eines Vorhabens, und was hängt darunter?
        """
        # Überschriften-Punkte erkennen: „Ö 11 Bauleitplanung Gewerbegebiet
        # Brokhausen" trägt keine Vorlage, darunter hängen Ö 11.1 … Ö 11.4 als
        # Stationen DESSELBEN Vorhabens. Ohne diese Bündelung belegen vier
        # Stationen alle drei Plätze der Sitzung (Tims Befund 19.08.26) — und
        # die Karte zeigt dreimal denselben Bebauungsplan.
        eltern_von = {(r["ksinr"], r["item_number"]): self._eltern_nummer(r["item_number"])
                      for r in rohe}
        kinder_zahl: dict[tuple, int] = {}
        for (ksinr, _nr), eltern in eltern_von.items():
            if eltern:
                kinder_zahl[(ksinr, eltern)] = kinder_zahl.get((ksinr, eltern), 0) + 1
        # Nur ein Punkt OHNE eigene Vorlage ist eine reine Überschrift. Ein
        # Punkt mit Vorlage, unter dem Unterpunkte hängen, ist selbst Inhalt.
        #
        # Und nur, wenn er ein VORHABEN benennt statt einer Rubrik: „Anträge
        # der Fraktionen, Gruppen, Rats- und Ausschussmitglieder" trägt elf
        # völlig verschiedene Themen unter sich; die zu einer Gruppe zu
        # bündeln hieße, zehn davon nie zu zeigen. Beleg dafür, dass es
        # dieselbe Sache ist: ein tragendes Wort der Überschrift steht in
        # JEDEM Unterpunkt („Meerweg", „Brokhausen") — bei einer Rubrik in
        # keinem.
        #
        # Ein ÄNDERUNGSANTRAG nennt den Gegenstand nicht — er heißt
        # „Änderungsantrag der CDU-Fraktion vom 10.06.2026" und hängt unter
        # dem Antrag, den er ändert. Das Ratsinformationssystem sagt mit der
        # Einrückung schon, wozu er gehört; die Wortprobe kann er nur
        # verlieren. Deshalb bleibt er bei der Probe außen vor und wird
        # danach mitgebündelt: Zwei Anträge zur Baumschutzsatzung (SPD/BSW,
        # dazu der Änderungsantrag der CDU) sind EIN Thema mit zwei
        # Absendern, nicht zwei Themen (Tims Befund 05.09.26 — auf der Karte
        # stand „Änderungsantrag der CDU-Fraktion vom 10.06.2026", und
        # niemand konnte lesen, worum es ging).
        kinder_worte: dict[tuple, list[set]] = {}
        for r in rohe:
            eltern = eltern_von.get((r["ksinr"], r["item_number"]))
            if not eltern:
                continue
            liste = kinder_worte.setdefault((r["ksinr"], eltern), [])
            if not self._ist_aenderungsantrag(r["title"]):
                liste.append(self._titel_worte(r["title"]))
        #
        # Zwei Dinge, die auseinandergehalten werden müssen: Eine KOPFZEILE
        # trägt selbst keinen Inhalt (weder Vorlage noch Gegenstand) und darf
        # nie als Punkt auftauchen — das gilt für Vorhaben UND Rubriken. Nur
        # die Vorhaben bündeln zusätzlich ihre Unterpunkte.
        kopfzeile = {(r["ksinr"], r["item_number"]) for r in rohe
                     if not r["template_number"] and (r["ksinr"], r["item_number"]) in kinder_worte}
        heading = {}
        for r in rohe:
            schl = (r["ksinr"], r["item_number"])
            if schl not in kopfzeile:
                continue
            eigene = self._titel_worte(r["title"])
            # Ohne ein einziges Kind, das den Gegenstand nennt, gibt es
            # nichts zu belegen — dann ist es keine Gruppe.
            if not kinder_worte[schl]:
                continue
            if any(all(w in kind for kind in kinder_worte[schl]) for w in eigene):
                # Der Gruppentitel ist der Gegenstand, nicht der Absender:
                # „Änderungen der Baumschutzsatzung", nicht „… (Fraktionen
                # BSW und SPD vom 28.05.2026)". Wer beantragt hat, steht in
                # group_applicants — und dort für ALLE Absender der Gruppe.
                heading[schl] = self._titel_zerlegen((r["title"] or "").strip())[1]
        return eltern_von, kopfzeile, heading

    @classmethod
    def short_title(cls, title: str | None) -> str:
        """The subject of a decision without who filed it and without the
        kind of paper — what a list of links needs."""
        return cls._titel_zerlegen((title or "").strip())[1]

    @classmethod
    def _titel_zerlegen(cls, title: str) -> tuple:
        """Antragsteller heraustrennen und den Titel fürs Anzeigen kürzen.

        „Bildende Kunst im Stadtmuseum (CDU-Fraktion vom 07.07.2026) - Bericht
        der Verwaltung" → („CDU-Fraktion", „Bildende Kunst im Stadtmuseum").
        Der Antragsteller gehört als eigenes Merkmal neben den Titel, nicht
        mitten hinein — sonst bleibt vom Gegenstand nichts übrig.
        """
        wer = None
        m = cls._ANTRAGSTELLER_RE.search(title or "")
        if m and cls._ANTRAG_RE.search(m.group(0)):
            wer = " ".join((m.group("wer") or "").split()) or None
            title = (title[:m.start()] + title[m.end():]).strip()
        kurz = cls._TITEL_ANHANG_RE.sub("", title or "").strip(" -–;,")
        # „Änderungsantrag der CDU-Fraktion vom 10.06.2026": Der Absender steht
        # nicht in einer Klammer, sondern IST der Titel. Auch hier gehört er
        # als eigenes Merkmal daneben; das Datum erklärt auf keiner Karte etwas.
        if wer is None and (m2 := cls._ANTRAG_IM_TITEL_RE.match(kurz)):
            wer = " ".join(m2.group("wer").split())
            kurz = f"{m2.group('art')} der {wer}"
        return wer, kurz or (title or "")

    @classmethod
    def _ist_aenderungsantrag(cls, title: str | None) -> bool:
        """„Änderungsantrag der CDU-Fraktion vom 10.06.2026" — ein Antrag zu
        einem anderen Antrag. Er nennt den Gegenstand nie selbst; wozu er
        gehört, sagt allein seine Einrückung unter dem Hauptantrag."""
        return bool(cls._AENDERUNGSANTRAG_RE.match(title or ""))

    def _punkte_bewerten(self, punkte: list[dict]) -> None:
        """Wichtigkeit je Tagesordnungspunkt — deterministisch, ohne Modell.

        Die Karte trägt fünf Zeilen, die Woche bringt gut dreißig inhaltliche
        Punkte (gemessen). Es braucht also eine Auswahl, und „hat eine
        Kurzfassung" ist keine. Vier Signale, alle am Bestand geprüft:

        * **Behandlungsart** aus der Beratungsfolge — die amtliche Einstufung
          der Verwaltung: ``Entscheidung`` wiegt schwerer als ``Vorberatung``,
          die schwerer als ``Kenntnisnahme``. Kein Titel-Raten.
        * **Fraktionsantrag**: Was eine Fraktion beantragt, ist strittig und
          damit meist bedeutsamer als ein Verwaltungsbericht (Tims Beobachtung
          12.08.) — aber eben nur meist, deshalb ein Gewicht und kein Filter.
        * **Themen-Gewicht**: Nennt der Titel eine bekannte Entität, zählt
          deren Beschluss-Historie (Fliegerhorst 166, Stadtmuseum 30) —
          gedämpft, damit ein Dauerthema nicht jede Woche alles verdrängt.
        * **Vorgeschichte**: eine frühere Station derselben Vorlage. Selten
          (diese Woche 1 von 22), aber wenn, dann ein echter Hinweis.

        Bewusst NICHT verwendet: frühere BESCHLÜSSE zur selben Vorlage. Neue
        Vorlagen haben per Definition keine, und ältere erreichen uns erst mit
        dem Protokoll — gemessen 0 von 33 Punkten.
        """
        import math

        entitaeten = []
        try:
            entitaeten = [(self._falte_namen(r["name"]), r["n"]) for r in self._conn.execute(
                "SELECT name, n FROM council_entities WHERE n >= 5")
                if len(r["name"] or "") >= 4]
        except Exception:  # noqa: BLE001 — ohne Entitäten fehlt nur ein Signal
            pass

        for p in punkte:
            rang = 0.0
            art = (p.get("behandlung") or "").lower()
            if "entscheid" in art:
                rang += 3.0
            elif "vorberat" in art:
                rang += 2.0
            elif art:
                rang += 0.5          # Kenntnisnahme: informativ, nicht folgenlos
            if self._ANTRAG_RE.search(p["title"]):
                rang += 1.5
            # Bindungswirkung: Satzung, Gebühren, Haushalt, Bauleitplan — das
            # Signal, das dem Modell komplett fehlte. Eine Satzungsänderung
            # verlor gegen einen Museumsbericht, weil „Bericht + bekannter
            # Name" mehr Nebenpunkte sammelte als „Entscheidung" (Tim, 15.08.).
            if self._BINDEND_RE.search(p["title"]):
                rang += 2.0
            titel_gefaltet = f" {self._falte_namen(p['title'])} "
            gewicht = max((n for name, n in entitaeten if name and f" {name} " in titel_gefaltet),
                          default=0)
            if gewicht:
                # Gedeckelt auf 1.0: Das Gewicht misst BEKANNTHEIT („Stadtmuseum
                # kam in 30 Beschlüssen vor"), nicht die Bedeutung des heutigen
                # Punktes. Als 2.0-Bonus hat es ganze Ränge gedreht.
                rang += min(1.0, math.log10(gewicht))
            if p.get("vorgeschichte"):
                rang += 1.0
            if p.get("summary"):
                rang += 0.4          # erklärbar schlägt unerklärt bei Gleichstand
            if p.get("template_number"):
                rang += 0.2
            # Beschlussvorlage heißt: Die Verwaltung legt etwas zur
            # Entscheidung vor. Das ist unabhängig davon, welches Gremium
            # formal beschließt — und genau daran scheiterte die Auswahl
            # bisher (Tims Befund 19.08.26): Die VBN-Tarifanpassung ist eine
            # Beschlussvorlage, wird im Fachausschuss aber als „Kenntnisnahme"
            # geführt, weil der Rat entscheidet. Sie landete bei 13 von 100
            # und fiel unter die Schwelle, während ein Umsatzsteuer-Bericht
            # mit 30 auf der Karte stand.
            beschlussvorlage = "beschluss" in (p.get("kind") or "").lower()
            if beschlussvorlage:
                rang += 1.5
            for namen, bonus in self._GREMIUM_GEWICHT:
                if any(n in (p.get("committee") or "").lower() for n in namen):
                    rang += bonus
                    break
            # Gremien-Personalien sind formal Entscheidungen, aber für die
            # Öffentlichkeit selten der Rede wert („Berufung Beratendes
            # Mitglied …") — sie landeten sonst allein wegen der Behandlungsart
            # ganz oben.
            if self._PERSONALIE_RE.search(p["title"]):
                rang -= 2.0
            # Die Behandlungsart ist eine SCHRANKE, kein Summand mehr: Ein
            # Bericht zur Kenntnis kann sich nicht mehr über Nebensignale an
            # einer Entscheidung vorbeischieben. Die Deckel entsprechen den
            # Ankern des Tragweite-Prompts (Kenntnisnahme ≈ 20 von 100).
            #
            # Nicht aber für Beschlussvorlagen: Deren Prämisse — „hier wird
            # nichts entschieden" — ist schlicht falsch, das Gremium bereitet
            # dann nur die Entscheidung eines anderen vor.
            if (art and "entscheid" not in art and "vorberat" not in art
                    and not beschlussvorlage):
                rang = min(rang, 2.5)
            p["rang"] = round(max(rang, 0.0), 2)
            # Auf die Tragweite-Skala heben (0–100), damit Heuristik und
            # LLM-Bewertung vergleichbar sind: 2.5 → 30, 5 → 60, 8 → 95.
            p["wichtig"] = min(95, round(p["rang"] * 12))
            p["wichtig_quelle"] = "regeln"
            # Das Feld gehört zur Form, auch ohne Grund: Die Wochenvorschau
            # liefert diese Dicts unverändert aus, und ``wichtig_grund`` ist
            # dort Pflichtfeld (``str | None``). Bis die Tragweite-Bewertung
            # einen Grund nachträgt, stand der Schlüssel schlicht nicht da —
            # und jede frisch veröffentlichte Tagesordnung ließ den Endpunkt
            # mit einem Validierungsfehler abbrechen (Prod, 07.09.2026: die
            # Rauchprobe nach dem Deploy fiel darüber, die API blieb gestoppt).
            p.setdefault("wichtig_grund", None)

    def sitzungen_im_fenster(self, tage: int = 7) -> list[dict]:
        """Jede Sitzung der kommenden ``tage`` Tage — die Grundlage der
        Wochen-Karte.

        ``location`` und die Punktzahl gehören dazu: Design 14 zeigt auf dem
        Desktop „17:00 · Ratssaal" und leitet aus ``n_items == 0`` die Zeile
        „nicht öffentlich" ab — eine Sitzung ohne einen einzigen öffentlichen
        Tagesordnungspunkt ist genau das.

        Eigene Methode, weil der Router die ksinr-Liste **vor** der Vorschau
        braucht: Die Themen-Treffer stehen in der anderen Datenbank und lassen
        sich nicht im selben SQL mitnehmen.
        """
        from datetime import date, timedelta

        heute = date.today()
        bis = (heute + timedelta(days=tage)).isoformat()
        return self._with_item_counts([dict(r) for r in self._conn.execute(
            "SELECT cs.ksinr, cs.committee, cs.session_date, cs.session_time, "
            "       cs.location, COUNT(ci.id) AS n_items "
            "FROM council_sessions cs "
            "LEFT JOIN council_agenda_items ci ON ci.ksinr = cs.ksinr AND ci.is_public = 1 "
            "WHERE cs.session_date >= ? AND cs.session_date <= ? "
            "GROUP BY cs.ksinr ORDER BY cs.session_date, cs.session_time",
            (heute.isoformat(), bis))])

    def _bewertete_punkte(self, sitzungen: list[dict],
                          meine: dict[int, list[dict]] | None = None) -> list[dict]:
        """Alle inhaltlichen Tagesordnungspunkte der ``sitzungen``, bewertet
        und nach Rang sortiert — Treffer zu eigenen Themen zuerst, dann nach
        Tragweite.

        EINE Bewertung für alle Abnehmer: die Wochenvorschau (und damit die
        Mail und der Instagram-Bot) und die Highlights je Sitzung in der
        Sitzungsliste (``sitzungs_highlights``). Vorher lebte das alles in
        ``wochenvorschau`` und galt nur für die kommenden sieben Tage; eine
        Sitzung in zwei Wochen hatte deshalb keine Highlights, obwohl ihre
        Punkte längst bewertet waren (Tims Frage 04.09.2026).
        """
        from .dringlichkeit import ist_dringlichkeitsantrag

        if not sitzungen:
            return []
        ph = ",".join("?" * len(sitzungen))
        rohe = self._tagesordnung_roh([s["ksinr"] for s in sitzungen])
        nach_sitzung = {s["ksinr"]: s for s in sitzungen}

        eltern_von, kopfzeile, heading = self._ueberschriften(rohe)

        # Der gemeinsame Kartentext einer Gruppe hängt an ihrer Überschriften-
        # Zeile (``gruppen_ohne_text``); jedes Mitglied trägt ihn mit.
        gruppen_text = {(r["ksinr"], r["item_number"]): (r["social_text"] or "").strip() or None
                        for r in rohe if (r["ksinr"], r["item_number"]) in heading}

        kandidaten = []
        for r in rohe:
            title = (r["title"] or "").strip()
            if not title or self._FORMALIE_RE.search(title):
                continue
            key = (r["ksinr"], r["item_number"])
            if key in kopfzeile:
                continue          # trägt keinen Inhalt, nur eine Zwischenzeile
            sitz = nach_sitzung[r["ksinr"]]
            eltern = eltern_von.get(key)
            gruppe_nr = eltern if (r["ksinr"], eltern) in heading else r["item_number"]
            kandidaten.append({
                "ksinr": r["ksinr"], "item_number": r["item_number"], "title": title,
                "summary": (r["summary"] or "").strip() or None,
                # Der Kartentext für Social Media (agenda_item_social) — kennt
                # Vorlage und Anlagen und wertet nicht. Fehlt er, bleibt es bei
                # der Kurzfassung; der Bot behandelt beides gleich.
                "social_text": (r["social_text"] or "").strip() or None,
                # Die Karten-Überschrift aus demselben Lauf: sagt, worum es
                # geht, wo der Titel nur sagt, wer wann eingereicht hat.
                "social_headline": (r["social_headline"] or "").strip() or None,
                # Ein kurzfristig eingebrachter Antrag (council/dringlichkeit.py).
                # Die Karte sagt das dazu, statt ihn wie einen Punkt der
                # amtlichen Tagesordnung zu zeigen — er steht in keiner.
                "dringlich": ist_dringlichkeitsantrag(r["item_number"]),
                "template_number": r["template_number"], "kvonr": r["kvonr"], "kind": r["kind"],
                "committee": sitz["committee"], "session_date": sitz["session_date"],
                "gruppe_nr": gruppe_nr,
                "gruppe_titel": heading.get((r["ksinr"], gruppe_nr)),
                "gruppe_text": gruppen_text.get((r["ksinr"], gruppe_nr)),
            })

        # Wie viele Stationen hat jede Gruppe? Die Karte sagt damit „Bauleit-
        # planung Meerweg · 2 Stationen" statt zweimal fast denselben Titel.
        gruppe_gross: dict[tuple, int] = {}
        for k in kandidaten:
            schl = (k["ksinr"], k["gruppe_nr"])
            gruppe_gross[schl] = gruppe_gross.get(schl, 0) + 1
        for k in kandidaten:
            k["gruppe_stationen"] = gruppe_gross[(k["ksinr"], k["gruppe_nr"])]

        # Behandlungsart und Vorgeschichte aus der Beratungsfolge — sie kommt
        # direkt aus dem Ratsinformationssystem und hängt NICHT am Protokoll.
        kvonrs = [k["kvonr"] for k in kandidaten if k["kvonr"]]
        stationen: dict[int, list] = {}
        if kvonrs:
            ph2 = ",".join("?" * len(kvonrs))
            for b in self._conn.execute(
                    f"SELECT kvonr, date, result FROM council_deliberations "
                    f"WHERE kvonr IN ({ph2}) ORDER BY date", kvonrs):
                stationen.setdefault(b["kvonr"], []).append(dict(b))
        for k in kandidaten:
            series = stationen.get(k["kvonr"] or 0, [])
            heutige = next((b for b in series if b["date"] == k["session_date"]), None)
            k["behandlung"] = (heutige or {}).get("result")
            k["vorgeschichte"] = sum(1 for b in series if (b["date"] or "9999") < k["session_date"])
            k["applicants"], k["titel_kurz"] = self._titel_zerlegen(k["title"])

        # Wer hat in einer Gruppe alles etwas eingereicht? In Tagesordnungs-
        # Reihenfolge, jeder Absender einmal. Die Karte macht daraus „2 Anträge
        # · Fraktionen BSW und SPD · CDU-Fraktion" — und das Feld steht auch am
        # Einzelpunkt (dann höchstens ein Eintrag), damit der Leser nicht zwei
        # Wege braucht.
        antragsteller_je_gruppe: dict[tuple, list[str]] = {}
        for k in kandidaten:
            liste = antragsteller_je_gruppe.setdefault((k["ksinr"], k["gruppe_nr"]), [])
            if k["applicants"] and k["applicants"] not in liste:
                liste.append(k["applicants"])
        for k in kandidaten:
            k["group_applicants"] = list(antragsteller_je_gruppe[(k["ksinr"], k["gruppe_nr"])])

        # Eigene Themen-Treffer anheften. Der Abgleich läuft über (ksinr,
        # item_number) — dieselbe Kennung, die auch die Benachrichtigungen
        # benutzen.
        treffer = {(ksinr, m["item_number"]): m.get("topic_name")
                   for ksinr, ms in (meine or {}).items() for m in ms}
        for k in kandidaten:
            k["topic_name"] = treffer.get((k["ksinr"], k["item_number"]))

        self._punkte_bewerten(kandidaten)
        # Wo eine LLM-Tragweite vorliegt, schlägt sie die Regeln: Die Regeln
        # kennen Verfahrenssignale, die Bewertung kennt Betroffene, Geld und
        # Bindungswirkung. Beide liegen auf derselben 0–100-Skala.
        bewertet = {(r["ksinr"], r["item_number"]): (r["impact"], r["reason"])
                    for r in self._conn.execute(
                        f"SELECT ksinr, item_number, impact, reason FROM agenda_item_impact "
                        f"WHERE ksinr IN ({ph})", [s["ksinr"] for s in sitzungen])}
        from council.impact import dringlichkeits_boden, formalakt_deckel, reader_reason

        for k in kandidaten:
            eintrag = bewertet.get((k["ksinr"], k["item_number"]))
            if eintrag:
                k["wichtig"], k["wichtig_grund"] = eintrag[0], reader_reason(eintrag[1])
                k["wichtig_quelle"] = "tragweite"
            # Straßenrechtliche Formalakte (Widmung, Einziehung, Umstufung)
            # deckeln — egal ob Heuristik oder LLM sie hochgestuft hat: Die
            # Widmung „Im Technologiepark" stand als „wichtig" auf der Karte
            # (Tims Befund 18.08.). Lesezeitig, damit auch schon gespeicherte
            # Fehlbewertungen sofort verschwinden.
            deckel = formalakt_deckel(k["title"])
            if deckel is not None and k["wichtig"] > deckel:
                k["wichtig"] = deckel
                k["wichtig_grund"] = None
            # Und der Gegenpol: Dringlichkeitsanträge bekommen einen Boden.
            # Die Rubrik misst Tragweite, nicht Aktualität — dass eine
            # Fraktion die Tagesordnung für eine Sache aufmacht, wiegt sie
            # nicht mit (Tims Entscheidung 30.08.26). Der Grund des Modells
            # bleibt stehen: Er ist richtig, er wog nur die Kurzfristigkeit
            # nicht mit. Lesezeitig wie der Deckel, damit er auch für schon
            # bewertete Punkte sofort gilt.
            boden = dringlichkeits_boden(k["item_number"])
            if boden is not None and k["wichtig"] < boden:
                k["wichtig"] = boden
        # Treffer zuerst, danach nach Rang: Ein Punkt zu einem eigenen Thema ist
        # relevanter als jeder gut bewertete Fremdpunkt.
        kandidaten.sort(key=lambda p: (0 if p["topic_name"] else 1, -p["wichtig"], p["session_date"]))
        return kandidaten

    @staticmethod
    def _punkt_export(k: dict) -> dict:
        """Die Felder eines bewerteten Punktes, wie sie nach außen gehen.

        Genau EINE Stelle dafür — und seit dem 07.09.2026 stimmt dieser Satz
        auch. Vorher ging nur ``further_per_session`` hier durch, während
        ``items`` die ROHEN Store-Dicts auslieferte. Zwei Wege für dieselbe
        Form heißt: Ein Feld, das nur der eine setzt, fällt erst im Request
        auf. Genau so kam es: ``wichtig_grund`` fehlte an regelbewerteten
        Punkten, ``/api/council/week-preview`` brach mit einem
        Validierungsfehler ab, und weil die Vorprobe daran scheiterte, blieb
        die Wartungsbarriere stehen — 74 Minuten API-Ausfall.

        Deshalb liefert diese Funktion den VOLLSTÄNDIGEN Schlüsselsatz, auch
        die fünf, die früher nur an ``items`` hingen: ``kind``,
        ``behandlung``, ``vorgeschichte``, ``wichtig_quelle``, ``top``. Sie
        sind an jedem bewerteten Punkt vorhanden; nur ``top`` wird erst bei
        der Auswahl gesetzt und ist sonst schlicht falsch. Damit tragen beide
        Listen dieselben Schlüssel, und ``WeekPreviewItem`` braucht kein
        ``NotRequired`` mehr — ein fehlendes Feld ist jetzt ein Typfehler
        statt eines 500ers.

        Wer ein Feld ergänzt, ergänzt es hier, und alle Abnehmer bekommen es.
        """
        return {
            "ksinr": k["ksinr"], "item_number": k["item_number"],
            "title": k["title"], "titel_kurz": k["titel_kurz"],
            "applicants": k["applicants"], "topic_name": k["topic_name"],
            "summary": k["summary"], "social_text": k.get("social_text"),
            "social_headline": k.get("social_headline"),
            "group_applicants": k.get("group_applicants", []),
            "dringlich": k.get("dringlich", False),
            "wichtig": k["wichtig"], "wichtig_grund": k.get("wichtig_grund"),
            "template_number": k["template_number"], "kvonr": k["kvonr"],
            "committee": k["committee"], "session_date": k["session_date"],
            "gruppe_nr": k["gruppe_nr"], "gruppe_titel": k["gruppe_titel"],
            "gruppe_stationen": k["gruppe_stationen"],
            "gruppe_text": k.get("gruppe_text"),
            # Die fünf, die früher nur an `items` hingen. `top` trägt die
            # Auswahl ein; ein Punkt, den niemand ausgewählt hat, ist nicht
            # hervorgehoben — `False` ist hier die Aussage, nicht der Notnagel.
            "kind": k.get("kind"),
            "behandlung": k.get("behandlung"),
            "vorgeschichte": k.get("vorgeschichte", 0),
            "wichtig_quelle": k.get("wichtig_quelle", "regeln"),
            "top": bool(k.get("top", False)),
        }

    def sitzungs_highlights(self, ksinrs: list[int | None],
                            meine: dict[int, list[dict]] | None = None,
                            max_je_sitzung: int = 2) -> dict[int, list[dict]]:
        """Die wichtigsten Punkte je Sitzung — für die Sitzungsliste, mit
        derselben Bewertung und derselben Schwelle wie die Wochenvorschau
        (``WICHTIG_MINDEST``; ein Treffer zu einem eigenen Thema umgeht sie).

        Je Vorhaben (``gruppe_nr``) ein Platz, höchstens ``max_je_sitzung``
        je Sitzung, innerhalb der Sitzung in Tagesordnungs-Reihenfolge.
        ``top`` markiert, was hervorgehoben gehört: ein eigenes Thema oder
        eine Tragweite ab ``TOP_MINDEST``. Sitzungen ohne einen Punkt über
        der Schwelle fehlen im Ergebnis — die Karte sagt dann nichts, statt
        etwas Beliebiges zu behaupten.
        """
        gueltig = [k for k in ksinrs if k]
        if not gueltig:
            return {}
        ph = ",".join("?" * len(gueltig))
        sitzungen = [dict(r) for r in self._conn.execute(
            f"SELECT ksinr, committee, session_date FROM council_sessions "
            f"WHERE ksinr IN ({ph})", gueltig)]
        ergebnis: dict[int, list[dict]] = {}
        gruppen: dict[int, set] = {}
        for k in self._bewertete_punkte(sitzungen, meine):
            if not k["topic_name"] and k["wichtig"] < self.WICHTIG_MINDEST:
                continue
            gesehen = gruppen.setdefault(k["ksinr"], set())
            if k["gruppe_nr"] in gesehen:
                continue
            liste = ergebnis.setdefault(k["ksinr"], [])
            if len(liste) >= max_je_sitzung:
                continue
            gesehen.add(k["gruppe_nr"])
            k["top"] = bool(k["topic_name"]) or k["wichtig"] >= self.TOP_MINDEST
            liste.append(self._punkt_export(k))
        for liste in ergebnis.values():
            liste.sort(key=lambda p: self._top_sortierung(p["item_number"]))
        return ergebnis

    def wochenvorschau(self, tage: int = 7, max_punkte: int = 5,
                       meine: dict[int, list[dict]] | None = None) -> dict:
        """Was steht in den nächsten Tagen im Rat an? — „Diese Woche im Rat".

        Bewusst nach VORN gerichtet: Beschlüsse erreichen uns erst mit dem
        Protokoll, und das dauert im Median 119 Tage (am Bestand gemessen).
        Ein Wochenrückblick aus Beschlüssen wäre also ein Rückblick auf den
        vorletzten Monat. Tagesordnungen dagegen liegen vor der Sitzung vor —
        für die kommende Woche stehen sie heute schon da.

        Ausgewählt werden inhaltliche Punkte (Formalien fliegen raus), bevorzugt
        solche mit Kurzfassung und Vorlage, und höchstens zwei je Sitzung, damit
        eine große Tagesordnung die Ausgabe nicht auffrisst.

        ``meine`` sind die Tagesordnungs-Treffer der eigenen Themen
        (``{ksinr: [{item_number, topic_name}]}``, kommt aus der anderen
        Datenbank und wird deshalb hereingereicht). Wer ein Thema getroffen
        hat, ist relevant — solche Punkte umgehen die Rang-Schwelle. Design 14
        baut darauf auf: Sitzungen mit eigenen Treffern klappen ihre Punkte
        auf, alle anderen bleiben eine ruhige Zeile.
        """
        from datetime import date, timedelta

        heute = date.today()
        bis = (heute + timedelta(days=tage)).isoformat()
        sitzungen = self.sitzungen_im_fenster(tage)
        if not sitzungen:
            return {"found": False, "from_date": heute.isoformat(), "to_date": bis,
                    "sessions": [], "items": []}

        kandidaten = self._bewertete_punkte(sitzungen, meine)
        gruppen_je_sitzung: dict[int, set] = {}
        punkte = []
        for p in kandidaten:
            # Wer ein eigenes Thema trifft, ist per Definition relevant — die
            # Rang-Schwelle gilt nur für die allgemeine Auswahl.
            if not p["topic_name"] and p["wichtig"] < self.WICHTIG_MINDEST:
                continue
            # Höchstens drei GRUPPEN je Sitzung — nicht drei Punkte. Eine
            # Bauleitplanung mit vier Stationen ist ein Vorhaben und bekommt
            # einen Platz; da die Liste nach Rang sortiert ist, ist der erste
            # Treffer einer Gruppe zugleich ihr stärkster Punkt.
            gesehen = gruppen_je_sitzung.setdefault(p["ksinr"], set())
            gruppe = p["gruppe_nr"]
            if gruppe in gesehen:
                continue
            if len(gesehen) >= 3:
                continue
            gesehen.add(gruppe)
            punkte.append(p)
            if len(punkte) >= max_punkte:
                break
        # Hervorgehoben wird, was wirklich schwer wiegt — keiner, einer oder
        # zwei. Design 14a sah genau EINEN vor; das erzwang eine Hervorhebung
        # auch in Wochen, in denen der beste Punkt ein Bericht mit 30 war, und
        # deckelte sie in Wochen mit mehreren großen Entscheidungen (Tim,
        # 15.08.). Die Schwelle liegt an den Ankern des Prompts: 55 ≈ neue
        # Richtlinie, 75 ≈ Bebauungsplan fürs Quartier.
        for p in punkte:
            p["top"] = False
        gesetzt: list[set[str]] = []
        # Ein Punkt zum eigenen Thema wird immer hervorgehoben, egal wie die
        # allgemeine Bewertung ausfällt: Für wen ein Thema angelegt ist, ist
        # genau das der Grund hinzusehen. Der Rest der Plätze geht an das,
        # was für die ganze Stadt schwer wiegt.
        eigene = sorted((p for p in punkte if p.get("topic_name")),
                        key=lambda p: -p["wichtig"])
        if eigene:
            eigene[0]["top"] = True
            gesetzt.append({w for w in self._falte_namen(eigene[0]["title"]).split()
                            if len(w) >= 6})
        for p in sorted(punkte, key=lambda p: -p["wichtig"]):
            if p["top"]:
                continue
            if len(gesetzt) >= self.TOP_MAX or p["wichtig"] < self.TOP_MINDEST:
                break
            # Nicht zweimal dieselbe Sache: In der Stadion-Woche standen der
            # Bebauungsplan UND die Flächennutzungsplan-Änderung ganz oben —
            # zwei Hervorhebungen, ein Vorgang. Zwei geteilte Schlagwörter
            # reichen als Beleg (gemessen an echten Wochen).
            worte = {w for w in self._falte_namen(p["title"]).split() if len(w) >= 6}
            if any(len(worte & frueher) >= 2 for frueher in gesetzt):
                continue
            p["top"] = True
            gesetzt.append(worte)
        punkte.sort(key=lambda p: (p["session_date"], self._top_sortierung(p["item_number"])))

        # Wie viele relevante Punkte hätte jede Sitzung — VOR dem Anzeige-
        # Deckel. Design 14 braucht das zweimal: für das Abzeichen („3 für
        # dich") und für die ehrliche Restzeile („1 weiterer Punkt"). Ohne die
        # Rohzahl würde die Karte verschweigen statt zu verkürzen, und genau
        # das verbietet Prinzip ② der Dichte-Matrix.
        relevant: dict[int, int] = {}
        # Getrennt gezählt, weil es zwei verschiedene Dinge sind: „passt zu
        # deinem Thema" und „ist allgemein wichtig". Die Karte trug beides als
        # „N für dich" — bei jemandem ohne passendes Thema war das schlicht
        # falsch (Tims Befund 15.08.).
        matches_per_session: dict[int, int] = {}
        # Und wie viele inhaltliche Themen hat die Sitzung ÜBERHAUPT — ohne
        # Formalien, ohne Überschriften-Zeilen, Stationen eines Vorhabens als
        # eines gezählt. Das ist die Zahl für „+ N weitere Tagesordnungs-
        # punkte": Die Karte nannte bisher nur die weiteren RELEVANTEN Punkte
        # („+ 1"), obwohl auf der Tagesordnung noch 26 Themen standen — das
        # klang nach einer dünnen Sitzung statt nach einer Auswahl.
        themen_je_sitzung: dict[int, set] = {}
        for k in kandidaten:
            if k["topic_name"]:
                matches_per_session[k["ksinr"]] = matches_per_session.get(k["ksinr"], 0) + 1
            if k["topic_name"] or k["wichtig"] >= self.WICHTIG_MINDEST:
                relevant[k["ksinr"]] = relevant.get(k["ksinr"], 0) + 1
            themen_je_sitzung.setdefault(k["ksinr"], set()).add(k["gruppe_nr"])
        # Die übrigen relevanten Punkte je Sitzung MIT ausliefern (Tims Wunsch
        # 18.08.): „x weitere Punkte" soll in der Karte aufklappen statt zur
        # Tagesordnung wegzunavigieren — dafür braucht die Karte die Titel.
        # kandidaten sind bereits nach Rang sortiert, die Reihenfolge bleibt.
        gezeigt = {(p["ksinr"], p["item_number"]) for p in punkte}
        further_per_session: dict[int, list[dict]] = {}
        for k in kandidaten:
            if (k["ksinr"], k["item_number"]) in gezeigt:
                continue
            if not (k["topic_name"] or k["wichtig"] >= self.WICHTIG_MINDEST):
                continue
            further_per_session.setdefault(k["ksinr"], []).append(self._punkt_export(k))
        return {
            # Seit Design 14 trägt die Karte auch die Sitzungen ohne relevante
            # Punkte (sie ersetzt „Nächste Sitzungen"). Sie hat also Inhalt,
            # sobald überhaupt eine Sitzung ansteht — vorher hing das an den
            # Punkten, und eine Woche ohne Highlight ließ die Karte verschwinden.
            "found": bool(sitzungen),
            "from_date": heute.isoformat(), "to_date": bis,
            "sessions": sitzungen,
            # Über `_punkt_export`, nicht roh: siehe dessen Docstring. Der
            # eine Weg, der hier abkürzte, hat am 07.09.2026 die Seite gekostet.
            "items": [self._punkt_export(p) for p in punkte],
            "relevant_per_session": relevant,
            "further_per_session": further_per_session,
            "matches_per_session": matches_per_session,
            "matches_total": sum(1 for k in kandidaten if k["topic_name"]),
            "substantive_total": len(kandidaten),
            "substantive_per_session": {k: len(v) for k, v in themen_je_sitzung.items()},
        }

    def beschluss_zahl_je_sitzung(self, ksinrs: list[int]) -> dict[int, int]:
        """Wie viele Beschlüsse je Sitzung schon vorliegen — für den
        Kalender-Feed, der einer vergangenen Sitzung ansieht, ob das Protokoll
        da ist."""
        gueltig = [k for k in ksinrs if k]
        if not gueltig:
            return {}
        ph = ",".join("?" * len(gueltig))
        return {r[0]: r[1] for r in self._conn.execute(
            f"SELECT ksinr, COUNT(*) FROM council_decisions WHERE ksinr IN ({ph}) "
            "AND kind != 'subvote' GROUP BY ksinr",
            gueltig)}

    def count_upcoming_sessions(self) -> int:
        from datetime import date
        today = date.today().isoformat()
        return self._conn.execute(
            f"SELECT COUNT(*) {self._UPCOMING_FROM}", (today, today)
        ).fetchone()[0]

    def recent_sessions(self, limit: int = 10, offset: int = 0, today: date | None = None) -> list[dict]:
        """Sessions before ``today`` — pass the same day as to
        ``upcoming_sessions``, or a session falls between the two."""
        before = (today or date.today()).isoformat()
        rows = self._conn.execute(
            """SELECT cs.ksinr, cs.committee, cs.session_date, cs.session_time, cs.location,
                      COUNT(ci.id) AS n_items
               FROM council_sessions cs
               LEFT JOIN council_agenda_items ci ON ci.ksinr = cs.ksinr
               WHERE cs.session_date < ?
               GROUP BY cs.ksinr
               ORDER BY cs.session_date DESC
               LIMIT ? OFFSET ?""",
            (before, limit, offset),
        ).fetchall()
        return self._with_item_counts([dict(r) for r in rows])

    def count_recent_sessions(self) -> int:
        from datetime import date
        today = date.today().isoformat()
        return self._conn.execute(
            "SELECT COUNT(*) FROM council_sessions WHERE session_date < ?", (today,)
        ).fetchone()[0]

    def mark_notified(self, ksinr: int, owner_id: int, agenda_hash: str = "") -> None:
        now = datetime.utcnow().isoformat(timespec="seconds")
        with self._conn:
            self._conn.execute(
                "INSERT OR REPLACE INTO committee_notifications (ksinr, owner_id, agenda_hash, sent_at) VALUES (?, ?, ?, ?)",
                (ksinr, owner_id, agenda_hash, now),
            )

    def get_last_notified_hash(self, ksinr: int, owner_id: int) -> str | None:
        """Return the agenda_hash that was last used when notifying this owner, or None if never notified.
        An empty string means the row predates hash tracking and should not trigger a re-notification."""
        row = self._conn.execute(
            "SELECT agenda_hash FROM committee_notifications WHERE ksinr = ? AND owner_id = ?",
            (ksinr, owner_id),
        ).fetchone()
        return row[0] if row is not None else None

    def get_cached_summary(self, ksinr: int, agenda_hash: str) -> str | None:
        """Return the cached summary for this session+agenda, or None on cache miss.
        A cached empty string ('') means 'only routine items' and is a valid hit."""
        row = self._conn.execute(
            "SELECT summary FROM committee_summaries WHERE ksinr = ? AND agenda_hash = ?",
            (ksinr, agenda_hash),
        ).fetchone()
        return row[0] if row is not None else None

    def item_summaries(self, ksinr: int, agenda_hash: str) -> list[dict]:
        """Die gespeicherten TOP-Sätze dieser Tagesordnung, in der Reihenfolge
        des Speicherns — dieselbe Form, die ``summarize_agenda_items`` liefert
        (``[{"number", "summary"}]``). Leer, wenn die Sätze zu einem anderen
        Stand gehören: Ein Satz zu einer alten Tagesordnung ist keiner."""
        return [{"number": r["item_number"], "summary": r["summary"]}
                for r in self._conn.execute(
                    "SELECT item_number, summary FROM agenda_item_summaries "
                    "WHERE ksinr = ? AND agenda_hash = ? ORDER BY rowid",
                    (ksinr, agenda_hash))]

    def save_item_summaries(self, ksinr: int, agenda_hash: str, punkte: list[dict]) -> None:
        """TOP-Zusammenfassungen ersetzen (eine Tagesordnung, ein Stand)."""
        now = datetime.utcnow().isoformat(timespec="seconds")
        with self._conn:
            self._conn.execute("DELETE FROM agenda_item_summaries WHERE ksinr = ?", (ksinr,))
            self._conn.executemany(
                "INSERT OR REPLACE INTO agenda_item_summaries "
                "(ksinr, item_number, summary, agenda_hash, created_at) VALUES (?, ?, ?, ?, ?)",
                [(ksinr, p["number"], p["summary"], agenda_hash, now)
                 for p in punkte if p.get("number") and p.get("summary")])

    #: Alles, was das Kartentext-Modell über einen Punkt sehen soll — geteilt
    #: von ``agenda_items_needing_social_text`` und ``agenda_item_material``.
    _SOCIAL_MATERIAL_SQL = """SELECT a.ksinr, a.item_number, a.title, a.kvonr, a.template_number,
                        cs.committee, cs.session_date,
                        v.kind, v.office, v.proposed_decision, v.financial_impact,
                        v.climate_impact, v.raw_text,
                        i.impact,
                        -- Dringlichkeitsanträge haben keine Vorlage; ihr
                        -- ganzer Inhalt steht in dem PDF, das an der Zeile
                        -- hängt. Der Lauf holt es über diese URL nach.
                        (SELECT an.url FROM council_agenda_attachments an
                          WHERE an.ksinr = a.ksinr AND an.item_number = a.item_number
                          LIMIT 1) AS anlage_url,
                        (SELECT an.raw_text FROM council_agenda_attachments an
                          WHERE an.ksinr = a.ksinr AND an.item_number = a.item_number
                            AND an.raw_text IS NOT NULL LIMIT 1) AS anlage_text
                 FROM council_agenda_items a
                 JOIN council_sessions cs ON cs.ksinr = a.ksinr
                 LEFT JOIN agenda_item_impact i
                      ON i.ksinr = a.ksinr AND i.item_number = a.item_number
                 LEFT JOIN council_templates v ON v.kvonr = a.kvonr
                 LEFT JOIN agenda_item_social so
                        ON so.ksinr = a.ksinr AND so.item_number = a.item_number"""

    def agenda_item_material(self, ksinr: int, nummern: list[str]) -> list[dict]:
        """Dieselben Spalten wie für den Nachtlauf, aber für benannte Punkte —
        die Mitglieder einer Gruppe, deren Material der Gruppentext braucht.
        In Tagesordnungs-Reihenfolge."""
        if not nummern:
            return []
        ph = ",".join("?" * len(nummern))
        sql = self._SOCIAL_MATERIAL_SQL + f" WHERE a.ksinr = ? AND a.item_number IN ({ph}) ORDER BY a.id"
        return [dict(r) for r in self._conn.execute(sql, (int(ksinr), *nummern))]

    def agenda_items_needing_social_text(self, limit: int | None = None,
                                         tage_voraus: int = 21,
                                         mindest_wichtig: int = 0,
                                         ksinr: int | None = None) -> list[dict]:
        """Kommende TOPs ohne Kartentext — samt allem, was das Modell sehen soll.

        Nur nach VORN. Der Text steht in einer Vorschau; für vergangene
        Sitzungen gibt es später den Beschluss.

        Mit ``ksinr`` genau EINE Sitzung, dann ohne Zeitfenster: Der Aufrufer
        hat sie schon in der Hand (die Tagesordnungs-Mail, sobald eine neue
        Tagesordnung erscheint), und ihr Termin kann weiter als drei Wochen
        entfernt liegen.

        Und sonst: **jeder inhaltliche Punkt**. Die Deckelung auf Tragweite
        ≥ 40 stammte aus dem Bild-Kanal — dort kommen von 97 öffentlichen
        TOPs einer Woche rund 20 auf eine Karte, der Rest wäre bezahlt und
        nie gelesen. Im Web wird jede Tagesordnung ganz gelesen, und dort
        stand unter den anderen 75 die titelbasierte Kurzfassung oder nichts
        (Tims Entscheidung 30.08.26). Ein Aufruf kostet Bruchteile eines
        Cents; die Deckelung war fürs Bild gedacht, nicht fürs Budget.

        Die Routine bleibt trotzdem draußen — „Feststellung der
        Beschlussfähigkeit" braucht keinen Text; dafür sorgt derselbe
        ``_FORMALIE_RE`` wie im Tragweite-Lauf. Und eine Bewertung ist keine
        Bedingung mehr, sondern nur noch die Reihenfolge: Was hoch bewertet
        ist, kommt zuerst dran, Unbewertetes danach.

        Der Vorlagentext kommt UNGEKÜRZT (die Auswahl trifft
        social_text.kontext, die kennt die Budgets); die Anlagen holt der
        Aufrufer über anlagen_fuer.
        """
        from datetime import date, timedelta

        heute = date.today().isoformat()
        bis = (date.today() + timedelta(days=tage_voraus)).isoformat()
        if ksinr is not None:
            heute, bis = "0000-00-00", "9999-99-99"
        sql = self._SOCIAL_MATERIAL_SQL + """
                 -- Offen ist auch, was schon einen Text, aber noch keine
                 -- Überschrift hat (Zeilen von vor 09/2026): Beides entsteht
                 -- in EINEM Aufruf, der Text wird dabei neu geschrieben.
                 WHERE a.is_public = 1 AND (so.text IS NULL OR so.headline IS NULL)
                   AND COALESCE(i.impact, 0) >= ?
                   AND cs.session_date >= ? AND cs.session_date <= ?
                   AND a.title IS NOT NULL AND length(a.title) >= 8
                   -- Nur Punkte, zu denen es überhaupt etwas zu lesen gibt.
                   -- Ohne Vorlage und ohne Anlage sähe das Modell nur den
                   -- Titel — und einen Satz aus dem Titel allein gibt es
                   -- schon: die Kurzfassung. Ein zweiter wäre bezahlt und
                   -- nicht besser. Sie kommen im nächsten Lauf wieder,
                   -- sobald der Vorlagentext nachgeladen ist.
                   AND (v.raw_text IS NOT NULL OR v.proposed_decision IS NOT NULL
                        OR anlage_text IS NOT NULL)"""
        args: tuple = (mindest_wichtig, heute, bis)
        if ksinr is not None:
            sql += " AND a.ksinr = ?"
            args += (ksinr,)
        sql += " ORDER BY COALESCE(i.impact, -1) DESC, cs.session_date"
        roh = [dict(r) for r in self._conn.execute(sql, args)]
        # Formalien in Python heraus, nicht in SQL — dasselbe Muster wie in
        # `agenda_items_needing_impact`: Ein LIMIT vor dem Filter lieferte
        # sonst eine halb leere Liste, weil gut die Hälfte der Zeilen
        # „Genehmigung der Tagesordnung" heißt.
        echte = [r for r in roh if not self._FORMALIE_RE.search(r["title"] or "")]
        return echte[:limit] if limit is not None else echte

    #: As far back as ``check_protocols`` looks for minutes (``SEARCH_DAYS``).
    #: Older ones only arrive when the archive is filled up: on 03.12.2026 that
    #: put 1195 minutes from 2006 on into „Seit deinem letzten Besuch".
    ARCHIVE_DAYS = 365

    def updates_since(self, since: str, until: str, offset: int = 0, limit: int | None = 3,
                      kind: str | None = None, committee: str | None = None,
                      today: str | None = None, seen: dict[str, str] | None = None) -> dict:
        """Öffentliche Ergänzungen nach Eingang, niemals nach Sitzungstag.

        Ein Protokoll erscheint einmal, Wiederverarbeitung zählt nicht erneut.
        War seine Sitzung beim Eingang länger als ``ARCHIVE_DAYS`` her, haben
        wir es fürs Archiv nachgetragen: Das ist nichts Neues aus dem Rat.
        Tagesordnungen stammen aus unveränderlichen Snapshots/Änderungen, nicht
        aus fetched_at (das jeder Abruf überschreibt). Änderungen derselben
        Sitzung bündeln wir; eine gerade erst neue Agenda zählt nicht doppelt.

        ``seen`` sind die als gesehen weggeklickten Einträge des Kontos
        (Kennung → Eingang beim Wegklicken, aus ``Store.seen_updates``). Sie
        fallen heraus, solange ihr Eingang nicht jünger ist; ``hidden`` zählt
        sie. Gefiltert wird hier und nicht im SQL, weil die Marken in der
        Konten-Datenbank liegen. ``limit=None`` liefert alle Einträge.

        ``items`` name the results first. With more than two of them, the next
        new agenda stands third: at the end of forty results nobody would see
        that one is out.
        """
        from zoneinfo import ZoneInfo

        today = today or datetime.now(ZoneInfo("Europe/Berlin")).date().isoformat()
        query = """
            WITH first_agenda AS (
                SELECT ksinr, MIN(created_at) arrived FROM agenda_snapshots GROUP BY ksinr
            ), events AS (
                SELECT 'protocol' kind, ksinr, available_at arrived FROM council_protocols
                WHERE status = 'ok' AND available_at IS NOT NULL
                UNION ALL
                SELECT 'agenda', ksinr, arrived FROM first_agenda
                UNION ALL
                SELECT 'agenda_change', c.ksinr, MAX(c.changed_at) FROM agenda_changes c
                LEFT JOIN first_agenda a ON a.ksinr = c.ksinr
                WHERE julianday(c.changed_at) > julianday(:since)
                  AND julianday(c.changed_at) <= julianday(:until)
                  AND (a.arrived IS NULL OR julianday(a.arrived) <= julianday(:since))
                GROUP BY c.ksinr
            ), visible AS (
                SELECT e.*, s.committee, s.session_date,
                    CASE WHEN e.kind = 'protocol' THEN (
                        SELECT COUNT(*) FROM council_decisions d
                        WHERE d.ksinr = e.ksinr AND d.kind = 'decision'
                    ) ELSE 0 END decision_count
                FROM events e JOIN council_sessions s ON s.ksinr = e.ksinr
                WHERE julianday(e.arrived) > julianday(:since)
                  AND julianday(e.arrived) <= julianday(:until)
                  AND s.session_date >= CASE WHEN e.kind = 'protocol'
                      THEN date(e.arrived, :archive) ELSE :today END
                  AND (:kind IS NULL OR e.kind = :kind)
                  AND (:committee IS NULL OR s.committee = :committee)
            )
            SELECT * FROM visible ORDER BY
                CASE WHEN kind = 'protocol' THEN session_date END DESC,
                CASE WHEN kind != 'protocol' THEN session_date END ASC, ksinr DESC
        """
        rows = self._conn.execute(query, {"since": since, "until": until, "today": today,
                                         "archive": f"-{self.ARCHIVE_DAYS} days",
                                         "kind": kind, "committee": committee}).fetchall()
        marks = seen or {}

        def was_seen(row) -> bool:
            mark = marks.get(f"{row['kind']}:{row['ksinr']}")
            return mark is not None and row["arrived"] <= mark

        shown = [row for row in rows if not was_seen(row)]
        hidden = len(rows) - len(shown)
        rows = shown
        counts: dict[str, int] = {}
        groups: dict[tuple[str, str], dict] = {}
        for row in rows:
            counts[row["kind"]] = counts.get(row["kind"], 0) + 1
            key = (row["kind"], row["committee"])
            if key not in groups:
                groups[key] = {
                    "kind": row["kind"], "committee": row["committee"], "count": 0,
                    "first_session_date": row["session_date"], "last_session_date": row["session_date"],
                    "latest": {**dict(row), "id": f"{row['kind']}:{row['ksinr']}"},
                }
            group = groups[key]
            group["count"] += 1
            group["first_session_date"] = min(group["first_session_date"], row["session_date"])
            group["last_session_date"] = max(group["last_session_date"], row["session_date"])
        results = [row for row in rows if row["kind"] == "protocol"]
        ahead = [row for row in rows if row["kind"] != "protocol"]
        ordered = results[:2] + ahead[:1] + results[2:] + ahead[1:]
        page = ordered[offset:] if limit is None else ordered[offset:offset + limit]
        outcomes = self._outcomes_by_session([row["ksinr"] for row in page if row["kind"] == "protocol"])
        points = self._public_items_by_session([row["ksinr"] for row in page if row["kind"] != "protocol"])
        return {"counts": counts, "groups": list(groups.values()), "total": sum(counts.values()),
                "hidden": hidden, "items": [
                    {**dict(row), "id": f"{row['kind']}:{row['ksinr']}",
                     "outcomes": outcomes.get(row["ksinr"], {}) if row["kind"] == "protocol" else {},
                     "item_count": points.get(row["ksinr"], 0)} for row in page]}

    def _outcomes_by_session(self, ksinrs: list[int]) -> dict[int, dict[str, int]]:
        """{session: {outcome: decisions}}; adds up to ``decision_count``."""
        out: dict[int, dict[str, int]] = {}
        for row in self._conn.execute(
                "SELECT ksinr, COALESCE(outcome, 'no_decision') outcome, COUNT(*) n FROM council_decisions "
                f"WHERE kind = 'decision' AND ksinr IN ({','.join('?' * len(ksinrs))}) GROUP BY 1, 2", ksinrs):
            out.setdefault(row["ksinr"], {})[row["outcome"]] = row["n"]
        return out

    def _public_items_by_session(self, ksinrs: list[int]) -> dict[int, int]:
        """{session: public items}, without mere headings (``course.item_counts``)."""
        from council import course  # noqa: PLC0415

        agendas: dict[int, list[dict]] = {}
        for row in self._conn.execute(
                "SELECT ksinr, item_number, title, template_number, is_public FROM council_agenda_items "
                f"WHERE ksinr IN ({','.join('?' * len(ksinrs))}) ORDER BY id", ksinrs):
            agendas.setdefault(row["ksinr"], []).append(dict(row))
        return {ksinr: course.item_counts(rows)[0] for ksinr, rows in agendas.items()}

    def _with_item_counts(self, sessions: list[dict]) -> list[dict]:
        """Sets ``n_items`` to the number the session page shows as public. The
        queries count agenda rows, and those hold the headings and the closed
        part as well: the council session of 21.12.2026 had 55 in the list, 46
        in the weekly preview and 36 on the page of an item."""
        counts = self._public_items_by_session([s["ksinr"] for s in sessions if s["ksinr"]])
        for s in sessions:
            s["n_items"] = counts.get(s["ksinr"], 0)
        return sessions

    def save_agenda_snapshot(self, ksinr: int, agenda_hash: str, items: list[dict]) -> None:
        """Öffentliche Tagesordnungspunkte zu diesem Hash einfrieren — die
        Vergleichsbasis für die Diff-Änderungsmeldung. INSERT OR IGNORE:
        Derselbe Stand wird nie überschrieben."""
        import json as _json
        now = datetime.utcnow().isoformat(timespec="seconds")
        with self._conn:
            self._conn.execute(
                "INSERT OR IGNORE INTO agenda_snapshots (ksinr, agenda_hash, items_json, created_at) "
                "VALUES (?, ?, ?, ?)",
                (ksinr, agenda_hash, _json.dumps(items, ensure_ascii=False), now))

    def get_agenda_snapshot(self, ksinr: int, agenda_hash: str) -> list[dict] | None:
        import json as _json
        row = self._conn.execute(
            "SELECT items_json FROM agenda_snapshots WHERE ksinr = ? AND agenda_hash = ?",
            (ksinr, agenda_hash)).fetchone()
        if row is None:
            return None
        try:
            return _json.loads(row[0])
        except ValueError:
            return None

    def get_latest_agenda_snapshot(self, ksinr: int) -> list[dict] | None:
        """Der jüngste eingefrorene Stand — die Vergleichsbasis der
        Änderungs-Chronik (unabhängig davon, wer benachrichtigt wurde)."""
        import json as _json
        row = self._conn.execute(
            "SELECT items_json FROM agenda_snapshots WHERE ksinr = ? "
            "ORDER BY created_at DESC, rowid DESC LIMIT 1", (ksinr,)).fetchone()
        if row is None:
            return None
        try:
            return _json.loads(row[0])
        except ValueError:
            return None

    def save_agenda_change(self, ksinr: int, diff: dict) -> None:
        """Eine erkannte Tagesordnungs-Änderung in die Chronik schreiben —
        die Sitzungsseite zeigt daraus „Zuletzt geändert"."""
        import json as _json
        now = datetime.utcnow().isoformat(timespec="seconds")
        with self._conn:
            self._conn.execute(
                "INSERT INTO agenda_changes (ksinr, changed_at, diff_json) VALUES (?, ?, ?)",
                (ksinr, now, _json.dumps(diff, ensure_ascii=False)))

    def agenda_changes(self, ksinr: int, limit: int = 3) -> list[dict]:
        """Die jüngsten Änderungen einer Sitzung, neueste zuerst:
        ``[{changed_at, diff}]`` — der Diff in der Form von
        ``agenda_diff.diff_tagesordnung`` (Paare als 2er-Listen)."""
        import json as _json
        rows = self._conn.execute(
            "SELECT changed_at, diff_json FROM agenda_changes "
            "WHERE ksinr = ? ORDER BY id DESC LIMIT ?", (ksinr, limit)).fetchall()
        out: list[dict] = []
        for r in rows:
            try:
                out.append({"changed_at": r["changed_at"], "diff": _json.loads(r["diff_json"])})
            except ValueError:
                continue
        return out

    def save_summary(self, ksinr: int, agenda_hash: str, summary: str) -> None:
        now = datetime.utcnow().isoformat(timespec="seconds")
        with self._conn:
            self._conn.execute(
                "INSERT OR REPLACE INTO committee_summaries (ksinr, agenda_hash, summary, created_at) VALUES (?, ?, ?, ?)",
                (ksinr, agenda_hash, summary, now),
            )

    def save_committees(self, committees: list[tuple[str, int | None]]) -> None:
        with self._conn:
            self._conn.executemany(
                "INSERT OR REPLACE INTO committees (name, kgrnr) VALUES (?, ?)",
                [(name, kgrnr) for name, kgrnr in committees],
            )

    def get_all_committee_names(self) -> list[str]:
        rows = self._conn.execute(
            "SELECT name FROM committees ORDER BY name"
        ).fetchall()
        if rows:
            return [r[0] for r in rows]
        # Fallback: derive names from scraped sessions
        rows = self._conn.execute(
            "SELECT DISTINCT committee FROM council_sessions ORDER BY committee"
        ).fetchall()
        return [r[0] for r in rows]

    def agenda_summaries_for(self, ksinr: int) -> dict[str, str]:
        """{item_number: KI-Kurzfassung} einer Sitzung.

        Für TOPs ohne Vorlage ist die Kurzfassung die einzige Inhaltsangabe,
        die es gibt — und damit das einzige, woran die Themen-Zuordnung sich
        gegenprüfen lässt (siehe ``watcher._pruefe_am_text``).
        """
        return {r["item_number"]: r["summary"] for r in self._conn.execute(
            "SELECT item_number, summary FROM agenda_item_summaries WHERE ksinr = ?",
            (ksinr,)) if r["summary"]}

    def agenda_social_texts(self, ksinr: int) -> dict[str, str]:
        """{item_number: Kartentext} einer Sitzung (``agenda_item_social``).

        Der bessere der beiden Sätze: aus Vorlage UND Anlagen geschrieben,
        während die Kurzfassung nur den Titel kennt. Wer beides braucht, nimmt
        ``agenda_items`` — das legt sie nebeneinander an jeden Punkt.
        """
        return {r["item_number"]: r["text"] for r in self._conn.execute(
            "SELECT item_number, text FROM agenda_item_social WHERE ksinr = ?",
            (ksinr,)) if r["text"]}

    def agenda_social_headlines(self, ksinr: int) -> dict[str, str]:
        """{item_number: plain-language headline} of a session (``agenda_item_social``).

        The card text is written to stand under this headline, not under the
        official title — a mail that shows the text shows the headline with it.
        """
        return {r["item_number"]: r["headline"] for r in self._conn.execute(
            "SELECT item_number, headline FROM agenda_item_social WHERE ksinr = ?",
            (ksinr,)) if (r["headline"] or "").strip()}

    def agenda_wichtigkeit(self, ksinr: int) -> dict[str, int]:
        """{item_number: Tragweite 0–100} einer Sitzung (``agenda_item_impact``).

        Nur die bewerteten Punkte — wo nichts steht, steht auch hier nichts;
        eine geratene Null wäre eine Aussage, die niemand getroffen hat. Der
        Aufrufer (die Tagesordnungs-Mail) hebt danach die stärksten Punkte
        hervor.

        Die beiden lesezeitigen Korrekturen der Wochen-Karte gelten mit,
        sonst hieße derselbe Punkt an zwei Stellen verschieden wichtig:
        ``formalakt_deckel`` drückt Widmung/Einziehung/Umstufung nach unten,
        ``dringlichkeits_boden`` hebt Dringlichkeitsanträge an.
        """
        from council.impact import dringlichkeits_boden, formalakt_deckel  # noqa: PLC0415

        out: dict[str, int] = {}
        for r in self._conn.execute(
                "SELECT i.item_number, i.impact, a.title FROM agenda_item_impact i "
                "LEFT JOIN council_agenda_items a "
                "       ON a.ksinr = i.ksinr AND a.item_number = i.item_number "
                "WHERE i.ksinr = ? AND i.impact IS NOT NULL", (int(ksinr),)):
            wert = int(r["impact"])
            deckel = formalakt_deckel(r["title"])
            if deckel is not None and wert > deckel:
                wert = deckel
            boden = dringlichkeits_boden(r["item_number"])
            if boden is not None and wert < boden:
                wert = boden
            out[r["item_number"]] = wert
        return out

    #: Das Ergebnis, das die Tagesordnung im Titel nachträgt („… Beschluss:
    #: zurückgestellt/abgesetzt") — nicht jede Sitzung trägt es.
    _TOP_ERGEBNIS = re.compile(r"\s*Beschluss:\s*(.+?)\s*$")

    def agenda_since_decisions(self, template_numbers: list[str],
                               today: str | None = None, limit: int = 8) -> list[dict]:
        """Tagesordnungs-Stationen einer Vorlage NACH ihrem jüngsten Beschluss.

        Brokhausen, 24.09.2026: Die Antwort sagte „im Mai vertagt" — am 18.06.
        war der Punkt aber schon wieder abgesetzt (steht im Titel des
        Tagesordnungspunkts) und am 27.08. erneut auf der Tagesordnung, nur
        das Protokoll fehlte noch. Beschlüsse kennt die KI-Frage erst mit dem
        Protokoll, Wochen nach der Sitzung; die Tagesordnung ist sofort da.

        Je Station: ``template_number``, ``title`` (ohne Ergebnis-Zusatz),
        ``outcome`` (der Zusatz, sonst ``None``), ``session_date``,
        ``committee``, ``ksinr`` — älteste zuerst, höchstens ``limit``."""
        nrs = sorted({(n or "").strip() for n in template_numbers if n and str(n).strip()})
        if not nrs:
            return []
        heute = today or date.today().isoformat()
        ph = ",".join("?" * len(nrs))
        juengst = {r[0]: r[1] for r in self._conn.execute(
            f"SELECT d.template_number, MAX(s.session_date) FROM council_decisions d "
            f"JOIN council_sessions s ON s.ksinr = d.ksinr "
            f"WHERE d.template_number IN ({ph}) GROUP BY d.template_number", nrs)}
        rows = self._conn.execute(
            f"SELECT a.template_number, a.title, s.session_date, s.committee, s.ksinr "
            f"FROM council_agenda_items a JOIN council_sessions s ON s.ksinr = a.ksinr "
            f"WHERE a.template_number IN ({ph}) AND s.session_date <= ? "
            f"ORDER BY s.session_date, a.id", [*nrs, heute]).fetchall()
        out: list[dict] = []
        gesehen: set[tuple] = set()
        for r in rows:
            nr = r["template_number"]
            if nr not in juengst or str(r["session_date"]) <= str(juengst[nr]):
                continue
            if (nr, r["ksinr"]) in gesehen:
                continue
            gesehen.add((nr, r["ksinr"]))
            titel = r["title"] or ""
            m = self._TOP_ERGEBNIS.search(titel)
            out.append({"template_number": nr,
                        "title": titel[:m.start()] if m else titel,
                        "outcome": m.group(1) if m else None,
                        "session_date": r["session_date"], "committee": r["committee"],
                        "ksinr": r["ksinr"]})
        return out[:limit]

    def agenda_items(self, ksinr: int) -> list[dict]:
        rows = self._conn.execute(
            """SELECT item_number, title, template_number, kvonr, is_public
               FROM council_agenda_items WHERE ksinr = ?
               ORDER BY id""",
            (ksinr,),
        ).fetchall()
        out = [dict(r) for r in rows]
        # Anhänge je TOP dazulegen (Tims Befund 12.08.) — ein Query, gruppiert.
        anl: dict[str, list[dict]] = {}
        for r in self._conn.execute(
                "SELECT item_number, label, url FROM council_agenda_attachments "
                "WHERE ksinr = ? ORDER BY id", (ksinr,)):
            anl.setdefault(r["item_number"], []).append({"label": r["label"], "url": r["url"]})
        zus = {r["item_number"]: r["summary"] for r in self._conn.execute(
            "SELECT item_number, summary FROM agenda_item_summaries WHERE ksinr = ?", (ksinr,))}
        # Der bessere der beiden Texte, wo es ihn gibt (agenda_item_social):
        # Er kennt Vorlage UND Anlagen, während `summary` allein aus dem Titel
        # entsteht („Du kennst nur den Titel des Punktes" steht wörtlich in
        # deren Prompt). Beide fahren mit — der Aufrufer entscheidet, aber die
        # Reihenfolge steht hier fest, damit Web und iOS dieselbe wählen.
        kartentext = {r["item_number"]: r["text"] for r in self._conn.execute(
            "SELECT item_number, text FROM agenda_item_social WHERE ksinr = ?", (ksinr,))}
        from .citizen_questions import QUESTION_TIME_RE  # noqa: PLC0415
        from .dringlichkeit import ist_dringlichkeitsantrag  # noqa: PLC0415 — Ringschluss

        for item in out:
            item["anlagen"] = anl.get(item["item_number"], [])
            if item["anlagen"] and QUESTION_TIME_RE.search(item["title"] or ""):
                item["anlagen"] = self._labelled_questions(int(ksinr), item["item_number"], item["anlagen"])
            item["summary"] = zus.get(item["item_number"])
            item["social_text"] = kartentext.get(item["item_number"])
            # Ein abgeleiteter Punkt, kein amtlicher (council/dringlichkeit.py).
            # Das Flag entscheidet hier und nicht im Frontend, damit Web und
            # App denselben Punkt hervorheben.
            item["dringlich"] = ist_dringlichkeitsantrag(item["item_number"])
        return out

    def session_topics(self, ksinr: int) -> list[str]:
        """What a session dealt with: the short titles of its public items,
        without formalities, rubrics and the committee sections of the
        council's agenda — the important decisions first, the rest in agenda
        order.

        For the description of the session page in search hits. Until 12/2026
        every session said the same sentence there („Tagesordnung und
        Beschlüsse … verständlich aufbereitet"); a search for „Bezahlkarte"
        found nothing in it to recognise the session by, while the page of
        another site listed the agenda.
        """
        from council import course  # noqa: PLC0415
        from council.impact import formalakt_deckel  # noqa: PLC0415

        gewicht: dict[str, int] = {}
        for d in self._conn.execute(
                "SELECT item_number, importance FROM council_decisions "
                "WHERE ksinr = ? AND kind = 'decision'", (int(ksinr),)):
            for n in _punkt_nummer(d["item_number"]):
                gewicht.setdefault(n, d["importance"] or 0)
        punkte: list[tuple[tuple[int, int, int], str]] = []
        gesehen: set[str] = set()
        for i, r in enumerate(self._conn.execute(
                "SELECT item_number, title FROM council_agenda_items "
                "WHERE ksinr = ? AND is_public = 1 ORDER BY id", (int(ksinr),))):
            titel = course.strip_result(r["title"])
            if (not titel or course.FRAME_RE.search(titel) or course.SECTION_RE.match(titel)
                    or course.MOTIONS_RE.match(titel)):
                continue
            kurz = self._titel_zerlegen(course.strip_applicant(titel))[1] or titel
            kurz = course.DRINGLICH_PREFIX_RE.sub("", kurz).strip() or kurz
            if kurz.casefold() in gesehen:
                continue
            gesehen.add(kurz.casefold())
            w = gewicht.get((_punkt_nummer(r["item_number"]) or [""])[0], 0)
            # Street dedications last: they make a long-standing state
            # official and changed nothing for anyone (``formalakt_deckel``).
            rang = (0, -w, i) if w >= self.WICHTIG_MINDEST else (
                (2, 0, i) if formalakt_deckel(titel) is not None else (1, 0, i))
            punkte.append((rang, kurz))
        return [kurz for _rang, kurz in sorted(punkte)]

    def template_decision_ids(self, template_number: str, ksinrs: list[int]) -> dict[int, int]:
        """The decision a template got in each of these sessions (ksinr → id).

        Only within the sessions of its own path: the council info system
        reuses template numbers, the path's sessions pin the right one.
        """
        if not ksinrs:
            return {}
        ph = ",".join("?" * len(ksinrs))
        return {r[0]: r[1] for r in self._conn.execute(
            f"SELECT ksinr, MIN(id) FROM council_decisions WHERE template_number = ? "
            f"AND kind = 'decision' AND ksinr IN ({ph}) GROUP BY ksinr",
            [template_number, *ksinrs])}

    def motion_journey(self, title: str | None) -> list[dict]:
        """The path of a motion WITHOUT a template through the committees,
        oldest first: one stop per session, with its decision where the
        protocol has one.

        A template has its deliberation path from the council info system; a
        motion has nothing that ties its sessions together but its title with
        sender and date (``course.motion_stem``). Until 12/2026 the decision
        page of the CDU motion on the payment card (postponed in committee
        twice, taken off the council's agenda once) showed none of the other
        two sessions. Empty without a dated sender.
        """
        from council import course  # noqa: PLC0415

        stem = course.motion_stem(title)
        if not stem:
            return []
        return [{k: v for k, v in s.items() if k != "template_number"}
                for s in self.motion_journeys({stem}).get(stem, [])]

    def motion_journeys(self, stems: set[str]) -> dict[str, list[dict]]:
        """``motion_journey`` for several motions at once, by their stem — one
        pass over the agendas instead of one per motion (a council agenda has
        a dozen of them)."""
        from council import course  # noqa: PLC0415

        daten = sorted({m.group(0) for stem in stems if (m := course.DATED_RE.search(stem))})
        if not daten:
            return {}
        wo = " OR ".join("{t}.title LIKE ?" for _ in daten)
        muster = [f"%{d}%" for d in daten]
        beschluesse: dict[str, dict[int, dict]] = {}
        for d in self._conn.execute(
                "SELECT d.id, d.ksinr, d.title, d.outcome FROM council_decisions d "
                f"WHERE d.kind = 'decision' AND ({wo.format(t='d')}) ORDER BY d.id", muster):
            stem = course.motion_stem(d["title"])
            if stem in stems:
                beschluesse.setdefault(stem, {}).setdefault(d["ksinr"], dict(d))
        stopps: dict[str, dict[int, dict]] = {}
        for r in self._conn.execute(
                "SELECT a.ksinr, a.item_number, a.title, a.template_number, s.committee, s.session_date "
                "FROM council_agenda_items a JOIN council_sessions s ON s.ksinr = a.ksinr "
                f"WHERE a.is_public = 1 AND ({wo.format(t='a')}) ORDER BY a.id", muster):
            stem = course.motion_stem(r["title"])
            if stem not in stems or r["ksinr"] in stopps.get(stem, {}):
                continue
            hier = beschluesse.get(stem, {}).get(r["ksinr"])
            stopps.setdefault(stem, {})[r["ksinr"]] = {
                "ksinr": r["ksinr"], "committee": r["committee"], "session_date": r["session_date"],
                "item_number": r["item_number"], "decision_id": hier["id"] if hier else None,
                "outcome": (hier or {}).get("outcome") or course.outcome_from_title(r["title"]),
                "template_number": (r["template_number"] or "").strip() or None,
            }
        # A decision whose session has no agenda row with this title (older
        # protocols name it differently) still belongs on the path.
        for stem, je_sitzung in beschluesse.items():
            fehlend = [k for k in je_sitzung if k not in stopps.get(stem, {})]
            if not fehlend:
                continue
            ph = ",".join("?" * len(fehlend))
            for s in self._conn.execute(
                    f"SELECT ksinr, committee, session_date FROM council_sessions WHERE ksinr IN ({ph})",
                    fehlend):
                hier = je_sitzung[s["ksinr"]]
                stopps.setdefault(stem, {})[s["ksinr"]] = {
                    "ksinr": s["ksinr"], "committee": s["committee"], "session_date": s["session_date"],
                    "item_number": None, "decision_id": hier["id"], "outcome": hier["outcome"],
                    "template_number": None,
                }
        return {stem: sorted(je.values(), key=lambda s: (s["session_date"] or "", s["ksinr"]))
                for stem, je in stopps.items()}

    #: Höchstens so viele Punkte heißen auf der Sitzungsseite „wichtig" (Tims
    #: Entscheidung 10.11.2026; die Sitzungsliste zeigt zwei).
    KURS_WICHTIG_MAX = 3

    def session_course(self, ksinr: int, *, outlook: bool = False) -> dict | None:
        """Der „Kurs der Sitzung": Etappen und je Punkt Art, Piktogramm,
        „wichtig" und „schon vertagt" (``docs/plan-sitzungsseite-kurs.md``,
        Schritt 1; die Regeln selbst stehen in ``council/course.py``).

        ``None`` ohne Tagesordnung — dann gibt es keinen Kurs.

        **wichtig** ist kein neues Maß: Vor dem Protokoll dieselbe Auswahl wie
        in der Sitzungsliste (``sitzungs_highlights``), danach die wichtigsten
        Beschlüsse nach dem gespeicherten Wichtig-Wert — mit derselben
        Schwelle (``WICHTIG_MINDEST``), damit eine Routinesitzung keine
        behaupteten Schwerpunkte bekommt.

        ``outlook`` (flag ``sitzung-vorbereitung``) adds what the agenda
        itself does not hold (``council/store_outlook.py``): the stations the
        matter had under another number, ``next_stops`` from the template's
        planned route, and ``next_scheduled`` from the calendar. Mails and the
        session sentence do not ask for it and stay as they were.
        """
        from council import course  # noqa: PLC0415
        from council.impact import formalakt_deckel  # noqa: PLC0415

        from .dringlichkeit import ist_dringlichkeitsantrag  # noqa: PLC0415

        sitzung = self._conn.execute(
            "SELECT ksinr, committee, session_date, session_time FROM council_sessions WHERE ksinr = ?",
            (int(ksinr),)).fetchone()
        if not sitzung:
            return None
        rows = [dict(r) for r in self._conn.execute(
            "SELECT a.ksinr, a.item_number, a.title, a.template_number, a.kvonr, a.is_public, "
            "       v.kind AS template_kind "
            "FROM council_agenda_items a LEFT JOIN council_templates v ON v.kvonr = a.kvonr "
            "WHERE a.ksinr = ? ORDER BY a.id", (int(ksinr),))]
        if not rows:
            return None
        datum = sitzung["session_date"]

        oeffentlich = [r for r in rows if r["is_public"]]
        _eltern, _kopf, vorhaben = self._ueberschriften(oeffentlich)
        dringlich = {r["item_number"] for r in rows if ist_dringlichkeitsantrag(r["item_number"])}
        stages = course.build_stages(rows, {nr for (_k, nr) in vorhaben}, dringlich)

        # Behandlungsart an DIESEM Tag aus der Beratungsfolge.
        # Match by ksinr or committee first: when a committee and the council
        # meet on the same day (e.g. AfAA at 16:00 and Rat at 18:00), a bare
        # date filter would overwrite the committee's Vorberatung with the
        # council's Entscheidung.
        kvonrs = [r["kvonr"] for r in oeffentlich if r["kvonr"]]
        behandlung: dict[int, str] = {}
        if kvonrs:
            ph = ",".join("?" * len(kvonrs))
            je_kvonr: dict[int, list] = {}
            for b in self._conn.execute(
                    f"SELECT kvonr, ksinr, committee, result FROM council_deliberations "
                    f"WHERE kvonr IN ({ph}) AND date = ?",
                    [*kvonrs, datum]):
                if b["result"]:
                    je_kvonr.setdefault(b["kvonr"], []).append(b)
            for kv, eintraege in je_kvonr.items():
                treffer = (
                    next((b for b in eintraege if b["ksinr"] == int(ksinr)), None)
                    or next((b for b in eintraege if b["committee"] == sitzung["committee"]), None)
                    or (eintraege[0] if len(eintraege) == 1 else None)
                )
                if treffer:
                    behandlung[kv] = treffer["result"]

        nummer = _punkt_nummer
        titel_je_nummer = _titel_je_nummer(oeffentlich)
        beschluesse: dict[str, dict] = {}
        for d in self._conn.execute(
                "SELECT item_number, title, policy_field, importance, outcome, vote "
                "FROM council_decisions WHERE ksinr = ? AND kind = 'decision'", (int(ksinr),)):
            for n in nummer(d["item_number"]):
                if course.decision_fits(titel_je_nummer.get(n), d["title"]):
                    beschluesse.setdefault(n, dict(d))

        wichtig: dict[str, str | None] = {}
        protokoll = self.has_protocol(ksinr)
        # Minutes that never came: the results the council information system
        # shows are all there will be, and nobody is told to wait.
        overdue = not protokoll and bool(datum) and (
            date.today() - date.fromisoformat(datum[:10])).days > course.MINUTES_WAIT_DAYS
        final = protokoll or overdue
        if final and beschluesse:
            kandidaten = sorted(
                ((nr, d) for nr, d in beschluesse.items()
                 if (d["importance"] or 0) >= self.WICHTIG_MINDEST),
                key=lambda e: -(e[1]["importance"] or 0))
            agenda_nr = {nummer(r["item_number"])[0]: r["item_number"]
                         for r in oeffentlich if nummer(r["item_number"])}
            for nr, d in kandidaten:
                if nr in agenda_nr and len(wichtig) < self.KURS_WICHTIG_MAX:
                    # No reason: ``impact_reason`` argues for the score
                    # („Stärkste Rubrik ist das Geld …“), it is not written
                    # for readers — the result says why the item matters.
                    wichtig[agenda_nr[nr]] = None
        else:
            for p in self.sitzungs_highlights([int(ksinr)],
                                              max_je_sitzung=self.KURS_WICHTIG_MAX).get(int(ksinr), []):
                wichtig[p["item_number"]] = p.get("wichtig_grund")

        vertagt = course.postponed_counts(oeffentlich, *self._fruehere_vertagungen(
            sitzung["committee"], datum, oeffentlich))

        in_zellen = [nr for s in stages if s["kind"] != "closed"
                     for z in s["cells"] for nr in z["items"]]
        formal = {nr for s in stages for z in s["cells"] if z["title"] == "Formalien" for nr in z["items"]}
        unter_antraegen = set()
        for s in stages:
            if s["kind"] == "motions":
                unter_antraegen |= {nr for z in s["cells"] for nr in z["items"]}
        gruppe = {r["item_number"]: nr for (_k, nr) in vorhaben
                  for r in oeffentlich if course.parent_number(r["item_number"]) == nr}
        nach_nr = {r["item_number"]: r for r in rows}

        items: dict[str, dict] = {}
        # Empty while the flag is off: the app drew both labels without asking
        # for it, and 4715 Ö 12.1 stood there with the cost of a proposal the
        # council had replaced (24.12.2026).
        with_costs, with_amendments = features.an("aus-den-unterlagen"), features.an("aenderungsantraege")
        for nr in in_zellen:
            r = nach_nr[nr]
            titel = course.strip_result(r["title"])
            antrag = nr not in formal and (nr in dringlich or course.is_motion(titel, nr in unter_antraegen))
            typ = course.item_type(titel, r["template_kind"], behandlung.get(r["kvonr"] or 0),
                                   formality=nr in formal, motion=antrag)
            kurz = self._titel_zerlegen(course.strip_applicant(titel))[1] or titel
            # „Dringlichkeitsantrag: festgestellte PAK-Belastung" — die Art
            # steht schon in `type`, der Kurztitel nennt den Gegenstand.
            kurz = course.DRINGLICH_PREFIX_RE.sub("", kurz) or kurz
            feld = (beschluesse.get((nummer(nr) or [""])[0]) or {}).get("policy_field")
            items[nr] = {
                "short_title": kurz,
                "type": typ,
                "type_label": course.TYPE_LABELS[typ],
                "icon": course.icon(kurz, typ, feld),
                "applicant": course.applicant(titel) if antrag else None,
                "important": nr in wichtig,
                "important_reason": wichtig.get(nr),
                "postponed": 0 if typ in course.FRAME_TYPES else vertagt.get(nr, 0),
                "formality": nr in formal,
                "formal_act": formalakt_deckel(titel) is not None,
                "group": gruppe.get(nr),
                # Formalien, Fragestunde, Anfragen und Mitteilungen haben keinen
                # Vorgang — eine eigene Punkt-Seite zeigte dort nur den Titel.
                "own_page": typ not in course.FRAME_TYPES,
                "amendments_label": None,
                "amendment_parties": [],
                "cost_label": self.dossier_cost_label((nach_nr[nr].get("template_number") or "").strip() or None)
                if with_costs and typ not in course.FRAME_TYPES else None,
            }
            # Änderungsanträge am Punkt (docs/plan-vorlagen-aufbereiten.md § 6.2):
            # „2 Änderungsanträge · CDU, Volt" — die Beschriftung setzt das Backend.
            if with_amendments and typ not in course.FRAME_TYPES:
                zahl, parteien = self.amendment_summary(int(ksinr), nr)
                if zahl:
                    items[nr]["amendments_label"] = (
                        f"{zahl} Änderungsantr{'ag' if zahl == 1 else 'äge'}"
                        + (f" · {', '.join(parteien)}" if parteien else ""))
                    items[nr]["amendment_parties"] = parteien

        # Der Weg jeder Vorlage durch die Gremien, mit Ergebnis je Station —
        # „Der Weg dieser Vorlage" und „Vorgeschichte N Stationen".
        wege = self._vorlagen_wege([nach_nr[nr]["template_number"] for nr in items])
        # Was hier vertagt wurde und schon wieder auf einer Tagesordnung steht.
        ergebnis_hier = {nr: (beschluesse.get((nummer(nr) or [""])[0]) or {}).get("outcome")
                         or course.outcome_from_title(nach_nr[nr]["title"]) for nr in items}
        vertagt_hier = [nach_nr[nr] for nr, e in ergebnis_hier.items()
                        if e == "postponed" and items[nr]["type"] not in course.FRAME_TYPES]
        weiter = self._spaeter_wieder(sitzung["committee"], datum, vertagt_hier)
        for nr, it in items.items():
            tn = (nach_nr[nr]["template_number"] or "").strip()
            it["journey"] = wege.get(tn, []) if tn else []
            it["next_on_agenda"] = weiter.get(nr)
        if outlook:
            inhalt = {nr: nach_nr[nr] for nr, it in items.items() if it["type"] not in course.FRAME_TYPES}
            for nr, weg in self.complete_journeys(inhalt, {nr: items[nr]["journey"] for nr in inhalt}).items():
                items[nr]["journey"] = weg
            vorlaeufig = {} if protokoll else {
                (nummer(v["item_number"]) or [""])[0]: v["outcome"] for v in self.get_video_results(int(ksinr))}
            stopps = self.next_stops(
                dict(sitzung), inhalt, {nr: items[nr]["journey"] for nr in inhalt},
                {nr: ergebnis_hier[nr] or vorlaeufig.get((nummer(nr) or [""])[0]) for nr in inhalt})
            for nr, folge in stopps.items():
                # „Steht am … wieder auf der Tagesordnung“ says that one already.
                schon = (items[nr]["next_on_agenda"] or {}).get("ksinr")
                if rest := [st for st in folge if st["ksinr"] is None or st["ksinr"] != schon]:
                    items[nr]["next_stops"] = rest

        inhaltlich = sum(1 for it in items.values() if it["type"] not in course.FRAME_TYPES)
        # Der Satz zählt nur, was das Protokoll sagt — dieselbe Grundlage wie
        # die Farben im Kurs. Der Titel-Zusatz hilft nur beim Wiederfinden.
        ergebnisse = {nr: (beschluesse.get((nummer(nr) or [""])[0]) or {}).get("outcome")
                      for nr in items} if final else {}
        ergebnisse = ergebnisse if any(ergebnisse.values()) or protokoll else {}
        satz = course.summary_sentence(
            items, ergebnisse,
            {nr: (beschluesse.get((nummer(nr) or [""])[0]) or {}).get("vote") for nr in items},
            rat=(sitzung["committee"] or "").strip().startswith("Rat"),
            vorbei=bool(datum) and datum < date.today().isoformat() and not overdue)
        satz_quelle = "rule"
        # Hat das Modell den Satz zum selben Stand geschrieben, steht er statt
        # des gerechneten da; kam das Protokoll erst danach, gilt bis zum
        # nächsten Lauf der gerechnete (er kennt die Ergebnisse schon).
        gespeichert = self.session_sentence(int(ksinr))
        if gespeichert and gespeichert["stage"] == ("protocol" if any(ergebnisse.values()) else "agenda"):
            satz, satz_quelle = gespeichert["sentence"], "model"
            # Der Modell-Satz ist zeitlos („Auf der Tagesordnung stehen …") und
            # entsteht vor der Sitzung; danach fehlt ihm, was die Regel sagt.
            if not final and datum and datum < date.today().isoformat():
                satz = f"{satz} {course.NO_MINUTES_YET}"
        naechste = self._naechste_sitzung_des_gremiums(sitzung["committee"], datum)
        terminiert = self.next_meeting(sitzung["committee"], datum) if outlook and datum else None
        termin = terminiert or naechste
        # Wann das Protokoll kommt — nur, solange es fehlt (council/protokoll_erwartung.py).
        erwartung = None
        if not final and datum:
            from council.protokoll_erwartung import protocol_estimate  # noqa: PLC0415
            tage = [date.fromisoformat(r[0][:10]) for r in self._conn.execute(
                "SELECT DISTINCT session_date FROM council_sessions WHERE committee = ? AND session_date <= ?",
                (sitzung["committee"], datum))]
            erwartung = protocol_estimate(
                date.fromisoformat(datum[:10]),
                date.fromisoformat(termin["session_date"][:10]) if termin else None, tage)
        return {
            **({"next_scheduled": terminiert} if terminiert else {}),
            "start": (sitzung["session_time"] or "").strip() or None,
            "public_count": len(in_zellen),
            "closed_count": sum(s["count"] for s in stages if s["kind"] == "closed"),
            "substantive_count": inhaltlich,
            "summary": satz,
            "summary_source": satz_quelle,
            "next_session": naechste,
            "protocol_estimate": erwartung,
            "stages": stages,
            "items": items,
        }

    # ---- Lottis Satz zur Sitzung, vom Modell (council/session_summary.py) ----

    def session_sentence(self, ksinr: int) -> dict | None:
        r = self._conn.execute(
            "SELECT stage, sentence, material_hash, model, created_at FROM council_session_sentences "
            "WHERE ksinr = ?", (int(ksinr),)).fetchone()
        return dict(r) if r else None

    def save_session_sentence(self, ksinr: int, stage: str, sentence: str, material_hash: str, model: str) -> None:
        self._conn.execute(
            "INSERT OR REPLACE INTO council_session_sentences "
            "(ksinr, stage, sentence, material_hash, model, created_at) VALUES (?, ?, ?, ?, ?, ?)",
            (int(ksinr), stage, sentence, material_hash, model, datetime.now(UTC).isoformat(timespec="seconds")))
        self._conn.commit()

    def session_sentence_input(self, ksinr: int) -> dict | None:
        """Was der Satz braucht: Gremium, Datum, die Punkte aus dem Kurs, ihre
        Kurzfassungen und — mit Protokoll — das Ergebnis je Punkt. ``None``
        ohne Tagesordnung."""
        sitzung = self.get_session(int(ksinr))
        kurs = self.session_course(int(ksinr))
        if not sitzung or not kurs:
            return None
        ergebnisse: dict[str, str] = {}
        if self.has_protocol(int(ksinr)):
            je_nummer: dict[str, str] = {}
            for d in self._conn.execute(
                    "SELECT item_number, outcome FROM council_decisions WHERE ksinr = ? AND kind = 'decision' "
                    "AND outcome IS NOT NULL", (int(ksinr),)):
                for n in _punkt_nummer(d["item_number"]):
                    je_nummer.setdefault(n, d["outcome"])
            ergebnisse = {nr: je_nummer[n[0]] for nr in kurs["items"]
                          if (n := _punkt_nummer(nr)) and n[0] in je_nummer}
        return {"committee": sitzung["committee"], "session_date": sitzung["session_date"],
                "items": kurs["items"], "summaries": self.agenda_summaries_for(int(ksinr)),
                "outcomes": ergebnisse}

    def sessions_for_sentences(self, since: str) -> list[int]:
        """Sitzungen ab ``since`` mit öffentlicher Tagesordnung, jüngste zuerst."""
        return [r["ksinr"] for r in self._conn.execute(
            "SELECT s.ksinr FROM council_sessions s WHERE s.session_date >= ? AND EXISTS "
            "(SELECT 1 FROM council_agenda_items a WHERE a.ksinr = s.ksinr AND a.is_public) "
            "ORDER BY s.session_date DESC", (since,))]

    def session_decisions(self, ksinr: int, agenda: list[dict]) -> list[dict]:
        """The decisions of a session for its page. One that only shares its
        NUMBER with a procedural item (``course.decision_fits``) loses that
        number: the page and the app match by it, and would hang the decision
        on the wrong line."""
        from council import course  # noqa: PLC0415

        titel = _titel_je_nummer([p for p in agenda if p.get("is_public")])
        out = self.get_decisions(int(ksinr))
        for d in out:
            nummern = _punkt_nummer(d.get("item_number"))
            if d.get("kind") == "decision" and nummern and not any(
                    course.decision_fits(titel.get(n), d.get("title")) for n in nummern):
                d["item_number"] = None
        return out

    def session_item(self, ksinr: int, item_number: str, *, outlook: bool = False,
                     kurs: dict | None = None) -> dict | None:
        """Ein Tagesordnungspunkt für seine eigene Seite (Plan Sitzungsseite,
        Schritt 4): der Punkt, seine Angaben aus dem Kurs, die Vorgeschichte,
        die Unterlagen, der Beschluss (wenn es einen gibt) und die Nachbarn
        für Zurück und Weiter. ``None``, wenn es Sitzung oder Punkt nicht gibt
        oder der Punkt nichtöffentlich ist. ``kurs``: the finished
        ``session_course`` for callers that go through a whole session."""
        sitzung = self.get_session(int(ksinr))
        if not sitzung:
            return None
        kurs = kurs or self.session_course(int(ksinr), outlook=outlook)
        punkte = {r["item_number"]: r for r in self.agenda_items(int(ksinr))}
        nr = (item_number or "").strip()
        if not kurs or nr not in kurs["items"] or nr not in punkte:
            return None
        punkt = punkte[nr]
        reihe = [n for st in kurs["stages"] if st["kind"] != "closed" for z in st["cells"] for n in z["items"]]
        i = reihe.index(nr)

        def nachbar(n: str | None) -> dict | None:
            if not n:
                return None
            return {"item_number": n, "short_title": kurs["items"][n]["short_title"],
                    "type_label": kurs["items"][n]["type_label"]}

        beschluss = self.decision_of_item(int(ksinr), nr, punkt.get("title"))
        return {
            "ksinr": int(ksinr),
            "committee": sitzung["committee"],
            "session_date": sitzung["session_date"],
            "session_time": (sitzung.get("session_time") or "").strip() or None,
            "has_protocol": self.has_protocol(int(ksinr)),
            "item": {**punkt, "item_number": nr},
            "course_item": kurs["items"][nr],
            "decision_id": beschluss["id"] if beschluss else None,
            "decision_outcome": beschluss["outcome"] if beschluss else None,
            "decision_vote": beschluss["vote"] if beschluss else None,
            "history": self._punkt_vorgeschichte(sitzung, punkt, kurs["items"][nr]),
            "documents": self._punkt_unterlagen(punkt, kurs["items"][nr], int(ksinr)),
            "template_fields": self._punkt_vorlage_felder(punkt, int(ksinr), nr),
            "previous": nachbar(reihe[i - 1] if i > 0 else None),
            "next": nachbar(reihe[i + 1] if i + 1 < len(reihe) else None),
            "position": i + 1,
            "count": len(reihe),
            **({"cited_templates": genannt} if outlook and (
                genannt := self.cited_templates(
                    punkt.get("kvonr"), sitzung["session_date"],
                    ohne={s.get("template_number") for s in kurs["items"][nr]["journey"]})) else {}),
        }

    def _punkt_vorgeschichte(self, sitzung: dict, punkt: dict, item: dict) -> list[dict]:
        """Die Stationen eines Punkts, älteste zuerst, diese Sitzung zuletzt
        markiert: mit Vorlage ihr Weg durch die Gremien, ohne Vorlage die
        früheren Auftritte desselben datierten Antrags im selben Gremium
        (dieselbe Zuordnung wie beim gelben Punkt). Je Station Ergebnis,
        Beschluss-Kennung und dessen Kurzfassung, wo es sie gibt."""
        from council import course  # noqa: PLC0415

        stationen = [dict(s) for s in item.get("journey") or []] or self._datierte_stationen(
            sitzung["committee"], course.strip_result(punkt.get("title")))
        if len(stationen) < 2:
            return []
        ksinrs = sorted({s["ksinr"] for s in stationen})
        ph = ",".join("?" * len(ksinrs))
        beschluesse: dict[tuple, dict] = {}
        for d in self._conn.execute(
                f"SELECT id, ksinr, item_number, outcome, vote, simple_summary, summary FROM council_decisions "
                f"WHERE ksinr IN ({ph}) AND kind = 'decision'", ksinrs):
            for t in (d["item_number"] or "").split("/"):
                beschluesse.setdefault((d["ksinr"], re.sub(r"^\D+", "", t).strip()), dict(d))
        out = []
        for s in stationen:
            d = beschluesse.get((s["ksinr"], re.sub(r"^\D+", "", s["item_number"] or "").strip())) or {}
            out.append({**s, "outcome": d.get("outcome") or s.get("outcome"),
                        "vote": d.get("vote"), "decision_id": d.get("id"),
                        "text": d.get("simple_summary") or d.get("summary"),
                        "current": s["ksinr"] == sitzung["ksinr"]})
        return out

    def _datierte_stationen(self, committee: str, titel: str) -> list[dict]:
        """Die Auftritte eines datierten Antrags ohne Vorlage im selben Gremium
        — dieselbe Zuordnung wie beim gelben Punkt. Ohne Datum im Titel keine."""
        from council import course  # noqa: PLC0415

        if not course.DATED_RE.search(titel or ""):
            return []
        out = []
        for r in self._conn.execute(
                "SELECT a.item_number, a.title, s.ksinr, s.committee, s.session_date "
                "FROM council_agenda_items a JOIN council_sessions s ON s.ksinr = a.ksinr "
                "WHERE s.committee = ? AND substr(a.title, 1, ?) = ? ORDER BY s.session_date, a.id",
                (committee, len(titel), titel)):
            if course.strip_result(r["title"]) == titel:
                out.append({"ksinr": r["ksinr"], "committee": r["committee"],
                            "session_date": r["session_date"], "item_number": r["item_number"],
                            "outcome": course.outcome_from_title(r["title"])})
        return out

    def item_argument_material(self, ksinr: int, item_number: str) -> dict | None:
        """Der Stoff für „Argumente" und „Fraktionen" eines Punkts (Plan
        ``docs/plan-punkt-argumente.md``): der Vorgang dahinter (Vorlage, sonst
        datierter Titel), die Wortbeiträge ALLER seiner Stationen, älteste
        zuerst, die Vorlage und das Ergebnis der jüngsten Station mit Beschluss.

        Ein Wortbeitrag gehört zur Station, wenn seine TOP-Angabe dieselbe
        Nummer trägt oder der Titel im anderen steckt (die Extraktion schreibt
        bei einem Viertel der Beiträge nur den Titel). Sammel-TOPs bleiben
        außen vor. ``None`` für unbekannte oder nichtöffentliche Punkte und für
        den Rahmen der Sitzung (Protokoll, Fragestunde, Mitteilungen).

        Beiträge ohne Partei bekommen die Fraktion aus der Anwesenheitsliste
        ihrer Sitzung, wo der Name dort eindeutig ist
        (``arguments.fill_factions``, Feld ``party_source``)."""
        from council import arguments, course, outcome_note  # noqa: PLC0415

        r = self._conn.execute(
            "SELECT a.item_number, a.title, a.template_number, a.kvonr, a.is_public, "
            "       s.ksinr, s.committee, s.session_date "
            "FROM council_agenda_items a JOIN council_sessions s ON s.ksinr = a.ksinr "
            "WHERE a.ksinr = ? AND a.item_number = ?", (int(ksinr), (item_number or "").strip())).fetchone()
        if not r or not r["is_public"]:
            return None
        punkt = dict(r)
        titel = course.strip_result(punkt["title"])
        if course.FRAME_RE.search(titel):
            return None  # Protokoll, Fragestunde, Mitteilungen: kein Vorgang
        tn = (punkt["template_number"] or "").strip() or None
        key = arguments.subject_key(tn, titel)
        if not key:
            return None
        stationen = (self._vorlagen_wege([tn]).get(tn, []) if tn
                     else self._datierte_stationen(punkt["committee"], titel))
        if not stationen:
            stationen = [{"ksinr": punkt["ksinr"], "committee": punkt["committee"],
                          "session_date": punkt["session_date"], "item_number": punkt["item_number"]}]

        ksinrs = sorted({s["ksinr"] for s in stationen})
        ph = ",".join("?" * len(ksinrs))
        titel_je_station = {(a["ksinr"], a["item_number"]): a["title"] for a in self._conn.execute(
            f"SELECT ksinr, item_number, title FROM council_agenda_items WHERE ksinr IN ({ph})", ksinrs)}
        schluessel: dict[int, list[tuple[str, str]]] = {}
        for s in stationen:
            _, st_titel = WortbeitraegeMixin._top_schluessel(course.strip_result(titel_je_station.get(
                (s["ksinr"], s["item_number"])) or ""))
            schluessel.setdefault(s["ksinr"], []).append((arguments.re_nummer(s["item_number"]), st_titel))
        speeches = []
        for w in self._conn.execute(
                f"SELECT w.id, w.ksinr, w.page, w.top, w.speaker, w.party, w.text, "
                f"       cs.committee, cs.session_date AS date "
                f"FROM council_speeches w JOIN council_sessions cs ON cs.ksinr = w.ksinr "
                f"WHERE w.ksinr IN ({ph}) AND w.kind = 'speech' AND w.top IS NOT NULL "
                f"ORDER BY cs.session_date, w.position, w.id", ksinrs):
            w_nr, w_titel = WortbeitraegeMixin._top_schluessel(w["top"])
            if any(t in w_titel for t in WortbeitraegeMixin._SAMMEL_TOPS):
                continue
            for st_nr, st_titel in schluessel[w["ksinr"]]:
                if (w_nr and w_nr == st_nr) or (not w_nr and len(w_titel) >= 10 and len(st_titel) >= 10
                                                 and (w_titel in st_titel or st_titel in w_titel)):
                    speeches.append({**dict(w), "kind": "speech"})
                    break
        # Die Hälfte der Beiträge nennt keine Partei; die Anwesenheitsliste
        # derselben Sitzung kennt die Fraktion zum Datum des Beitrags.
        rosters: dict[int, list[dict]] = {}
        for a in self._conn.execute(
                f"SELECT ksinr, name, party, role FROM council_attendance WHERE ksinr IN ({ph})", ksinrs):
            rosters.setdefault(a["ksinr"], []).append(dict(a))
        arguments.fill_factions(speeches, rosters)
        for s in speeches:
            s["full_name"] = arguments.name_from_roster(s["speaker"], s["party"], rosters.get(s["ksinr"], []))

        template = None
        if tn:
            t = self._conn.execute(
                "SELECT kvonr, template_number, title, raw_text, document_url FROM council_templates "
                "WHERE template_number = ? AND status = 'ok' ORDER BY kvonr DESC LIMIT 1", (tn,)).fetchone()
            if t:
                # Ohne Datum: Das der Vorlage steht nicht im Bestand, und das der
                # ersten Beratung wäre ein anderes.
                template = {**dict(t), "date": None}

        note = ""
        for s in reversed(stationen):
            d = self._conn.execute(
                "SELECT outcome, raw_result FROM council_decisions WHERE ksinr = ? AND kind = 'decision' "
                "AND (item_number = ? OR item_number = ?) AND outcome IS NOT NULL LIMIT 1",
                (s["ksinr"], arguments.re_nummer(s["item_number"]), s["item_number"])).fetchone()
            if d:
                note = outcome_note.note(d["outcome"], d["raw_result"])
                break
        return {"subject_key": key, "title": titel, "template_number": tn, "stations": stationen,
                "speeches": speeches, "template": template, "outcome_note": note}

    def public_agenda_items_since(self, since: str) -> list[dict]:
        """(ksinr, item_number) aller öffentlichen Punkte ab ``since``, jüngste zuerst."""
        return [dict(r) for r in self._conn.execute(
            "SELECT a.ksinr, a.item_number FROM council_agenda_items a "
            "JOIN council_sessions s ON s.ksinr = a.ksinr "
            "WHERE s.session_date >= ? AND a.is_public ORDER BY s.session_date DESC, a.id", (since,))]

    def item_arguments_view(self, ksinr: int, item_number: str,
                            pages: dict[str, str] | None = None) -> dict | None:
        """Argumente und Fraktionen für die Punkt-Seite — oder ``None``, wenn
        keiner der beiden Reiter genug zu zeigen hat.

        ``pages``: slug → name of everybody who has a person page; without it
        no statement carries a ``person``."""
        from council import arguments  # noqa: PLC0415

        m = self.item_argument_material(ksinr, item_number)
        if not m:
            return None
        ksinrs = sorted({s["ksinr"] for s in m["speeches"]})
        urls: dict[int, str] = {}
        if ksinrs:
            ph = ",".join("?" * len(ksinrs))
            urls = {r["ksinr"]: r["document_url"] for r in self._conn.execute(
                f"SELECT ksinr, document_url FROM council_protocols WHERE ksinr IN ({ph}) "
                f"AND status = 'ok' AND document_url IS NOT NULL", ksinrs)}
        people: dict[int, dict] = {}
        for s in m["speeches"]:
            slug = self.person_slug(s["full_name"]) if pages and s["full_name"] else ""
            if pages and slug in pages:
                people[s["id"]] = {"slug": slug, "name": pages[slug]}
        return arguments.view(m, self.item_arguments(m["subject_key"]), urls, people)

    def page_questions(self, page_key: str) -> dict | None:
        """Gespeicherte Vorschlagsfragen einer Detailseite (``council/vorschlagsfragen.py``)."""
        r = self._conn.execute(
            "SELECT sources_hash, questions FROM page_questions WHERE page_key = ?", (page_key,)).fetchone()
        return {"sources_hash": r["sources_hash"], "questions": json.loads(r["questions"])} if r else None

    def save_page_questions(self, page_key: str, sources_hash: str, model: str, questions: list[str]) -> None:
        with self._conn:
            self._conn.execute(
                "INSERT INTO page_questions(page_key, sources_hash, model, questions, created_at) "
                "VALUES (?, ?, ?, ?, datetime('now')) ON CONFLICT(page_key) DO UPDATE SET "
                "sources_hash = excluded.sources_hash, model = excluded.model, "
                "questions = excluded.questions, created_at = excluded.created_at",
                (page_key, sources_hash, model, json.dumps(questions, ensure_ascii=False)))

    def item_arguments(self, subject_key: str) -> dict | None:
        """Die gespeicherte Auswertung eines Vorgangs samt Quellen-Prüfsumme."""
        r = self._conn.execute(
            "SELECT sources_hash, model, payload, created_at FROM agenda_item_arguments WHERE subject_key = ?",
            (subject_key,)).fetchone()
        if not r:
            return None
        return {"sources_hash": r["sources_hash"], "model": r["model"], "created_at": r["created_at"],
                "payload": json.loads(r["payload"])}

    def save_item_arguments(self, subject_key: str, sources_hash: str, model: str, payload: dict) -> None:
        self._conn.execute(
            "INSERT INTO agenda_item_arguments (subject_key, sources_hash, model, payload, created_at) "
            "VALUES (?, ?, ?, ?, ?) ON CONFLICT(subject_key) DO UPDATE SET sources_hash = excluded.sources_hash, "
            "model = excluded.model, payload = excluded.payload, created_at = excluded.created_at",
            (subject_key, sources_hash, model, json.dumps(payload, ensure_ascii=False),
             datetime.now(UTC).isoformat(timespec="seconds")))
        self._conn.commit()

    def _punkt_vorlage_felder(self, punkt: dict, ksinr: int, nr: str) -> TemplateFields | None:
        """Was die Vorlage schon trägt (``council/vorlage_felder.py``):
        Beschlussvorschlag, Kosten, Klima, Amt, Anträge — ohne Modell."""
        from council import vorlage_felder  # noqa: PLC0415

        tn = (punkt.get("template_number") or "").strip()
        vorlage = self.get_vorlage_by_nr(tn) if tn else None
        anlagen = self.anlagen_for_vorlage_nr(tn) if vorlage else []
        am_punkt = [dict(r) for r in self._conn.execute(
            "SELECT label, url, substr(COALESCE(raw_text, ''), 1, 4000) AS raw_text "
            "FROM council_agenda_attachments WHERE ksinr = ? AND item_number = ? AND label != 'Vorlage'",
            (ksinr, nr))]
        return vorlage_felder.build(vorlage if vorlage and vorlage.get("status") == "ok" else None,
                                    anlagen, am_punkt)

    def _punkt_unterlagen(self, punkt: dict, item: dict, ksinr: int) -> list[dict]:
        """Die Gegenlese-Liste des Punkts (docs/plan-vorlagen-aufbereiten.md,
        § 6.1, PR 7): je Dokument einmal, über alle Stationen der Vorlage, mit
        fortlaufender Nummer, Art, Antragsteller, Seiten und Merkmalen —
        Reihenfolge Vorlage, Anträge, Synopse und Satzung, Rest. Danach die
        Protokolle der früheren Stationen. Alles extern."""
        sitzungstag = self._conn.execute(
            "SELECT session_date FROM council_sessions WHERE ksinr = ?", (ksinr,)).fetchone()
        tag = sitzungstag["session_date"] if sitzungstag else None
        out: list[dict] = []
        docs = self.item_documents(ksinr, punkt["item_number"])
        later = self._amendments_of_later_sessions(ksinr, punkt["item_number"], docs)
        for n, d in enumerate(docs, 1):
            if not d.get("url"):
                continue
            out.append({
                "kind": "template" if d["doc_type"] == "template" else "attachment",
                "label": d["label"], "url": d["url"], "date": None,
                "document_id": d["document_id"], "list_no": n, "doc_type": d["doc_type"],
                "applicants": d["applicants"], "pages": d["n_pages"], "is_scan": d["is_scan"],
                # Erst nach dieser Sitzung an einem Punkt aufgetaucht (spätere Station).
                # Ein Änderungsantrag, der bei dieser Sitzung mitzählt, lag ihr vor,
                # auch wenn das Ratsinfo ihn erst an der nächsten angehängt hat.
                "after_session": (d["document_id"] in later if d["doc_type"] == "amendment" else
                                  bool(tag and d.get("first_seen") and d["first_seen"] > tag)),
            })
        if not out and punkt.get("kvonr"):
            # Ohne eingelesene Vorlage bleibt der Weg ins Ratsinfo.
            out.append({"kind": "template", "label": f"Vorlage {punkt.get('template_number') or ''}".strip(),
                        "url": ris.template_url(punkt["kvonr"]),
                        "date": None})
        frueher = [s for s in item.get("journey") or [] if s["ksinr"] != ksinr]
        if frueher:
            ph = ",".join("?" * len(frueher))
            urls = {r["ksinr"]: r["document_url"] for r in self._conn.execute(
                f"SELECT ksinr, document_url FROM council_protocols WHERE ksinr IN ({ph}) "
                f"AND status = 'ok' AND document_url IS NOT NULL", [s["ksinr"] for s in frueher])}
            for s in frueher:
                if s["ksinr"] in urls:
                    out.append({"kind": "protocol", "label": f"Protokoll {s['committee']}",
                                "url": urls[s["ksinr"]], "date": s["session_date"]})
        return out

    def agenda_item_subject(self, ksinr: int, item_number: str) -> dict | None:
        """Der Tagesordnungspunkt hinter ``refs.ksinr`` + ``refs.item_number``
        — der Gegenstand einer Frage von seiner Seite (Plan 3.10). Mit
        Protokoll-Beschluss dessen Kennung, sonst Titel, Gremium und Datum."""
        r = self._conn.execute(
            "SELECT a.item_number, a.title, a.template_number, a.is_public, s.committee, s.session_date "
            "FROM council_agenda_items a JOIN council_sessions s ON s.ksinr = a.ksinr "
            "WHERE a.ksinr = ? AND a.item_number = ?", (int(ksinr), (item_number or "").strip())).fetchone()
        if not r or not r["is_public"]:
            return None
        d = self.decision_of_item(int(ksinr), r["item_number"], r["title"])
        return {"item_number": r["item_number"], "title": r["title"],
                "template_number": (r["template_number"] or "").strip() or None,
                "committee": r["committee"], "session_date": r["session_date"],
                "decision_id": d["id"] if d else None}

    def decision_of_item(self, ksinr: int, item_number: str, title: str | None) -> dict | None:
        """The decision the minutes carry for an agenda item: by its number,
        joint votes ("10.2/10.3") included, and never one that only shares the
        number with a procedural item (``course.decision_fits``). The page and
        the questions asked on it have to mean the same one."""
        from council import course  # noqa: PLC0415

        wanted = _punkt_nummer(item_number)
        rows = [dict(r) for r in self._conn.execute(
            "SELECT id, ksinr, item_number, title, outcome, vote, no_votes, abstentions, summary, official_text "
            "FROM council_decisions WHERE ksinr = ? AND kind = 'decision' ORDER BY position", (int(ksinr),))]
        for match in (lambda d: _punkt_nummer(d["item_number"]) == wanted,
                      lambda d: bool(set(wanted) & set(_punkt_nummer(d["item_number"])))):
            for d in rows:
                if wanted and match(d) and course.decision_fits(title, d["title"]):
                    return d
        return None

    def template_stations_after(self, base: str, ksinr: int) -> list[dict]:
        """The public agenda items after the session ``ksinr`` that carry the
        template ``base`` or a revision of it ("26/0891" → "26/0891/1"), one
        per session, in the order of the sessions. Within a day the hour
        decides: a committee sits at 16:00, the council at 18:00."""
        rows = [dict(r) for r in self._conn.execute(
            "SELECT a.item_number, a.title, a.template_number, s.ksinr, s.committee, s.session_date "
            "FROM council_agenda_items a JOIN council_sessions s ON s.ksinr = a.ksinr "
            "WHERE a.is_public = 1 AND (a.template_number = ? OR a.template_number LIKE ? || '/%') "
            "ORDER BY s.session_date, s.session_time, s.committee = 'Rat', a.id", (base, base))]
        own = next((i for i, r in enumerate(rows) if r["ksinr"] == int(ksinr)), None)
        if own is None:
            return []
        out: dict[int, dict] = {}
        for r in rows[own + 1:]:
            if r["ksinr"] != int(ksinr):
                out.setdefault(r["ksinr"], r)
        return list(out.values())

    def public_item_number(self, ksinr: int | None, item_number: str | None) -> str | None:
        """The number of an item as the agenda writes it ("Ö 6.1") for the one
        a decision carries ("6.1", joint votes "10.2/10.3" — the first counts).
        ``None`` if the agenda does not have it or it was in closed session."""
        bare = re.sub(r"^\D+", "", (item_number or "").split("/")[0]).strip()
        if not ksinr or not bare:
            return None
        for r in self._conn.execute(
                "SELECT item_number FROM council_agenda_items WHERE ksinr = ? AND is_public = 1", (int(ksinr),)):
            if re.sub(r"^\D+", "", r["item_number"]).strip() == bare:
                return str(r["item_number"])
        return None

    def preliminary_result(self, ksinr: int, item_number: str) -> dict | None:
        """The result of an item before the minutes are there: from the
        recording, else from what was changed during the session. The rule of
        the session page (lib/ergebnisse.ts)."""
        from council import live_agenda, videos  # noqa: PLC0415

        results = self.get_video_results(ksinr)
        results += live_agenda.als_videoergebnisse(self.live_agenda_changes(ksinr), results)
        wanted = videos.strip_prefix(item_number)
        return next((v for v in results if videos.strip_prefix(v["item_number"]) == wanted), None)

    def _vorlagen_wege(self, vorlagen: list[str | None]) -> dict[str, list[dict]]:
        """Je Vorlage alle Tagesordnungs-Stationen, älteste zuerst, mit dem
        Ergebnis der Station: aus dem Protokoll, sonst aus dem Zusatz, den das
        Ratsinfo an den Titel hängt („Beschluss: ungeändert beschlossen").

        Within a day the hour decides, not which agenda was read first: a
        committee sits at 16:00 and the council at 18:00 the same evening."""
        from council import course  # noqa: PLC0415

        nrs = sorted({(v or "").strip() for v in vorlagen if (v or "").strip()})
        if not nrs:
            return {}
        ph = ",".join("?" * len(nrs))
        rows = [dict(r) for r in self._conn.execute(
            "SELECT a.template_number, a.item_number, a.title, s.ksinr, s.committee, s.session_date "
            "FROM council_agenda_items a JOIN council_sessions s ON s.ksinr = a.ksinr "
            f"WHERE a.template_number IN ({ph}) "
            "ORDER BY s.session_date, s.session_time, s.committee = 'Rat', a.id", nrs)]
        ksinrs = sorted({r["ksinr"] for r in rows})
        ergebnis: dict[tuple, str] = {}
        if ksinrs:
            ph2 = ",".join("?" * len(ksinrs))
            for d in self._conn.execute(
                    f"SELECT ksinr, item_number, outcome FROM council_decisions "
                    f"WHERE ksinr IN ({ph2}) AND kind = 'decision' AND outcome IS NOT NULL", ksinrs):
                for t in (d["item_number"] or "").split("/"):
                    ergebnis.setdefault((d["ksinr"], re.sub(r"^\D+", "", t).strip()), d["outcome"])
        out: dict[str, list[dict]] = {}
        gesehen: set[tuple] = set()
        for r in rows:
            schl = (r["template_number"], r["ksinr"])
            if schl in gesehen:
                continue
            gesehen.add(schl)
            nr = re.sub(r"^\D+", "", r["item_number"] or "").strip()
            out.setdefault(r["template_number"], []).append({
                "ksinr": r["ksinr"], "committee": r["committee"], "session_date": r["session_date"],
                "item_number": r["item_number"],
                "outcome": ergebnis.get((r["ksinr"], nr)) or course.outcome_from_title(r["title"]),
            })
        return out

    def _spaeter_wieder(self, committee: str, datum: str, punkte: list[dict]) -> dict[str, dict]:
        """Für vertagte Punkte: die nächste spätere Tagesordnung DESSELBEN
        Gremiums, auf der sie wieder stehen — zugeordnet wie beim gelben Punkt
        (Vorlage, sonst wörtlich gleicher datierter Titel)."""
        from council import course  # noqa: PLC0415

        if not punkte:
            return {}
        rows = [dict(r) for r in self._conn.execute(
            "SELECT a.item_number, a.title, a.template_number, s.ksinr, s.session_date "
            "FROM council_agenda_items a JOIN council_sessions s ON s.ksinr = a.ksinr "
            "WHERE s.committee = ? AND s.session_date > ? ORDER BY s.session_date, a.id",
            (committee, datum))]
        out: dict[str, dict] = {}
        for p in punkte:
            tn = (p["template_number"] or "").strip()
            titel = course.strip_result(p["title"])
            for r in rows:
                treffer = ((r["template_number"] or "").strip() == tn) if tn else (
                    bool(course.DATED_RE.search(titel)) and course.strip_result(r["title"]) == titel)
                if treffer:
                    out[p["item_number"]] = {"ksinr": r["ksinr"], "session_date": r["session_date"],
                                             "item_number": r["item_number"]}
                    break
        return out

    def _naechste_sitzung_des_gremiums(self, committee: str, datum: str) -> dict | None:
        """Die nächste Sitzung desselben Gremiums nach ``datum`` — „Wie es
        weitergeht". Ob ihre Tagesordnung schon steht, sagt ``has_agenda``."""
        r = self._conn.execute(
            "SELECT s.ksinr, s.session_date, s.session_time, s.location, "
            "       (SELECT COUNT(*) FROM council_agenda_items a WHERE a.ksinr = s.ksinr) AS n "
            "FROM council_sessions s WHERE s.committee = ? AND s.session_date > ? "
            "ORDER BY s.session_date, COALESCE(NULLIF(s.session_time, ''), '99:99') LIMIT 1",
            (committee, datum)).fetchone()
        if not r:
            return None
        return {"ksinr": r["ksinr"], "session_date": r["session_date"],
                "session_time": (r["session_time"] or "").strip() or None,
                "location": (r["location"] or "").strip() or None, "has_agenda": bool(r["n"])}

    def _fruehere_vertagungen(self, committee: str, datum: str,
                              punkte: list[dict]) -> tuple[list[dict], set[tuple]]:
        """Frühere Zeilen desselben Gremiums, die zu ``punkte`` passen könnten
        (gleiche Vorlage oder gleicher Titelanfang), und die vertagten
        Beschlüsse dieser Sitzungen, ohne reine Verweisungen — das Futter für
        ``course.postponed_counts``."""
        from council import course  # noqa: PLC0415

        vorlagen = sorted({(r["template_number"] or "").strip() for r in punkte
                           if (r["template_number"] or "").strip()})
        titel = sorted({course.strip_result(r["title"]) for r in punkte
                        if not (r["template_number"] or "").strip()
                        and course.DATED_RE.search(r["title"] or "")})
        bedingungen, werte = [], []
        if vorlagen:
            bedingungen.append(f"a.template_number IN ({','.join('?' * len(vorlagen))})")
            werte += vorlagen
        for t in titel:
            bedingungen.append("substr(a.title, 1, ?) = ?")
            werte += [len(t), t]
        if not bedingungen:
            return [], set()
        frueher = [dict(r) for r in self._conn.execute(
            "SELECT a.ksinr, a.item_number, a.title, a.template_number "
            "FROM council_agenda_items a JOIN council_sessions s ON s.ksinr = a.ksinr "
            f"WHERE s.committee = ? AND s.session_date < ? AND ({' OR '.join(bedingungen)})",
            [committee, datum, *werte])]
        ksinrs = sorted({r["ksinr"] for r in frueher})
        vertagt: set[tuple] = set()
        if ksinrs:
            ph = ",".join("?" * len(ksinrs))
            for d in self._conn.execute(
                    f"SELECT ksinr, item_number, raw_result, official_text FROM council_decisions "
                    f"WHERE ksinr IN ({ph}) AND kind = 'decision' AND outcome = 'postponed'", ksinrs):
                if course.only_referred(d["raw_result"], d["official_text"]):
                    continue
                for n in (d["item_number"] or "").split("/"):
                    vertagt.add((d["ksinr"], re.sub(r"^\D+", "", n).strip()))
        return frueher, vertagt

    def sitzungen_am_monatstag(self, monat_tag: str, limit: int = 8) -> list[dict]:
        """Sitzungen an einem Monatstag (``"-06-17"``) über alle Jahre, neueste
        zuerst — löst Fragen mit Datum ohne Jahr („am 17.06.") auf
        (Sitzungs-Fragetyp der KI-Frage, ``qa.finde_sitzungen``)."""
        return [dict(r) for r in self._conn.execute(
            "SELECT * FROM council_sessions WHERE session_date LIKE ? "
            "ORDER BY session_date DESC LIMIT ?", (f"%{monat_tag}", int(limit)))]

    def decision_ids_der_sitzung(self, ksinr: int) -> list[int]:
        """Beschluss-ids einer Sitzung in Tagesordnungs-Reihenfolge, ohne
        Subvotes (die hängen als Kontext am Hauptbeschluss). Sitzungs-Fragetyp
        der KI-Frage: die Sitzung kommt damit VOLLSTÄNDIG in den Kontext."""
        return [r[0] for r in self._conn.execute(
            "SELECT id FROM council_decisions WHERE ksinr = ? AND kind = 'decision' "
            "ORDER BY position", (int(ksinr),))]

    @staticmethod
    def _natural_item_key(item_number: str | None) -> tuple:
        """Sortierschlüssel wie ``localeCompare(…, "de", {numeric: true})``:
        Ziffernfolgen zählen als Zahl, „4" vor „6.1", „15.9" vor „15.10".

        Bewusst NICHT ``_top_sortierung``: Die kennt nur „Ö 5"-Formen, die
        Beschluss-Nummern tragen auch „10.2/10.3". Der Wechsel bei
        ``re.split`` hält Text und Zahl immer an derselben Stelle, Tupel
        vergleichen deshalb nie ``str`` mit ``int``.
        """
        teile = re.split(r"(\d+)", item_number or "")
        return tuple(int(t) if i % 2 else t for i, t in enumerate(teile))

    def decision_neighbors(self, ksinr: int, decision_id: int) -> dict | None:
        """Vorheriger und nächster Beschluss derselben Sitzung — für die
        Leiste „TOP 6.1 · 3 von 32 Beschlüssen · TOP 6.3" auf der
        Beschluss-Seite.

        Bis 11/2026 rechnete das Web sie selbst aus und lud dafür die GANZE
        Sitzung nach (69 KB, eine eigene Wasserfall-Stufe), von der es drei
        Spalten brauchte. Reihenfolge wie dort: nach TOP-Nummer, nicht nach
        Protokoll-Position (die stellt „4" hinter „7.1"); gleiche Nummern
        behalten die Protokoll-Reihenfolge. Subvotes zählen nicht mit — für
        sie gibt es ``None``, wie für eine unbekannte id.
        """
        rows = [dict(r) for r in self._conn.execute(
            "SELECT id, item_number, title FROM council_decisions "
            "WHERE ksinr = ? AND kind = 'decision' ORDER BY position", (int(ksinr),)).fetchall()]
        rows.sort(key=lambda r: self._natural_item_key(r["item_number"]))
        pos = next((i for i, r in enumerate(rows) if r["id"] == decision_id), None)
        if pos is None:
            return None
        return {
            "position": pos + 1,
            "total": len(rows),
            "prev": rows[pos - 1] if pos > 0 else None,
            "next": rows[pos + 1] if pos + 1 < len(rows) else None,
        }

    def rules_of_procedure_decisions(self, after: str) -> list[dict]:
        """Ratsbeschlüsse NACH ``after``, deren Titel eine Geschäftsordnung
        nennt — grob, neueste zuerst. Fein entscheidet
        ``council.rules_of_procedure.ADOPTION_TITLE``: Hier stehen auch die
        „Geschäftsordnungsanträge auf Vertagung", die keine neue Fassung sind.
        Gebraucht, um zu merken, dass die gespeicherte Fassung überholt ist."""
        return [dict(r) for r in self._conn.execute(
            """SELECT d.id, d.title, d.outcome, cs.session_date
               FROM council_decisions d JOIN council_sessions cs ON cs.ksinr = d.ksinr
               WHERE cs.committee = 'Rat' AND cs.session_date > ?
                 AND d.title LIKE '%Geschäftsordnung%'
               ORDER BY cs.session_date DESC, d.id DESC""", (after,))]

    def known_session_ids(self, ksinrs: list[int]) -> set[int]:
        """Welche dieser Sitzungs-IDs kennen wir schon? Für den Nachlauf im
        Watcher, der den Kalender rückwärts liest: Von den Sitzungen der letzten
        Monate ist fast alles längst da, und jede einzelne Seite noch einmal zu
        holen wären Dutzende Abrufe je Lauf für nichts."""
        if not ksinrs:
            return set()
        platz = ",".join("?" * len(ksinrs))
        return {r[0] for r in self._conn.execute(
            f"SELECT ksinr FROM council_sessions WHERE ksinr IN ({platz})",
            [int(k) for k in ksinrs])}

    # ---- Vergangene Sitzungen neu lesen (council/session_refresh.py) ----

    def sessions_read_longest_ago(self, before: str, limit: int, read_before: str | None = None) -> list[int]:
        """Past sessions, the ones read longest ago first."""
        return [r[0] for r in self._conn.execute(
            "SELECT ksinr FROM council_sessions WHERE session_date < ? AND fetched_at < ? "
            "ORDER BY fetched_at, ksinr LIMIT ?", (before, read_before or "9999", int(limit)))]

    def mark_session_read(self, ksinr: int) -> None:
        with self._conn:
            self._conn.execute("UPDATE council_sessions SET fetched_at = ? WHERE ksinr = ?",
                               (datetime.utcnow().isoformat(timespec="seconds"), ksinr))

    def agenda_size(self, ksinr: int) -> dict[str, int]:
        """How many items and item documents are stored for this session."""
        def count(table: str) -> int:
            return self._conn.execute(f"SELECT COUNT(*) FROM {table} WHERE ksinr = ?", (ksinr,)).fetchone()[0]
        return {"items": count("council_agenda_items"), "documents": count("council_agenda_attachments")}

    def items_and_decisions(self, ksinr: int) -> tuple[list[dict], list[dict]]:
        """The agenda and the main decisions of a session, for
        ``agenda_results.missing_decisions``."""
        items = self._conn.execute(
            "SELECT item_number, title, template_number, kvonr, is_public FROM council_agenda_items "
            "WHERE ksinr = ? ORDER BY id", (ksinr,))
        decisions = self._conn.execute(
            "SELECT item_number, title, kvonr FROM council_decisions "
            "WHERE ksinr = ? AND COALESCE(kind, 'decision') = 'decision' ORDER BY position", (ksinr,))
        return [dict(r) for r in items], [dict(r) for r in decisions]

    def refresh_official_text_exact(self, ksinr: int) -> None:
        """Note for every decision of a session whether its text stands in the
        minutes word for word (``council.decision_text``)."""
        from council.decision_text import verbatim_check

        minutes = self.protocol_raw_text(ksinr)
        if not minutes:
            return
        check = verbatim_check(minutes)
        rows = self._conn.execute(
            "SELECT id, official_text FROM council_decisions WHERE ksinr = ? AND official_text IS NOT NULL",
            (ksinr,)).fetchall()
        with self._conn:
            self._conn.executemany("UPDATE council_decisions SET official_text_exact = ? WHERE id = ?",
                                   [(int(check(r["official_text"])), r["id"]) for r in rows])

    def add_missing_decisions(self, ksinr: int, found: list[dict]) -> int:
        """Add decisions the reading of the minutes left out, each at its place
        in the agenda. What is stored stays as it is, only ``position`` moves."""
        if not found:
            return 0
        from council.agenda_results import number_order
        with self._conn:
            stored = [dict(r) for r in self._conn.execute(
                "SELECT id, kind, item_number FROM council_decisions WHERE ksinr = ? ORDER BY position, id", (ksinr,))]
            order: list[dict] = list(stored)
            for new in sorted(found, key=lambda d: number_order(d.get("item_number"))):
                here = number_order(new.get("item_number"))
                place = next((n for n, d in enumerate(order)
                              if d.get("kind") != "subvote" and number_order(d.get("item_number")) > here), len(order))
                order.insert(place, new)
            for position, d in enumerate(order):
                if "id" in d:
                    self._conn.execute("UPDATE council_decisions SET position = ? WHERE id = ?", (position, d["id"]))
                else:
                    self._insert_decision(ksinr, position, "decision", None, d["item_number"], d["title"],
                                          d.get("official_text"), d["outcome"], d["vote"], d["no_votes"],
                                          d["abstentions"], d.get("factions"),
                                          d["template_number"], d["kvonr"], d["raw_result"])
        return len(found)

    def get_session(self, ksinr: int) -> dict | None:
        row = self._conn.execute(
            """SELECT cs.ksinr, cs.committee, cs.session_date, cs.session_time, cs.location,
                      COUNT(ci.id) AS n_items
               FROM council_sessions cs
               LEFT JOIN council_agenda_items ci ON ci.ksinr = cs.ksinr
               WHERE cs.ksinr = ?
               GROUP BY cs.ksinr""",
            (ksinr,),
        ).fetchone()
        return self._with_item_counts([dict(row)])[0] if row else None

    @staticmethod
    def _session_where(query: str, committee: str, date_from: str, date_to: str) -> tuple[str, list]:
        """Filter der Sitzungssuche — eine Quelle für Liste UND Zählung. Liefen
        die auseinander, zeigte die Blätterleiste eine andere Menge an, als die
        Seiten hergeben (Muster wie _decision_where)."""
        filters: list[str] = []
        params: list = []
        if query:
            filters.append(
                """(cs.committee LIKE ? OR cs.ksinr IN (
                       SELECT ksinr FROM council_agenda_items
                       WHERE title LIKE ? OR template_number LIKE ?))"""
            )
            like = f"%{query}%"
            params += [like, like, like]
        if committee:
            filters.append("cs.committee = ?")
            params.append(committee)
        if date_from:
            filters.append("cs.session_date >= ?")
            params.append(date_from)
        if date_to:
            filters.append("cs.session_date <= ?")
            params.append(date_to)
        return ("WHERE " + " AND ".join(filters)) if filters else "", params

    def count_sessions(self, query: str = "", committee: str = "",
                       date_from: str = "", date_to: str = "") -> int:
        where, params = self._session_where(query, committee, date_from, date_to)
        # Ohne den Agenda-Join: der GROUP BY der Liste faltet ihn ohnehin wieder
        # auf eine Zeile je Sitzung zusammen.
        return self._conn.execute(
            f"SELECT COUNT(*) FROM council_sessions cs {where}", params
        ).fetchone()[0]

    def search_sessions(
        self,
        query: str = "",
        committee: str = "",
        date_from: str = "",
        date_to: str = "",
        limit: int = 50,
        offset: int = 0,
    ) -> list[dict]:
        """Search sessions by committee name or agenda item text. Empty query lists by date."""
        where, params = self._session_where(query, committee, date_from, date_to)
        params = [*params, limit, offset]
        rows = self._conn.execute(
            f"""SELECT cs.ksinr, cs.committee, cs.session_date, cs.session_time, cs.location,
                       COUNT(ci.id) AS n_items
                FROM council_sessions cs
                LEFT JOIN council_agenda_items ci ON ci.ksinr = cs.ksinr
                {where}
                GROUP BY cs.ksinr
                ORDER BY cs.session_date DESC
                LIMIT ? OFFSET ?""",
            params,
        ).fetchall()
        sessions = self._with_item_counts([dict(r) for r in rows])
        # When searching by text, attach the agenda items that match the query so
        # the UI can show them inline (and highlight them) without a second fetch.
        if query and sessions:
            ksinrs = [s["ksinr"] for s in sessions]
            placeholders = ",".join("?" * len(ksinrs))
            like = f"%{query}%"
            matched = self._conn.execute(
                f"""SELECT ksinr, item_number, title, template_number, kvonr, is_public
                    FROM council_agenda_items
                    WHERE ksinr IN ({placeholders}) AND (title LIKE ? OR template_number LIKE ?)
                    ORDER BY ksinr, id""",
                [*ksinrs, like, like],
            ).fetchall()
            by_ksinr: dict[int, list[dict]] = {}
            for r in matched:
                d = dict(r)
                by_ksinr.setdefault(d.pop("ksinr"), []).append(d)
            for s in sessions:
                s["matched_items"] = by_ksinr.get(s["ksinr"], [])
        return sessions

    def top_anlagen(self, ksinr: int) -> list[dict]:
        """Die Anlagen, die direkt an den Tagesordnungspunkten einer Sitzung
        hängen — Dringlichkeits- und Änderungsanträge, Konzepte zu
        Fraktionsanträgen, Einwohnerfragen. Viele haben KEINE Vorlage und sind
        nur so zu erreichen. ``raw_text``: ``None`` = nie geladen, ``""`` =
        geladen, aber ohne Textebene."""
        return [dict(r) for r in self._conn.execute(
            "SELECT item_number, label, url, raw_text FROM council_agenda_attachments "
            "WHERE ksinr = ? ORDER BY id", (ksinr,))]

    def top_anlage_zu_dokument(self, document_id: int) -> dict | None:
        """Eine TOP-Anlage über die Dokumentnummer des Ratsinformationssystems
        (``getfile?id=…``) — dieselbe Nummer wie ``council_attachments
        .document_id``, sodass ein Agent beide über EINE Kennung anspricht."""
        muster = re.compile(rf"[?&]id={int(document_id)}(?:&|$)")
        for r in self._conn.execute(
                "SELECT ksinr, item_number, label, url, raw_text FROM council_agenda_attachments "
                "WHERE url LIKE ? ORDER BY id DESC", (f"%id={int(document_id)}%",)):
            if muster.search(r["url"] or ""):
                return dict(r)
        return None

    def has_protocol(self, ksinr: int) -> bool:
        row = self._conn.execute(
            "SELECT 1 FROM council_protocols WHERE ksinr = ? AND status = 'ok'", (ksinr,)
        ).fetchone()
        return row is not None

    def sitzungszahl_je_gremium(self, date_from: str) -> dict[str, int]:
        """Sitzungen je Gremium ab ``date_from`` — die Menge, die ein Abo kostet.

        Ein Abo schickt je Sitzung eine Tagesordnungs-Meldung. Wer abonniert,
        soll das vorher wissen können: Am 08.09.2026 hatten vier Konten binnen
        fünfzehn Sekunden ALLE sechzehn Ausschüsse abonniert — ein Klick, kein
        Abwägen. Zwei davon bekamen daraufhin rund zwanzig Mails und waren nie
        wieder da.

        Gezählt werden vergangene Sitzungen, nicht geplante: Sie sind das
        einzige, was wirklich stattgefunden hat, und damit die ehrlichere
        Vorhersage. Eine Abfrage mit ``GROUP BY`` für alle Gremien; Gremien
        ohne Sitzung fehlen im dict (der Aufrufer setzt 0).
        """
        rows = self._conn.execute(
            "SELECT committee, COUNT(*) n FROM council_sessions "
            "WHERE session_date >= ? AND session_date <= date('now') "
            "GROUP BY committee",
            (date_from,),
        ).fetchall()
        return {r[0]: r[1] for r in rows if r[0]}

    def beschlusszahl_je_gremium(self, date_from: str) -> dict[str, int]:
        """Beschlüsse je Gremium ab ``date_from`` (ISO-Datum) — für die
        Ausschuss-Abos, die je Gremium „x Beschlüsse in diesem Jahr" zeigen.

        Gezählt wird nur ``kind = 'decision'``: Änderungsanträge
        (``kind = 'subvote'``) sind keine eigenen Beschlüsse, sondern hängen
        als Kontext am Ursprungsbeschluss (Design 23a) — genau so zählt auch
        ``count_decisions`` in seiner Standardform (``include_subvotes=False``).
        Zählte man sie mit, stünde neben dem Gremium eine höhere Zahl, als die
        verlinkte Beschlussliste hergibt.

        Bewusst EINE Abfrage mit ``GROUP BY`` statt eines ``count_decisions``
        je Gremium: Die Seite lädt die Liste bei jedem Aufruf, und es sind rund
        15 Gremien. Gremien ohne Beschluss fehlen im dict (der Aufrufer setzt 0).
        """
        rows = self._conn.execute(
            """SELECT cs.committee AS committee, COUNT(*) AS n
               FROM council_decisions d
               JOIN council_sessions cs ON cs.ksinr = d.ksinr
               WHERE d.kind = 'decision' AND cs.session_date >= ?
               GROUP BY cs.committee""",
            (date_from,),
        ).fetchall()
        return {r["committee"]: r["n"] for r in rows}

    def _wiederkehr(self) -> dict[str, int]:
        """Wie oft stand dieselbe Formulierung schon auf einer Tagesordnung?

        Das Signal, das jedem Modell fehlt: „Annahme von Zuwendungen durch den
        Rat" kam 101× vor, die Haushaltssatzung 3× (einmal im Jahr). Ohne den
        Zähler hält ein Sprachmodell den Zuwendungs-Punkt für eine
        Geldentscheidung — er ist aber Verwaltungsalltag (Tim, 15.08.).
        """
        if getattr(self, "_wiederkehr_cache", None) is None:
            zaehler: dict[str, int] = {}
            for (title,) in self._conn.execute(
                    "SELECT title FROM council_agenda_items "
                    "WHERE is_public = 1 AND title IS NOT NULL"):
                key = self._wiederkehr_schluessel(title)
                if key:
                    zaehler[key] = zaehler.get(key, 0) + 1
            self._wiederkehr_cache = zaehler
        return self._wiederkehr_cache

    @classmethod
    def _wiederkehr_schluessel(cls, title: str | None) -> str:
        roh = cls._WIEDERKEHR_UNWICHTIG.sub(" ", (title or "").lower())
        roh = re.sub(r"\d+", "#", roh)
        return " ".join(re.sub(r"[^a-zäöüß# ]+", " ", roh).split())

    def agenda_items_needing_impact(self, limit: int | None = None,
                                    tage_voraus: int = 21,
                                    ksinr: int | None = None) -> list[dict]:
        """Öffentliche Tagesordnungspunkte kommender Sitzungen ohne Tragweite.

        Nur nach vorn: Die Wochen-Karte schaut voraus, und für vergangene
        Sitzungen gibt es später den Beschluss samt eigener Bewertung. Der
        Auszug kommt aus der Kurzfassung, ersatzweise aus dem Vorlagentext —
        beides liegt vor der Sitzung vor.

        Mit ``ksinr`` genau EINE Sitzung, dann ohne Zeitfenster — dieselbe
        Ausnahme wie bei ``agenda_items_needing_social_text`` und aus demselben
        Grund: Die Tagesordnungs-Mail hebt die wichtigsten Punkte hervor und
        braucht deren Bewertung, sobald die Tagesordnung erscheint. Der
        Tranchen-Lauf am Ende von ``check_committees`` käme dafür zu spät (er
        steht hinter der Meldeschleife), und eine Tagesordnung kann auch mehr
        als drei Wochen vor dem Termin veröffentlicht werden.
        """
        from datetime import date, timedelta

        heute = date.today().isoformat()
        bis = (date.today() + timedelta(days=tage_voraus)).isoformat()
        if ksinr is not None:
            heute, bis = "0000-00-00", "9999-99-99"
        sql = """SELECT a.ksinr, a.item_number, a.title, a.template_number, a.kvonr,
                        s.summary, cs.committee, cs.session_date,
                        v.proposed_decision, v.financial_impact, v.office, v.kind,
                        (SELECT COUNT(*) FROM council_deliberations b WHERE b.kvonr = a.kvonr)
                            AS stationen,
                        -- Großzügig: Die ersten ~300 Zeichen sind Briefkopf,
                        -- den `impact.vorlagen_kern` abschneidet. Bei 1200
                        -- blieb danach zu wenig Inhalt übrig.
                        -- Dringlichkeitsanträge haben keine Vorlage; ihr Text
                        -- steht am Zeilen-Dokument. Ohne dieses COALESCE
                        -- bewertete das Modell den Dateinamen — der
                        -- PAK-Antrag vom 31.08.26 kam so auf 55 und verpasste
                        -- die Karte, obwohl im PDF eine Schadstoffbelastung
                        -- eines Gewässers und Sofortmaßnahmen standen.
                        COALESCE(substr(v.raw_text, 1, 2500),
                                 (SELECT substr(an.raw_text, 1, 2500)
                                    FROM council_agenda_attachments an
                                   WHERE an.ksinr = a.ksinr
                                     AND an.item_number = a.item_number
                                     AND an.raw_text IS NOT NULL
                                   LIMIT 1)) AS sachverhalt
                 FROM council_agenda_items a
                 JOIN council_sessions cs ON cs.ksinr = a.ksinr
                 LEFT JOIN agenda_item_summaries s
                        ON s.ksinr = a.ksinr AND s.item_number = a.item_number
                 LEFT JOIN council_templates v ON v.kvonr = a.kvonr
                 LEFT JOIN agenda_item_impact i
                        ON i.ksinr = a.ksinr AND i.item_number = a.item_number
                 WHERE a.is_public = 1 AND i.impact IS NULL
                   AND cs.session_date >= ? AND cs.session_date <= ?
                   AND a.title IS NOT NULL AND length(a.title) >= 8"""
        args: tuple = (heute, bis)
        if ksinr is not None:
            sql += " AND a.ksinr = ?"
            args += (ksinr,)
        sql += " ORDER BY cs.session_date, a.id"
        if limit is not None:
            # Großzügig holen und ERST danach kürzen: Die Formalien fliegen in
            # Python raus, und von 20 Zeilen sind gut die Hälfte „Genehmigung
            # der Tagesordnung" — ein SQL-LIMIT lieferte sonst eine halb leere
            # Tranche.
            sql += " LIMIT ?"
            args += (limit * 3,)
        roh = [dict(r) for r in self._conn.execute(sql, args).fetchall()]
        # Formalien kosten nur Geld — dieselbe Regel wie in der Wochen-Karte.
        echte = [r for r in roh if not self._FORMALIE_RE.search(r["title"] or "")]
        zaehler = self._wiederkehr()
        for r in echte:
            r["wiederkehr"] = zaehler.get(self._wiederkehr_schluessel(r["title"]), 1)
            r["applicants"], _ = self._titel_zerlegen(r["title"] or "")
            series = [dict(b) for b in self._conn.execute(
                "SELECT date, result FROM council_deliberations WHERE kvonr = ? ORDER BY date",
                (r["kvonr"] or 0,))]
            heutige = next((b for b in series if b["date"] == r["session_date"]), None)
            r["behandlung"] = (heutige or {}).get("result")
        return echte[:limit] if limit is not None else echte

    def save_agenda_impact(self, ksinr: int, item_number: str,
                           score: int, reason: str | None) -> None:
        from datetime import datetime

        with self._conn:
            self._conn.execute(
                "INSERT OR REPLACE INTO agenda_item_impact "
                "(ksinr, item_number, impact, reason, created_at) VALUES (?, ?, ?, ?, ?)",
                (ksinr, item_number, max(0, min(100, int(score))), reason,
                 datetime.now(UTC).isoformat(timespec="seconds")),
            )

    def session_dates_fuer(self, decision_ids: list[int]) -> dict[int, str]:
        """id → session_date (ISO) — für den Recency-Bonus im Ranking."""
        if not decision_ids:
            return {}
        ph = ",".join("?" * len(decision_ids))
        rows = self._conn.execute(
            f"SELECT d.id, cs.session_date FROM council_decisions d "
            f"JOIN council_sessions cs ON cs.ksinr = d.ksinr WHERE d.id IN ({ph})",
            decision_ids).fetchall()
        return {r["id"]: r["session_date"] for r in rows if r["session_date"]}

    def committee_names(self) -> set[str]:
        """Lower-cased committee names — used to keep bodies out of the topic graph."""
        return {(r[0] or "").strip().lower()
                for r in self._conn.execute("SELECT name FROM committees") if r[0]}

    def aktuelle_vorlagen_ohne_beschluss(self, *, days_back: int = 75,
                                         days_ahead: int = 120) -> list[dict]:
        """Öffentliche Vorlagen aktueller und kommender Sitzungen, zu denen
        noch kein ausgewerteter Beschluss für diese Station vorliegt — die
        „Zwischenzone“ zwischen Tagesordnung und Protokoll (gemessen ~1–2
        Monate Verzug).

        Liefert je Vorlage eine Station (neueste Sitzung zuerst), samt
        ``template_number``, ``kvonr``, ``title``, ``committee``,
        ``session_date``, ``ksinr``, ``item_number`` und ``kind``. Volltexte
        lädt der Aufrufer anschließend gezielt per ``vorlage_texts_for``."""
        rows = self._conn.execute(
            """SELECT a.template_number,
                      COALESCE(v.kvonr, a.kvonr) AS kvonr,
                      COALESCE(NULLIF(trim(v.title), ''), a.title) AS title,
                      cs.committee, cs.session_date, cs.ksinr,
                      a.item_number, v.kind
               FROM council_agenda_items a
               JOIN council_sessions cs ON cs.ksinr = a.ksinr
               JOIN council_templates v ON v.template_number = a.template_number
               WHERE a.is_public = 1
                 AND v.status = 'ok'
                 AND trim(COALESCE(v.raw_text, '')) != ''
                 AND cs.session_date >= date('now', ?)
                 AND cs.session_date <= date('now', ?)
                 AND NOT EXISTS (
                     SELECT 1 FROM council_decisions d
                     JOIN council_sessions cs2 ON cs2.ksinr = d.ksinr
                     WHERE d.kind = 'decision'
                       AND d.template_number = a.template_number
                       AND cs2.session_date >= cs.session_date
                 )
               ORDER BY cs.session_date DESC, a.id""",
            (f"-{int(days_back)} days", f"+{int(days_ahead)} days"),
        ).fetchall()
        out: list[dict] = []
        gesehen: set[str] = set()
        for r in rows:
            nr = (r["template_number"] or "").strip()
            if not nr or nr in gesehen:
                continue
            gesehen.add(nr)
            out.append(dict(r))
        return out

    def juengste_sitzungen_mit_beschluessen(self, limit: int = 2,
                                            mindest_tops: int = 1) -> list[dict]:
        """Die jüngsten vergangenen Sitzungen, zu denen Beschlüsse extrahiert
        sind — Futter für frische KI-Beispielfragen (5a/I-07). ``top_titel``
        nennt den wichtigsten Beschluss der Sitzung, damit ein Vorschlag
        konkret nach dem Inhalt fragen kann statt nur nach dem Datum.

        ``mindest_tops`` hält dünne Sitzungen heraus, und das ist keine
        Kosmetik: Eine Sitzung mit einem einzigen Punkt hat als „wichtigsten
        Beschluss" zwangsläufig den, der da ist — und das ist typischerweise
        Verfahrenskram. Am 10.09.2026 stand deshalb „Was wurde zu ‚Beratung
        von nichtöffentlichen Tagesordnungspunkten im …' entschieden?" als
        Beispielfrage auf der leeren Seite. Kein Titel-Putz repariert das; die
        Zeile ist untruncated genauso wertlos. Die Auswahl muss stimmen.
        """
        rows = self._conn.execute(
            """SELECT cs.ksinr, cs.committee, cs.session_date, COUNT(*) AS n,
                      (SELECT d2.title FROM council_decisions d2
                       WHERE d2.ksinr = cs.ksinr AND d2.kind = 'decision'
                         AND d2.title IS NOT NULL
                       ORDER BY COALESCE(d2.importance, 0) DESC, d2.id LIMIT 1) AS top_titel
               FROM council_decisions d
               JOIN council_sessions cs ON cs.ksinr = d.ksinr
               WHERE d.kind = 'decision'
               GROUP BY d.ksinr HAVING COUNT(*) >= ?
               ORDER BY cs.session_date DESC LIMIT ?""",
            (max(1, int(mindest_tops)), int(limit)),
        ).fetchall()
        aus = [dict(r) for r in rows]
        # Die nächstwichtigen Titel dazu: Ist der wichtigste zu lang für einen
        # Vorschlag, nimmt der Vorschlag den nächsten (qa.erster_gegenstand).
        for z in aus:
            z["top_titel_kandidaten"] = [r[0] for r in self._conn.execute(
                """SELECT title FROM council_decisions
                   WHERE ksinr = ? AND kind = 'decision' AND title IS NOT NULL
                   ORDER BY COALESCE(importance, 0) DESC, id LIMIT 6""",
                (z.pop("ksinr"),)).fetchall()]
        return aus
