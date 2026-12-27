"""Grundakten: Rohdaten für den Aufbau, Schreiben und Abfragen.

Die Logik — was zu welcher Akte gehört — steht in ``council/matters.py``;
hier nur die Abfragen (``council/CLAUDE.md``: neue Abfragen gehören in ein
Store-Modul). Plan: ``docs/plan-akte.md``.
"""
from __future__ import annotations

import json
import re
import sqlite3

from council.store_basis import StoreBasis


class AktenMixin(StoreBasis):
    """Die Grundakten-Abfragen — nur zum Mitvererben."""

    # --- Rohdaten für den Aufbau ------------------------------------------

    def matter_templates(self) -> list[tuple]:
        """(kvonr, template_number, title, raw_text) je Vorlage."""
        return [tuple(r) for r in self._conn.execute(
            "SELECT kvonr, template_number, title, raw_text FROM council_templates")]

    def matter_decisions(self) -> list[tuple]:
        """(id, ksinr, item_number, title, template_number, kind, parent_item,
        session_date) je Beschluss, älteste zuerst."""
        return [tuple(r) for r in self._conn.execute(
            "SELECT d.id, d.ksinr, d.item_number, d.title, d.template_number, d.kind, "
            "d.parent_item, s.session_date FROM council_decisions d "
            "JOIN council_sessions s ON s.ksinr = d.ksinr ORDER BY s.session_date, d.id")]

    def matter_deliberations(self) -> list[tuple]:
        """(id, kvonr, date) je Station der Beratungsfolge."""
        return [tuple(r) for r in self._conn.execute(
            "SELECT id, kvonr, date FROM council_deliberations")]

    def matter_agenda_items(self) -> list[tuple]:
        """(id, ksinr, item_number, title, template_number, kvonr, session_date)."""
        return [tuple(r) for r in self._conn.execute(
            "SELECT a.id, a.ksinr, a.item_number, a.title, a.template_number, a.kvonr, "
            "s.session_date FROM council_agenda_items a "
            "JOIN council_sessions s ON s.ksinr = a.ksinr")]

    # --- Schreiben ---------------------------------------------------------

    def replace_matters(self, meta: list[tuple], items: list[tuple],
                        edges: list[tuple], built_at: str) -> dict[str, int]:
        """Grundakten vollständig ersetzen, in EINER Transaktion.

        ``meta``: (key, kind, title, first_date, last_date);
        ``items``: (item_type, item_id, key, source);
        ``edges``: (key_a, key_b, source). Bestehende Schlüssel behalten ihre
        id; Akten ohne Inhalt werden geräumt. Gibt key → id zurück.
        """
        with self._conn:
            self._conn.executemany(
                "INSERT OR IGNORE INTO council_matters (key, kind, built_at) VALUES (?, ?, ?)",
                [(m[0], m[1], built_at) for m in meta])
            self._conn.executemany(
                "UPDATE council_matters SET kind = ?, title = ?, first_date = ?, last_date = ?, "
                "built_at = ? WHERE key = ?",
                [(kind, titel, von, bis, built_at, k) for k, kind, titel, von, bis in meta])
            ids: dict[str, int] = {
                k: i for k, i in self._conn.execute("SELECT key, id FROM council_matters")}
            self._conn.execute("DELETE FROM council_matter_items")
            self._conn.executemany(
                "INSERT INTO council_matter_items (item_type, item_id, matter_id, source) "
                "VALUES (?, ?, ?, ?)",
                [(art, iid, ids[k], quelle) for art, iid, k, quelle in items])
            self._conn.execute("DELETE FROM council_matter_edges")
            self._conn.executemany(
                "INSERT OR IGNORE INTO council_matter_edges (matter_a, matter_b, source) "
                "VALUES (?, ?, ?)",
                [(ids[a], ids[b], q) for a, b, q in edges if a in ids and b in ids])
            self._conn.execute(
                "DELETE FROM council_matters WHERE id NOT IN "
                "(SELECT DISTINCT matter_id FROM council_matter_items)")
        return ids

    # --- Phase 2: Entitäten über Grundakten ---------------------------------

    def entity_name_variants(self) -> list[tuple]:
        """(slug, name, kind, n) — jede Schreibweise jeder Entität, Aliasse auf
        ihren Kanon gefaltet (dieselbe Regel wie ``rebuild_entities_from_obs``)."""
        alias = self.entity_aliases()
        ents = {r["slug"]: (r["kind"], r["n"]) for r in self._conn.execute(
            "SELECT slug, kind, n FROM council_entities")}
        out = {(s, r[1]) for s, r in ((alias.get(r[0], r[0]), r) for r in self._conn.execute(
            "SELECT DISTINCT slug, name FROM council_entity_obs")) if s in ents and r[1]}
        out |= {(r["slug"], r["name"]) for r in self._conn.execute(
            "SELECT slug, name FROM council_entities") if r["name"]}
        return sorted((s, name, ents[s][0], ents[s][1]) for s, name in out)

    def speech_texts(self) -> list[tuple]:
        """(id, Text samt Antwort) je Wortbeitrag."""
        return [tuple(r) for r in self._conn.execute(
            "SELECT id, coalesce(text, '') || ' ' || coalesce(answer, '') FROM council_speeches")]

    def press_leads(self, zeichen: int) -> list[tuple]:
        """(id, Titel, Anfang) je Pressemitteilung — ohne den Fuß mit Ort und Zeit."""
        return [tuple(r) for r in self._conn.execute(
            "SELECT id, coalesce(title, ''), substr(coalesce(text, ''), 1, ?) "
            "FROM council_press", (zeichen,))]

    def entity_matter_pairs(self) -> list[tuple]:
        """(slug, Name, matter_id, Akten-Titel): jede Entität an jeder Grundakte,
        in der einer ihrer Beschlüsse liegt."""
        return [tuple(r) for r in self._conn.execute(
            "SELECT DISTINCT e.slug, e.name, i.matter_id, m.title FROM council_entity_links l "
            "JOIN council_entities e ON e.id = l.entity_id "
            "JOIN council_matter_items i ON i.item_type = 'decision' AND i.item_id = l.decision_id "
            "JOIN council_matters m ON m.id = i.matter_id")]

    def open_matter_template_titles(self) -> list[tuple]:
        """(matter_id, Vorlagen-Titel, Akten-Titel) je Vorlage in einer Grundakte,
        die noch KEINEN Beschluss trägt (die Vorlage ist noch nicht protokolliert)."""
        return [tuple(r) for r in self._conn.execute(
            "SELECT i.matter_id, t.title, m.title FROM council_templates t "
            "JOIN council_matter_items i ON i.item_type = 'template' AND i.item_id = t.kvonr "
            "JOIN council_matters m ON m.id = i.matter_id WHERE t.title IS NOT NULL "
            "AND NOT EXISTS (SELECT 1 FROM council_matter_items d WHERE d.matter_id = i.matter_id "
            "AND d.item_type = 'decision')")]

    def replace_entity_akten(self, matters: list[tuple], mentions: list[tuple]) -> None:
        """Beide Phase-2-Tabellen vollständig ersetzen, in EINER Transaktion."""
        with self._conn:
            self._conn.execute("DELETE FROM council_entity_matters")
            self._conn.executemany(
                "INSERT OR IGNORE INTO council_entity_matters (slug, matter_id) VALUES (?, ?)",
                matters)
            self._conn.execute("DELETE FROM council_entity_mentions")
            self._conn.executemany(
                "INSERT OR IGNORE INTO council_entity_mentions (slug, item_type, item_id) "
                "VALUES (?, ?, ?)", mentions)

    # --- Akte zusammenstellen ---------------------------------------------

    def matters_of_decisions(self, decision_ids: list[int]) -> set[int]:
        if not decision_ids:
            return set()
        return {r[0] for r in self._conn.execute(
            f"SELECT matter_id FROM council_matter_items WHERE item_type = 'decision' "
            f"AND item_id IN ({','.join('?' * len(decision_ids))})", decision_ids)}

    def matter_by_decision(self, decision_ids: list[int]) -> dict[int, int]:
        """{decision id -> matter id} — which decisions belong together."""
        if not decision_ids:
            return {}
        return {r[0]: r[1] for r in self._conn.execute(
            f"SELECT item_id, matter_id FROM council_matter_items WHERE item_type = 'decision' "
            f"AND item_id IN ({','.join('?' * len(decision_ids))})", decision_ids)}

    def decision_group_rows(self) -> list[sqlite3.Row]:
        """What ``decision_groups.build`` needs of every decision."""
        return self._conn.execute(
            "SELECT d.id, d.ksinr, d.kind, d.title, d.template_number, d.item_number, d.position, d.outcome, "
            "d.importance, d.interest, d.factions, s.committee, s.session_date, m.key AS matter_key "
            "FROM council_decisions d JOIN council_sessions s ON s.ksinr = d.ksinr "
            "LEFT JOIN council_matter_items i ON i.item_type = 'decision' AND i.item_id = d.id "
            "LEFT JOIN council_matters m ON m.id = i.matter_id").fetchall()

    def entities_of_matters(self, matter_ids: list[int]) -> list[dict]:
        """slug, name, kind, n der Entitäten an diesen Grundakten."""
        if not matter_ids:
            return []
        return [dict(r) for r in self._conn.execute(
            f"SELECT DISTINCT e.slug, e.name, e.kind, e.n FROM council_entity_matters m "
            f"JOIN council_entities e ON e.slug = m.slug "
            f"WHERE m.matter_id IN ({','.join('?' * len(matter_ids))})", matter_ids)]

    def matters_of_entities(self, slugs: list[str]) -> set[int]:
        if not slugs:
            return set()
        return {r[0] for r in self._conn.execute(
            f"SELECT matter_id FROM council_entity_matters WHERE slug IN "
            f"({','.join('?' * len(slugs))})", slugs)}

    def mentions_of_entities(self, slugs: list[str]) -> list[tuple]:
        """(item_type, item_id) der Erwähnungen dieser Entitäten."""
        if not slugs:
            return []
        return [tuple(r) for r in self._conn.execute(
            f"SELECT DISTINCT item_type, item_id FROM council_entity_mentions WHERE slug IN "
            f"({','.join('?' * len(slugs))})", slugs)]

    def deliberations_by_ids(self, ids: list[int]) -> list[dict]:
        """Stationen der Beratungsfolge samt Vorlage: id, kvonr, date, committee,
        result (die BeratungsART — Vorberatung/Entscheidung/Kenntnisnahme, kein
        Ergebnis), template_number, title."""
        if not ids:
            return []
        return [dict(r) for r in self._conn.execute(
            f"SELECT d.id, d.kvonr, d.date, d.committee, d.result, t.template_number, t.title "
            f"FROM council_deliberations d LEFT JOIN council_templates t ON t.kvonr = d.kvonr "
            f"WHERE d.id IN ({','.join('?' * len(ids))})", ids)]

    def ortsnamen(self) -> set[str]:
        """Die Namen aller Orte (klein geschrieben) — für den Pressefilter der Akte."""
        return {str(r[0]).lower() for r in self._conn.execute(
            "SELECT name FROM council_entities WHERE kind = 'place' AND name IS NOT NULL")}

    def hauptbeschluesse(self, decision_ids: list[int]) -> list[int]:
        """Die ids darunter, die keine Teilabstimmung sind (``kind = 'decision'``)."""
        if not decision_ids:
            return []
        return [r[0] for r in self._conn.execute(
            f"SELECT id FROM council_decisions WHERE kind = 'decision' AND id IN "
            f"({','.join('?' * len(decision_ids))})", decision_ids)]

    def place_overview_rows(self, decision_ids: list[int]) -> list[dict]:
        """Was der Ortsüberblick (``qa.select_place_overview``) je Beschluss
        braucht: Datum, Titel, Vorlage, Wichtig-Wert und Grundakte. Nur
        Hauptbeschlüsse; ohne Grundakte ist ``matter_id`` leer."""
        if not decision_ids:
            return []
        return [dict(r) for r in self._conn.execute(
            "SELECT d.id, cs.session_date, d.title, d.template_number, d.importance, "
            "(SELECT mi.matter_id FROM council_matter_items mi "
            " WHERE mi.item_type = 'decision' AND mi.item_id = d.id LIMIT 1) AS matter_id "
            "FROM council_decisions d JOIN council_sessions cs ON cs.ksinr = d.ksinr "
            f"WHERE d.kind = 'decision' AND d.id IN ({','.join('?' * len(decision_ids))})",
            decision_ids)]

    def matter_entity_rows(self, matter_ids: list[int]) -> list[dict]:
        """Je Grundakte ihre Entitäten (``matter_id``, ``slug``, ``name``,
        ``kind``, ``n``) — für den Ortsüberblick, der Vorgänge über ein
        gemeinsames Projekt zusammenlegt."""
        if not matter_ids:
            return []
        return [dict(r) for r in self._conn.execute(
            "SELECT m.matter_id, e.slug, e.name, e.kind, e.n FROM council_entity_matters m "
            "JOIN council_entities e ON e.slug = m.slug "
            f"WHERE m.matter_id IN ({','.join('?' * len(matter_ids))})", matter_ids)]

    def subvotes_of(self, decisions: list[dict]) -> dict[int, list[dict]]:
        """Die Teilabstimmungen (Änderungs- und GO-Anträge) je Hauptbeschluss:
        ``{decision_id: [{title, outcome, vote, no_votes, abstentions}, …]}``,
        in Protokollreihenfolge. Sie hängen über Sitzung und TOP
        (``ksinr``/``parent_item``) am Beschluss — eine eigene Zeile im
        Kontext haben sie nicht."""
        paare = {(d["ksinr"], str(d["item_number"])): d["id"] for d in decisions
                 if d.get("ksinr") is not None and d.get("item_number")}
        if not paare:
            return {}
        ksinrs = sorted({k for k, _ in paare})
        out: dict[int, list[dict]] = {}
        for r in self._conn.execute(
                f"SELECT ksinr, parent_item, title, outcome, vote, no_votes, abstentions "
                f"FROM council_decisions WHERE kind = 'subvote' AND ksinr IN "
                f"({','.join('?' * len(ksinrs))}) ORDER BY ksinr, position", ksinrs):
            haupt = paare.get((r["ksinr"], str(r["parent_item"])))
            if haupt is not None:
                out.setdefault(haupt, []).append(dict(r))
        return out

    def items_of_matters(self, matter_ids: list[int]) -> list[tuple]:
        """(item_type, item_id) aller Zeilen dieser Grundakten."""
        if not matter_ids:
            return []
        return [tuple(r) for r in self._conn.execute(
            f"SELECT item_type, item_id FROM council_matter_items WHERE matter_id IN "
            f"({','.join('?' * len(matter_ids))})", matter_ids)]

    # --- Abfragen ----------------------------------------------------------

    def matter_of(self, item_type: str, item_id: int) -> dict | None:
        """Die Grundakte einer Zeile (``decision``, ``speech``, …) — oder None."""
        r = self._conn.execute(
            "SELECT m.id, m.key, m.kind, m.title, m.first_date, m.last_date "
            "FROM council_matter_items i JOIN council_matters m ON m.id = i.matter_id "
            "WHERE i.item_type = ? AND i.item_id = ?", (item_type, item_id)).fetchone()
        return dict(r) if r else None

    def matter_items(self, matter_id: int) -> list[dict]:
        """Alle Zeilen einer Grundakte: item_type, item_id, source."""
        return [dict(r) for r in self._conn.execute(
            "SELECT item_type, item_id, source FROM council_matter_items WHERE matter_id = ? "
            "ORDER BY item_type, item_id", (matter_id,))]

    def matter_neighbours(self, matter_id: int) -> list[dict]:
        """Grundakten, auf die diese verweist oder die auf sie verweisen."""
        return [dict(r) for r in self._conn.execute(
            "SELECT m.id, m.key, m.title, e.source FROM council_matter_edges e "
            "JOIN council_matters m ON m.id = CASE WHEN e.matter_a = ? THEN e.matter_b "
            "ELSE e.matter_a END WHERE e.matter_a = ? OR e.matter_b = ?",
            (matter_id, matter_id, matter_id))]

    # --- Kuratierte Themenakten (council/themenakten.py) --------------------

    def all_matters_meta(self) -> list[dict]:
        """Alle Grundakten mit Metadaten: id, key, kind, title, first_date, last_date."""
        return [dict(r) for r in self._conn.execute(
            "SELECT id, key, kind, title, first_date, last_date FROM council_matters "
            "ORDER BY id")]

    def matter_entity_slugs_all(self) -> dict[int, set[str]]:
        """``{matter_id: {slug, ...}}`` aus ``council_entity_matters``."""
        out: dict[int, set[str]] = {}
        for mid, slug in self._conn.execute(
                "SELECT matter_id, slug FROM council_entity_matters"):
            out.setdefault(mid, set()).add(slug)
        return out

    def matter_template_titles(self) -> dict[int, list[str]]:
        """``{matter_id: [Vorlagen-Titel, ...]}`` für alle Grundakten mit Vorlagen."""
        out: dict[int, list[str]] = {}
        for mid, title in self._conn.execute(
                "SELECT i.matter_id, t.title FROM council_matter_items i "
                "JOIN council_templates t ON t.kvonr = i.item_id "
                "WHERE i.item_type = 'template' AND t.title IS NOT NULL"):
            out.setdefault(mid, []).append(title)
        return out

    def speech_matter_map(self) -> dict[int, int]:
        """``{speech_id: matter_id}`` aller einer Grundakte zugeordneten Wortbeiträge."""
        return {sid: mid for sid, mid in self._conn.execute(
            "SELECT item_id, matter_id FROM council_matter_items "
            "WHERE item_type = 'speech'")}

    def replace_curated_dossiers(
        self,
        matters: list[tuple[str, int, str, str, str]],
        items: list[tuple[str, str, int, str, str, str]],
    ) -> None:
        """Beide Tabellen der kuratierten Themenakten atomar ersetzen."""
        with self._conn:
            self._conn.execute("DELETE FROM council_curated_dossier_matters")
            self._conn.executemany(
                "INSERT OR IGNORE INTO council_curated_dossier_matters "
                "(dossier_key, matter_id, subtopic, source, reason) VALUES (?, ?, ?, ?, ?)",
                matters,
            )
            self._conn.execute("DELETE FROM council_curated_dossier_items")
            self._conn.executemany(
                "INSERT OR IGNORE INTO council_curated_dossier_items "
                "(dossier_key, item_type, item_id, subtopic, source, reason) "
                "VALUES (?, ?, ?, ?, ?, ?)",
                items,
            )

    def curated_dossier_matters(self, dossier_key: str) -> list[dict]:
        """Materialisierte Grundakten einer kuratierten Themenakte."""
        return [dict(r) for r in self._conn.execute(
            "SELECT m.matter_id, cm.key, cm.kind, cm.title, cm.first_date, cm.last_date, "
            "m.subtopic, m.source, m.reason "
            "FROM council_curated_dossier_matters m "
            "JOIN council_matters cm ON cm.id = m.matter_id "
            "WHERE m.dossier_key = ? ORDER BY cm.first_date, m.matter_id",
            (dossier_key,),
        )]

    def curated_dossier_items(self, dossier_key: str) -> list[dict]:
        """Materialisierte Zusatz-Einträge (Presse, Erwähnungen, Einzel-Overrides)."""
        return [dict(r) for r in self._conn.execute(
            "SELECT item_type, item_id, subtopic, source, reason "
            "FROM council_curated_dossier_items "
            "WHERE dossier_key = ? ORDER BY item_type, item_id",
            (dossier_key,),
        )]

    def curated_dossiers_of_matters(self, matter_ids: list[int]) -> dict[str, set[int]]:
        """``{dossier_key: {matter_id, ...}}`` für die übergebenen Grundakten."""
        if not matter_ids:
            return {}
        out: dict[str, set[int]] = {}
        for dkey, mid in self._conn.execute(
                f"SELECT dossier_key, matter_id FROM council_curated_dossier_matters "
                f"WHERE matter_id IN ({','.join('?' * len(matter_ids))})",
                matter_ids):
            out.setdefault(dkey, set()).add(mid)
        return out

    def items_of_matters_with_mid(self, matter_ids: list[int]) -> list[tuple[int, str, int]]:
        """``(matter_id, item_type, item_id)`` aller Zeilen dieser Grundakten."""
        if not matter_ids:
            return []
        return [tuple(r) for r in self._conn.execute(
            f"SELECT matter_id, item_type, item_id FROM council_matter_items "
            f"WHERE matter_id IN ({','.join('?' * len(matter_ids))})",
            matter_ids)]

    def has_curated_dossiers(self) -> bool:
        """True, wenn mindestens eine kuratierte Themenakte materialisiert ist."""
        try:
            return self._conn.execute(
                "SELECT 1 FROM council_curated_dossier_matters LIMIT 1"
            ).fetchone() is not None
        except Exception:  # noqa: BLE001 — Tabelle fehlt evtl. im älteren Snapshot
            return False

    def has_curated_dossier(self, dossier_key: str) -> bool:
        """True if the given curated dossier has materialized rows."""
        try:
            return self._conn.execute(
                "SELECT 1 FROM council_curated_dossier_matters WHERE dossier_key = ? LIMIT 1",
                (dossier_key,),
            ).fetchone() is not None
        except Exception:  # noqa: BLE001 — table may be absent on older snapshots
            return False

    def curated_dossier_for_decision(self, decision_id: int) -> str | None:
        """Return the materialized dossier_key for a decision, or None."""
        try:
            row = self._conn.execute(
                "SELECT m.dossier_key FROM council_matter_items i "
                "JOIN council_curated_dossier_matters m ON m.matter_id = i.matter_id "
                "WHERE i.item_type = 'decision' AND i.item_id = ? "
                "ORDER BY m.dossier_key LIMIT 1",
                (decision_id,),
            ).fetchone()
            if row:
                return str(row[0])
            row = self._conn.execute(
                "SELECT dossier_key FROM council_curated_dossier_items "
                "WHERE item_type = 'decision' AND item_id = ? "
                "ORDER BY dossier_key LIMIT 1",
                (decision_id,),
            ).fetchone()
            return str(row[0]) if row else None
        except Exception:  # noqa: BLE001 — table may be absent on older snapshots
            return None

    def non_public_decision_ids(self, decision_ids: list[int]) -> set[int]:
        """Decision IDs tied to a non-public agenda item (is_public = 0) or
        a locked placeholder title."""
        if not decision_ids:
            return set()
        ph = ",".join("?" * len(decision_ids))
        rows = self._conn.execute(
            f"SELECT DISTINCT d.id FROM council_decisions d "
            f"LEFT JOIN council_agenda_items a "
            f"  ON a.ksinr = d.ksinr AND a.item_number = d.item_number "
            f"WHERE d.id IN ({ph}) AND ("
            f"  a.is_public = 0 OR lower(trim(coalesce(d.title, ''))) = 'gesperrte information'"
            f")",
            decision_ids,
        )
        return {int(r[0]) for r in rows}

    def last_council_decision_for_template(
        self, kvonr: int, before_date: str, *, min_impact: int = 75, months: int = 12,
    ) -> dict | None:
        """The council's latest weighty decision on the project or organisation
        this template belongs to — for "where does the matter stand".

        Looks at the entities of the template's matter (projects and
        organisations only: places collect unrelated decisions such as street
        namings) and returns the most recent accepted or rejected council
        decision linked to one of them, at most ``months`` back and with an
        impact of ``min_impact`` or more. Decisions of the template's own
        matter are left out: they are the item itself. ``None`` when the data
        is silent.
        """
        row = self._conn.execute(
            "SELECT matter_id FROM council_matter_items "
            "WHERE item_type = 'template' AND item_id = ?", (kvonr,)).fetchone()
        if not row:
            return None
        r = self._conn.execute(
            """
            SELECT d.id, d.title, d.outcome, d.simple_summary, d.impact,
                   s.session_date AS date, e.name AS entity, e.slug AS entity_slug
            FROM council_entity_matters em
            JOIN council_entities e ON e.slug = em.slug AND e.kind IN ('project', 'organisation')
            JOIN council_entity_links l ON l.entity_id = e.id
            JOIN council_decisions d ON d.id = l.decision_id
            JOIN council_sessions s ON s.ksinr = d.ksinr
            WHERE em.matter_id = ?
              AND s.committee = 'Rat'
              AND d.kind = 'decision' AND d.outcome IN ('accepted', 'rejected')
              AND COALESCE(d.impact, 0) >= ?
              AND s.session_date < ? AND s.session_date >= date(?, ?)
              AND d.id NOT IN (SELECT item_id FROM council_matter_items
                               WHERE item_type = 'decision' AND matter_id = ?)
            ORDER BY e.n ASC, s.session_date DESC, d.impact DESC, d.id
            LIMIT 1
            """,
            (row[0], min_impact, before_date, before_date, f"-{months} months", row[0]),
        ).fetchone()
        return dict(r) if r else None

    def simple_summaries_by_ids(self, decision_ids: list[int]) -> dict[int, str]:
        """Existing simple_summary text per decision ID (non-empty only)."""
        if not decision_ids:
            return {}
        ph = ",".join("?" * len(decision_ids))
        return {
            int(r[0]): str(r[1])
            for r in self._conn.execute(
                f"SELECT id, simple_summary FROM council_decisions "
                f"WHERE id IN ({ph}) AND simple_summary IS NOT NULL AND trim(simple_summary) != ''",
                decision_ids,
            )
        }

    def matter_ids_by_key(self, keys: list[str]) -> dict[str, int]:
        """Base files by their key (``v:26/0835``)."""
        if not keys:
            return {}
        ph = ",".join("?" * len(keys))
        return {str(r["key"]): int(r["id"]) for r in self._conn.execute(
            f"SELECT key, id FROM council_matters WHERE key IN ({ph})", keys)}

    def public_open_matter_entries(self, matter_ids: list[int]) -> dict[int, dict]:
        """Public open template metadata for matters without a protocolled decision.

        Only returns matters that have a linked template AND at least one public
        deliberation (is_public = 1) or public agenda item (is_public = 1). Matters
        with only non-public deliberations/items are excluded.
        """
        if not matter_ids:
            return {}
        ph = ",".join("?" * len(matter_ids))
        tpl_by_mid: dict[int, dict] = {}
        for r in self._conn.execute(
            f"SELECT i.matter_id, t.kvonr, t.template_number, t.title "
            f"FROM council_matter_items i "
            f"JOIN council_templates t ON t.kvonr = i.item_id "
            f"WHERE i.item_type = 'template' AND i.matter_id IN ({ph}) "
            f"ORDER BY t.kvonr DESC",
            matter_ids,
        ):
            title = str(r["title"] or "").strip()
            if title.lower() == "gesperrte information":
                continue
            tpl_by_mid.setdefault(int(r["matter_id"]), dict(r))
        if not tpl_by_mid:
            return {}
        mids = sorted(tpl_by_mid)
        ph2 = ",".join("?" * len(mids))
        delib_by_mid: dict[int, dict] = {}
        for r in self._conn.execute(
            f"SELECT i.matter_id, d.id, d.date, d.committee, d.ksinr, d.top, d.result "
            f"FROM council_matter_items i "
            f"JOIN council_deliberations d ON d.id = i.item_id "
            f"WHERE i.item_type = 'deliberation' AND d.is_public = 1 "
            f"  AND i.matter_id IN ({ph2}) "
            f"ORDER BY d.date DESC, d.id DESC",
            mids,
        ):
            delib_by_mid.setdefault(int(r["matter_id"]), dict(r))
        agenda_by_mid: dict[int, dict] = {}
        for r in self._conn.execute(
            f"SELECT i.matter_id, a.id, a.ksinr, a.item_number, a.title, "
            f"       s.session_date, s.committee "
            f"FROM council_matter_items i "
            f"JOIN council_agenda_items a ON a.id = i.item_id "
            f"JOIN council_sessions s ON s.ksinr = a.ksinr "
            f"WHERE i.item_type = 'agenda_item' AND a.is_public = 1 "
            f"  AND i.matter_id IN ({ph2}) "
            f"ORDER BY s.session_date DESC, a.id DESC",
            mids,
        ):
            agenda_by_mid.setdefault(int(r["matter_id"]), dict(r))
        out: dict[int, dict] = {}
        for mid, tpl in tpl_by_mid.items():
            dl = delib_by_mid.get(mid)
            ag = agenda_by_mid.get(mid)
            if not dl and not ag:
                continue
            date_val = (dl.get("date") if dl else None) or (ag.get("session_date") if ag else None)
            committee = (dl.get("committee") if dl else None) or (ag.get("committee") if ag else None)
            ksinr = (ag.get("ksinr") if ag else None) or (dl.get("ksinr") if dl else None)
            item_number = (ag.get("item_number") if ag else None) or (dl.get("top") if dl else None)
            out[mid] = {
                "kvonr": int(tpl["kvonr"]),
                "template_number": tpl.get("template_number"),
                "title": tpl.get("title") or (ag.get("title") if ag else "") or "",
                "date": str(date_val)[:10] if date_val else None,
                "committee": committee,
                "ksinr": int(ksinr) if ksinr is not None else None,
                "item_number": str(item_number).strip() if item_number else None,
            }
        return out

    # --- Motions of the factions (council/faction_motions.py) -------------

    def motion_agenda(self, day_from: str, day_to: str) -> list[dict]:
        """Public agenda items whose title may name a mover and a day, with
        their matter; sessions within the window, oldest first."""
        return [dict(r) for r in self._conn.execute(
            "SELECT a.ksinr, a.item_number, a.title, substr(s.session_date, 1, 10) AS session_date, "
            "       s.committee, i.matter_id "
            "FROM council_agenda_items a JOIN council_sessions s ON s.ksinr = a.ksinr "
            "LEFT JOIN council_matter_items i ON i.item_type = 'agenda_item' AND i.item_id = a.id "
            "WHERE a.is_public = 1 AND a.title LIKE '%vom %' "
            "  AND substr(s.session_date, 1, 10) BETWEEN ? AND ? "
            "ORDER BY s.session_date, a.id", (day_from, day_to))]

    def complete_applicants(self) -> int:
        """Add the movers a title names to decisions that lack them
        (``council/applicants.py: missing_movers``). Returns the number of
        changed decisions; a second run changes nothing."""
        from council.applicants import missing_movers
        from council.matters import top_nummer

        agenda = {(r["ksinr"], top_nummer(r["item_number"])): r["title"]
                  for r in self.motion_agenda("0001-01-01", "9999-12-31")}
        changed: list[tuple[str, int]] = []
        for r in self._conn.execute(
                "SELECT id, ksinr, item_number, title, factions FROM council_decisions "
                "WHERE kind = 'decision'"):
            try:
                factions = json.loads(r["factions"] or "[]")
            except ValueError:
                factions = []
            number = top_nummer(r["item_number"])
            more = missing_movers(factions, r["title"],
                                  agenda.get((r["ksinr"], number)) if number else None)
            if more:
                changed.append((json.dumps([*factions, *more], ensure_ascii=False), r["id"]))
        if changed:
            with self._conn:
                self._conn.executemany(
                    "UPDATE council_decisions SET factions = ? WHERE id = ?", changed)
        return len(changed)

    def complete_vote_counts(self) -> int:
        """Fill in the counted votes the wording gives and the column lacks
        (``council/votes.py: counted_votes``). Never overwrites a number.
        Returns the number of changed decisions; a second run changes nothing."""
        from council.votes import counted_votes

        changed: list[tuple[int | None, int | None, int]] = []
        for r in self._conn.execute(
                "SELECT id, raw_result, no_votes, abstentions FROM council_decisions "
                "WHERE raw_result IS NOT NULL AND (no_votes IS NULL OR abstentions IS NULL)"):
            no_votes, abstentions = counted_votes(r["raw_result"])
            if (r["no_votes"] is None and no_votes is not None) or (
                    r["abstentions"] is None and abstentions is not None):
                changed.append((no_votes, abstentions, r["id"]))
        if changed:
            with self._conn:
                self._conn.executemany(
                    "UPDATE council_decisions SET no_votes = COALESCE(no_votes, ?), "
                    "abstentions = COALESCE(abstentions, ?) WHERE id = ?", changed)
        return len(changed)

    def recorded_outcomes(self, ksinrs: list[int]) -> tuple[list[dict], list[dict]]:
        """How the items of these sessions ended: ``(minutes, video)``."""
        ph = ",".join("?" * len(ksinrs))
        minutes = self._conn.execute(
            f"SELECT ksinr, item_number, outcome FROM council_decisions "
            f"WHERE kind = 'decision' AND item_number IS NOT NULL AND ksinr IN ({ph})", ksinrs)
        video = self._conn.execute(
            f"SELECT ksinr, item_number, outcome FROM council_video_results WHERE ksinr IN ({ph})",
            ksinrs)
        return [dict(r) for r in minutes], [dict(r) for r in video]

    def matter_fields(self, matter_ids: list[int]) -> dict[int, str]:
        """The policy field each matter's decisions carry most often."""
        out: dict[int, str] = {}
        for start in range(0, len(matter_ids), 500):
            part = matter_ids[start:start + 500]
            for r in self._conn.execute(
                    f"SELECT i.matter_id, d.policy_field, COUNT(*) AS n FROM council_matter_items i "
                    f"JOIN council_decisions d ON d.id = i.item_id "
                    f"WHERE i.item_type = 'decision' AND d.policy_field IS NOT NULL "
                    f"  AND i.matter_id IN ({','.join('?' * len(part))}) "
                    f"GROUP BY i.matter_id, d.policy_field ORDER BY n DESC, d.policy_field", part):
                out.setdefault(r["matter_id"], r["policy_field"])
        return out

    def council_amendments(self, day_from: str, day_to: str) -> list[dict]:
        """Votes the council itself took on amendments that name a mover."""
        rows = self._conn.execute(
            "SELECT d.ksinr, d.parent_item, d.title, d.outcome, d.factions FROM council_decisions d "
            "JOIN council_sessions s ON s.ksinr = d.ksinr "
            "WHERE d.kind = 'subvote' AND s.committee = 'Rat' "
            "  AND substr(s.session_date, 1, 10) BETWEEN ? AND ? "
            "  AND COALESCE(d.factions, '[]') <> '[]' ORDER BY d.id", (day_from, day_to))
        return [{**dict(r), "factions": json.loads(r["factions"])} for r in rows]

    def council_labels(self, day_from: str, day_to: str) -> list[tuple[str, str | None, str]]:
        """``(name, label, day)`` of the members present in the council's sessions."""
        return [(r["name"], r["party"], r["session_date"]) for r in self._conn.execute(
            "SELECT a.name, a.party, s.session_date FROM council_attendance a "
            "JOIN council_sessions s ON s.ksinr = a.ksinr "
            "WHERE s.committee = 'Rat' AND a.role IN ('member', 'chair') "
            "  AND substr(s.session_date, 1, 10) BETWEEN ? AND ?", (day_from, day_to))]

    def upcoming_matter_agenda(self, matter_ids: list[int], from_date: str) -> list[dict]:
        """Public agenda points of sessions on or after ``from_date`` that
        belong to the given matters — what is about to be discussed.

        Two sources, because either may be there first: the published agenda
        (``council_agenda_items``) and the consultation sequence of a template
        (``council_deliberations``). One row per session and point; the agenda
        row wins. Oldest session first.
        """
        if not matter_ids:
            return []
        ph = ",".join("?" * len(matter_ids))
        rows: dict[tuple[int, str], dict] = {}
        for r in self._conn.execute(
            f"SELECT i.matter_id, a.ksinr, a.item_number, a.title, a.template_number, "
            f"       s.session_date, s.session_time, s.committee "
            f"FROM council_matter_items i "
            f"JOIN council_agenda_items a ON a.id = i.item_id "
            f"JOIN council_sessions s ON s.ksinr = a.ksinr "
            f"WHERE i.item_type = 'agenda_item' AND a.is_public = 1 "
            f"  AND substr(s.session_date, 1, 10) >= ? AND i.matter_id IN ({ph}) "
            f"ORDER BY a.id",
            [from_date, *matter_ids],
        ):
            top = str(r["item_number"] or "").strip()
            if not top or str(r["title"] or "").strip().lower() == "gesperrte information":
                continue
            rows.setdefault((int(r["ksinr"]), top), dict(r))
        # The consultation sequence writes the same point as "12", the agenda
        # as "Ö 12": per session a matter the agenda already lists is done.
        listed = {(ksinr, int(r["matter_id"])) for (ksinr, _top), r in rows.items()}
        for r in self._conn.execute(
            f"SELECT i.matter_id, d.ksinr, d.top AS item_number, t.title, t.template_number, "
            f"       COALESCE(s.session_date, d.date) AS session_date, s.session_time, "
            f"       COALESCE(s.committee, d.committee) AS committee "
            f"FROM council_matter_items i "
            f"JOIN council_deliberations d ON d.id = i.item_id "
            f"JOIN council_templates t ON t.kvonr = d.kvonr "
            f"LEFT JOIN council_sessions s ON s.ksinr = d.ksinr "
            f"WHERE i.item_type = 'deliberation' AND d.is_public = 1 AND d.ksinr IS NOT NULL "
            f"  AND substr(COALESCE(s.session_date, d.date), 1, 10) >= ? AND i.matter_id IN ({ph}) "
            f"ORDER BY d.id",
            [from_date, *matter_ids],
        ):
            top = str(r["item_number"] or "").strip()
            if not top or str(r["title"] or "").strip().lower() == "gesperrte information":
                continue
            if (int(r["ksinr"]), int(r["matter_id"])) in listed:
                continue
            rows.setdefault((int(r["ksinr"]), top), dict(r))
        out = []
        for (ksinr, top), r in rows.items():
            out.append({
                "matter_id": int(r["matter_id"]),
                "ksinr": ksinr,
                "item_number": top,
                "title": str(r["title"] or "").strip(),
                "template_number": r["template_number"] or None,
                "date": str(r["session_date"] or "")[:10],
                "time": str(r["session_time"] or "").strip() or None,
                "committee": r["committee"] or None,
            })
        # "Ö 8.8" before "Ö 15.5": by the numbers, not by the characters.
        out.sort(key=lambda r: (r["date"], r["ksinr"],
                                [int(n) for n in re.findall(r"\d+", r["item_number"])]))
        return out

    def curated_dossier_press_ids(self, dossier_keys: list[str] | None = None) -> set[int]:
        """Presse-IDs aus ``council_curated_dossier_items`` (optional gefiltert nach Schlüsseln)."""
        try:
            if dossier_keys is None:
                rows = self._conn.execute(
                    "SELECT item_id FROM council_curated_dossier_items WHERE item_type = 'press'"
                )
            elif not dossier_keys:
                return set()
            else:
                rows = self._conn.execute(
                    f"SELECT item_id FROM council_curated_dossier_items "
                    f"WHERE item_type = 'press' AND dossier_key IN ({','.join('?' * len(dossier_keys))})",
                    dossier_keys,
                )
            return {int(r[0]) for r in rows}
        except Exception:  # noqa: BLE001
            return set()

    def speech_texts_filtered(
        self,
        like_terms: tuple[str, ...] | list[str] = (),
        *,
        include_ids: set[int] | frozenset[int] | list[int] | tuple[int, ...] = (),
        min_year: int | None = None,
    ) -> list[tuple[int, str, str, str, str]]:
        """Vorgefilterte Wortbeiträge ``(id, session_date, kind, text, answer)``.

        Grenzt in SQLite per ``LIKE``-Vorfilter und Mindestjahr ein, statt alle
        >100.000 Wortbeiträge für Regex-Prüfungen nach Python zu ziehen.
        """
        clauses: list[str] = []
        params: list[object] = []
        if like_terms:
            or_parts = []
            for term in like_terms:
                pat = f"%{term.lower()}%"
                or_parts.append("(lower(w.text) LIKE ? OR lower(COALESCE(w.answer, '')) LIKE ?)")
                params.extend([pat, pat])
            if include_ids:
                ids_list = sorted(int(i) for i in include_ids)
                or_parts.append(f"w.id IN ({','.join('?' * len(ids_list))})")
                params.extend(ids_list)
            clauses.append("(" + " OR ".join(or_parts) + ")")
        if min_year is not None:
            if include_ids:
                ids_list = sorted(int(i) for i in include_ids)
                clauses.append(
                    f"(s.session_date >= ? OR w.id IN ({','.join('?' * len(ids_list))}))"
                )
                params.append(f"{int(min_year):04d}-01-01")
                params.extend(ids_list)
            else:
                clauses.append("s.session_date >= ?")
                params.append(f"{int(min_year):04d}-01-01")
        where = f"WHERE {' AND '.join(clauses)}" if clauses else ""
        sql = (
            "SELECT w.id, COALESCE(s.session_date, ''), COALESCE(w.kind, ''), "
            "COALESCE(w.text, ''), COALESCE(w.answer, '') "
            "FROM council_speeches w "
            "LEFT JOIN council_sessions s ON s.ksinr = w.ksinr "
            f"{where}"
        )
        return [
            (int(r[0]), str(r[1]), str(r[2]), str(r[3]), str(r[4]))
            for r in self._conn.execute(sql, params)
        ]

    def matters_built_at(self) -> str:
        """Zeitstempel des letzten Grundakten-Aufbaus (leer, wenn noch nie gebaut)."""
        r = self._conn.execute("SELECT max(built_at) FROM council_matters").fetchone()
        return str(r[0] or "") if r else ""
