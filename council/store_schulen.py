"""Schulstatistik: Speichern der Zeilen aus ``council/schulstatistik.py``.

Gelesen wird in ``council/geld/schools.py`` (die Facette der KI-Frage); hier
steht nur das Schreiben und, was der Bestandsschutz des Ingest-Skripts zum
Zählen braucht. Übergeben wird ausschließlich, was seine Proben bestanden hat —
diese Methoden prüfen nichts nach.

Je Aufruf **eine** Herkunft: eine Tabelle einer Ausgabe ist ein eigenes
Dokument mit eigener Adresse, und wer im Beleg nachschlägt, soll das Heft
finden, in dem seine Zahl wirklich steht.
"""
from __future__ import annotations

import sqlite3
from datetime import UTC, datetime

from council import schulstatistik as ss
from council.store_basis import StoreBasis
from kern.dbfehler import tabelle_fehlt


class SchulenMixin(StoreBasis):
    """Mixin für ``CouncilStore``."""

    @staticmethod
    def _jetzt() -> str:
        return datetime.now(UTC).replace(tzinfo=None).isoformat(timespec="seconds")

    def save_school_stats(self, zeilen: list[dict], herkunft) -> int:
        """Schüler*innen und Klassen je Schule und Schuljahr.

        ``INSERT OR REPLACE`` je Schlüssel und **nicht** das Leeren der Tabelle:
        Der Lauf legt mehrere Ausgaben nacheinander ab, und ein ``DELETE`` vorab
        löschte genau die Schuljahre, die nur noch in einer älteren Ausgabe
        stehen — dafür gibt es das Archiv."""
        jetzt = self._jetzt()
        with self.transaktion():
            hid = self.merke_herkunft(herkunft, fetched_at=jetzt)
            self._conn.executemany(
                "INSERT OR REPLACE INTO council_school_stats "
                "(slug, year, name, form, pupils, classes, fulltime, parttime, "
                " table_no, herkunft_id, fetched_at) VALUES (?,?,?,?,?,?,?,?,?,?,?)",
                [(z["slug"], z["year"], z["name"], z["form"], z["pupils"],
                  z["classes"], z.get("fulltime"), z.get("parttime"),
                  z["tabelle"], hid, jetzt) for z in zeilen])
        return len(zeilen)

    def save_school_ganztag(self, zeilen: list[dict], herkunft) -> int:
        jetzt = self._jetzt()
        with self.transaktion():
            hid = self.merke_herkunft(herkunft, fetched_at=jetzt)
            self._conn.executemany(
                "INSERT OR REPLACE INTO council_school_ganztag "
                "(slug, year, pupils, ganztag_pupils, herkunft_id, fetched_at) "
                "VALUES (?,?,?,?,?,?)",
                [(z["slug"], z["year"], z["pupils"], z["ganztag"], hid, jetzt)
                 for z in zeilen])
        return len(zeilen)

    def save_school_forms(self, zeilen: list[dict], herkunft) -> int:
        jetzt = self._jetzt()
        with self.transaktion():
            hid = self.merke_herkunft(herkunft, fetched_at=jetzt)
            self._conn.executemany(
                "INSERT OR REPLACE INTO council_school_forms "
                "(form, year, pupils, classes, foreign_pupils, table_no, "
                " herkunft_id, fetched_at) VALUES (?,?,?,?,?,?,?,?)",
                [(z["form"], z["year"], z["pupils"], z["classes"], z.get("foreign"),
                  z["tabelle"], hid, jetzt) for z in zeilen])
        return len(zeilen)

    def save_school_locations(self, zeilen: list[dict], herkunft) -> int:
        """Die Standorte. Ersetzt den ganzen Bestand: Die Quelle ist ein
        Verzeichnis des heutigen Stands, kein Archiv — eine Schule, die dort
        nicht mehr steht, hat auch hier keinen Standort mehr."""
        jetzt = self._jetzt()
        with self.transaktion():
            hid = self.merke_herkunft(herkunft, fetched_at=jetzt)
            self._conn.execute("DELETE FROM council_school_locations")
            self._conn.executemany(
                "INSERT INTO council_school_locations "
                "(slug, site, address, lat, lon, info_url, herkunft_id, fetched_at) "
                "VALUES (?,?,?,?,?,?,?,?)",
                [(z["slug"], z["site"], z.get("address"), z["lat"], z["lon"],
                  z.get("info_url"), hid, jetzt) for z in zeilen])
        return len(zeilen)

    def school_stat_keys(self) -> set[tuple[str, int]]:
        """Welche (Schule, Schuljahr) im Bestand stehen — für den Bestandsschutz."""
        try:
            return {(r[0], r[1]) for r in self._conn.execute(
                "SELECT slug, year FROM council_school_stats")}
        except sqlite3.OperationalError as fehler:
            if not tabelle_fehlt(fehler):
                raise
            return set()

    def school_form_keys(self) -> set[tuple[str, int]]:
        try:
            return {(r[0], r[1]) for r in self._conn.execute(
                "SELECT form, year FROM council_school_forms")}
        except sqlite3.OperationalError as fehler:
            if not tabelle_fehlt(fehler):
                raise
            return set()

    def school_profile(self, entity_slug: str) -> dict | None:
        """Das Schulprofil zu einer Themen-Seite — ``None``, wenn das Thema keine
        Schule der Statistik meint (``schulstatistik.THEMEN``) oder noch nichts
        gelesen wurde. Für den Block „Schüler*innen und Klassen"."""
        slug = ss.THEMEN.get(entity_slug)
        if slug is None:
            return None
        try:
            reihe = [dict(r) for r in self._conn.execute(
                "SELECT year, pupils, classes, herkunft_id FROM council_school_stats "
                "WHERE slug = ? ORDER BY year", (slug,))]
            if not reihe:
                return None
            jetzt = reihe[-1]
            schule = ss.SCHULE[slug]
            ganztag = self._conn.execute(
                "SELECT ganztag_pupils FROM council_school_ganztag WHERE slug = ? AND year = ?",
                (slug, jetzt["year"])).fetchone()
            formreihe = [dict(r) for r in self._conn.execute(
                "SELECT year, pupils, classes FROM council_school_forms "
                "WHERE form = ? ORDER BY year", (schule.form,))]
            orte = [r[0] for r in self._conn.execute(
                "SELECT address FROM council_school_locations WHERE slug = ? "
                "AND address IS NOT NULL ORDER BY site", (slug,))]
        except sqlite3.OperationalError as fehler:
            if not tabelle_fehlt(fehler):
                raise
            return None
        return {
            "slug": slug, "name": schule.name,
            "form_label": ss.FORMEN[schule.form],
            "school_year": ss.schuljahr_text(jetzt["year"]),
            "pupils": jetzt["pupils"], "classes": jetzt["classes"],
            "ganztag": ganztag[0] if ganztag else None,
            "series": [{"year": r["year"], "pupils": r["pupils"], "classes": r["classes"]}
                       for r in reihe],
            # Die Reihe der Schulform nur, wo sie mehr als ein Schuljahr trägt.
            "form_plural": ss.FORMEN_PLURAL[schule.form],
            "form_series": formreihe if len(formreihe) > 1 else [],
            "addresses": orte,
            "source": self._beleg(jetzt["herkunft_id"]),
        }
