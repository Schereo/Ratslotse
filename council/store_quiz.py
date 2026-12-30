"""Das Quiz: Fragen auswählen, zählen, zurückziehen.

Vierter Schnitt an ``store.py``. Die drei ``_migrate_quiz_*`` sind bewusst
NICHT mitgekommen — Migrationen gehören der Datenbank als Ganzem und bleiben
neben dem übrigen Schema.

``list_entities`` und ``entity_detail`` ebenso wenig: Das Quiz fragt Themen ab,
besitzt sie aber nicht.
"""
from __future__ import annotations

import json
import re
import sqlite3
from datetime import datetime
from council.store_basis import StoreBasis

#: Ab dieser Richter-Note (1–5, ``council.quiz.rate_appeal``) gilt eine Frage
#: als reizvoll: Sie kommt in einer Runde zuerst dran und darf in die
#: Tages-Challenge. Darunter bleibt sie spielbar, aber nachrangig.
MIN_APPEAL = 3


def _appealing(appeal: int | None) -> bool:
    """Unbenotet zählt als reizvoll — sonst verschwände der ganze Bestand aus
    der Tages-Challenge, bis der Sweep einmal gelaufen ist."""
    return appeal is None or appeal >= MIN_APPEAL


#: Questions about the last meetings, one area of its own (Plan Q10).
RECENT_AREA = ("topic", "aktuell")


def _subject(topic: str | None) -> frozenset[str]:
    """What a question's ``topic`` is about, as word beginnings: the model
    writes „Jugendbeteiligung" one week and „Jugendparlament Oldenburg" the
    next, „Baumfällungen Kompensation" and „Kompensation Baumfällungen"."""
    words = re.findall(r"\w{4,}", (topic or "").lower())
    return frozenset(w[:6] for w in words if not w.startswith("oldenburg"))


def same_subject(topic: str | None, others: list[str | None]) -> bool:
    """Is ``topic`` about the same thing as one of ``others``? Only for
    ``RECENT_AREA``: a handful of questions, where one answer gives away the
    next. In a district's area „Schlossgarten" may well come up twice."""
    own = _subject(topic)
    return any(own & _subject(o) for o in others)


class QuizMixin(StoreBasis):
    """Die Quiz-Abfragen — nur zum Mitvererben."""

    # Themen ohne Entität dahinter (kuratierte Spezial-Gebiete) → Anzeigename.
    _THEMA_LABELS = {"haushalt": "Stadt-Haushalt", "antraege": "Anträge im Rat",
                     "ratswahl-2026": "Ratswahl 2026", "aktuell": "Aus den letzten Sitzungen"}

    def save_quiz_questions(self, rows: list[dict]) -> int:
        """Neue Quizfragen speichern; Duplikate (gleicher content_hash) werden
        übersprungen. Gibt die Zahl neu eingefügter Fragen zurück."""
        now = datetime.utcnow().isoformat(timespec="seconds")
        new = 0
        with self._conn:
            for r in rows:
                cur = self._conn.execute(
                    "INSERT OR IGNORE INTO council_quiz_questions "
                    "(area_type, area_key, category, difficulty, question, options, "
                    " correct_index, explanation, source_type, source_ref, content_hash, "
                    " status, qtype, answer_value, answer_unit, range_min, range_max, "
                    " detail, hint, topic, chart, lat, lon, place_label, geojson, image_url, image_author, image_license, "
                    " image_license_url, image_source_url, appeal, format, generated_at) "
                    "VALUES (?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?)",
                    (r["area_type"], r["area_key"], r["category"], r.get("difficulty", "medium"),
                     r["question"], json.dumps(r.get("options", []), ensure_ascii=False),
                     int(r.get("correct_index", 0)), r.get("explanation"),
                     r.get("source_type"), r.get("source_ref"), r.get("content_hash"),
                     r.get("status", "active"), r.get("qtype", "mc"),
                     r.get("answer_value"), r.get("answer_unit"),
                     r.get("range_min"), r.get("range_max"),
                     r.get("detail"), r.get("hint"), r.get("topic"), r.get("chart"),
                     r.get("lat"), r.get("lon"), r.get("place_label"), r.get("geojson"),
                     r.get("image_url"), r.get("image_author"), r.get("image_license"),
                     r.get("image_license_url"), r.get("image_source_url"), r.get("appeal"),
                     r.get("format"), now),
                )
                new += cur.rowcount
        return new

    @staticmethod
    def _quiz_row(r: sqlite3.Row, *, with_answer: bool) -> dict:
        try:
            options = json.loads(r["options"])
        except (json.JSONDecodeError, TypeError):
            options = []
        keys = r.keys()
        qtype = (r["qtype"] if "qtype" in keys else None) or "mc"
        out = {
            "id": r["id"], "area_type": r["area_type"], "area_key": r["area_key"],
            "category": r["category"], "difficulty": r["difficulty"],
            "question": r["question"], "options": options, "qtype": qtype,
            "source_type": r["source_type"], "source_ref": r["source_ref"],
        }
        # Bauform (verdict/compare) — die App kennt sie nicht und zeigt dann
        # schlicht Multiple Choice mit zwei Antworten.
        if "format" in keys and r["format"]:
            out["format"] = r["format"]
        # Tipp gehört zur Frage (vor dem Auflösen anzeigbar), nicht zur Lösung.
        if "hint" in keys and r["hint"]:
            out["hint"] = r["hint"]
        if qtype == "estimate":
            # Slider-Grenzen + Einheit gehören zur Frage (nicht die Lösung).
            out["unit"] = r["answer_unit"]
            out["range_min"] = r["range_min"]
            out["range_max"] = r["range_max"]
        if with_answer:
            out["correct_index"] = r["correct_index"]
            out["explanation"] = r["explanation"]
            # Such-Stichwort für „Beschlüsse dazu" (verwandte Ratsbeschlüsse).
            if "topic" in keys and r["topic"]:
                out["topic"] = r["topic"]
            # Diagramm der Auflösung (z. B. Haushalts-Balken) — JSON-Spalte.
            if "chart" in keys and r["chart"]:
                try:
                    out["chart"] = json.loads(r["chart"])
                except (json.JSONDecodeError, TypeError):
                    pass
            if qtype == "estimate":
                out["answer_value"] = r["answer_value"]
            # „Mehr dazu" — Detailtext, Locator-Karte und Bild gehören zur
            # Auflösung (nicht in die Runde). Nur wenn die Spalten existieren.
            if "detail" in keys:
                out["detail"] = r["detail"]
                if r["lat"] is not None and r["lon"] is not None:
                    from council import geo  # lokal: store bleibt ohne Geo-Pflicht importierbar
                    m = {"lat": r["lat"], "lon": r["lon"], "label": r["place_label"]}
                    gj = r["geojson"] if "geojson" in keys else None
                    if gj:
                        try:
                            m["geojson"] = json.loads(gj)
                        except (json.JSONDecodeError, TypeError):
                            pass
                    # Punkt-Pin, der nur „Oldenburg" als Ganzes markiert, trägt
                    # nichts — unterdrücken (heilt auch schon gespeicherte Fragen).
                    if "geojson" in m or not geo.is_city_generic(m["label"]):
                        out["map"] = m
                if r["image_url"]:
                    out["image"] = {"url": r["image_url"], "author": r["image_author"],
                                    "license": r["image_license"], "license_url": r["image_license_url"],
                                    "source_url": r["image_source_url"]}
        return out

    def get_quiz_question(self, question_id: int, *, with_answer: bool = True) -> dict | None:
        """Eine Frage (per id) — inkl. Lösung, für die Auswertung."""
        r = self._conn.execute(
            "SELECT * FROM council_quiz_questions WHERE id = ? AND status = 'active'",
            (question_id,),
        ).fetchone()
        return self._quiz_row(r, with_answer=with_answer) if r else None

    #: Fragetypen, die nur das Web darstellen kann. Die ausgelieferte App kennt
    #: ``mc`` und ``estimate`` und zeigte eine Reihenfolge-Frage als Multiple
    #: Choice mit einer richtigen Antwort — also falsch.
    WEB_ONLY_QTYPES = ("order",)

    def pick_quiz_questions(self, areas: list[tuple[str, str]], categories: list[str] | None,
                            exclude_ids: list[int] | None, limit: int, *, web: bool = True) -> list[dict]:
        """Fragen für eine Runde: aus den gewählten Gebieten (area_type, area_key),
        optional auf Kategorien gefiltert, ohne die schon beantworteten
        (exclude_ids) — aufgefüllt mit beantworteten, falls sonst zu wenige.
        OHNE Lösung (die kommt beim Auswerten). Zufällige Reihenfolge."""
        if not areas:
            return []
        area_clause = " OR ".join("(area_type = ? AND area_key = ?)" for _ in areas)
        params: list = [x for pair in areas for x in pair]
        sql = f"SELECT * FROM council_quiz_questions WHERE status = 'active' AND ({area_clause})"
        if categories:
            sql += f" AND category IN ({','.join('?' * len(categories))})"
            params += categories
        if not web:
            sql += f" AND qtype NOT IN ({','.join('?' * len(self.WEB_ONLY_QTYPES))})"
            params += list(self.WEB_ONLY_QTYPES)
        rows = self._conn.execute(sql, params).fetchall()
        seen = set(exclude_ids or [])
        fresh = [r for r in rows if r["id"] not in seen]
        used = [r for r in rows if r["id"] in seen]
        import random  # deterministische Reihenfolge ist hier unerwünscht
        random.shuffle(fresh)
        random.shuffle(used)
        # Reizvolle zuerst; die Mischung bleibt innerhalb jeder Stufe erhalten
        # (sort ist stabil).
        fresh.sort(key=lambda r: not _appealing(r["appeal"]))
        used.sort(key=lambda r: not _appealing(r["appeal"]))
        picked: list[sqlite3.Row] = []
        for r in fresh + used:
            recent = (r["area_type"], r["area_key"]) == RECENT_AREA
            if not (recent and same_subject(r["topic"], [p["topic"] for p in picked])):
                picked.append(r)
            if len(picked) >= limit:
                break
        return [self._quiz_row(r, with_answer=False) for r in picked]

    def quiz_recent_decisions(self, sessions: int, min_interest: int) -> list[sqlite3.Row]:
        """Die Beschlüsse der jüngsten ``sessions`` Sitzungstage mit Gesprächswert
        — Rohstoff für „Aus den letzten Sitzungen" (Plan Q10). Nach Tagen, nicht
        nach Wochen: In der Sommerpause wäre „diese Woche" leer."""
        days = [r[0] for r in self._conn.execute(
            "SELECT DISTINCT s.session_date FROM council_sessions s "
            "JOIN council_decisions d ON d.ksinr = s.ksinr "
            "WHERE COALESCE(d.interest, 0) >= ? ORDER BY s.session_date DESC LIMIT ?",
            (min_interest, sessions)).fetchall()]
        if not days:
            return []
        ph = ",".join("?" * len(days))
        return self._conn.execute(
            f"SELECT d.id, d.title, d.outcome, d.raw_result, d.amount_eur, d.simple_summary, d.interest, "
            f"       s.committee, s.session_date FROM council_decisions d "
            f"JOIN council_sessions s ON s.ksinr = d.ksinr "
            f"WHERE s.session_date IN ({ph}) AND d.kind = 'decision' AND COALESCE(d.interest, 0) >= ? "
            f"ORDER BY d.interest DESC LIMIT 25", (*days, min_interest)).fetchall()

    def retire_stale_quiz_area(self, area_type: str, area_key: str, older_than: str) -> int:
        """Fragen eines Gebiets ausmustern, die vor ``older_than`` (ISO)
        entstanden sind — damit „aktuell" wahr bleibt."""
        with self._conn:
            cur = self._conn.execute(
                "UPDATE council_quiz_questions SET status = 'retired' "
                "WHERE area_type = ? AND area_key = ? AND status = 'active' AND generated_at < ?",
                (area_type, area_key, older_than))
        return cur.rowcount

    def quiz_pin_rows(self, min_decisions: int, slug: str | None = None) -> list[sqlite3.Row]:
        """Verortete Orte mit Geometrie für „Wo liegt das?" (``council.quiz_pins``)
        — alle ab ``min_decisions`` Beschlüssen, oder genau einer (``slug``)."""
        sql = ("SELECT e.slug, e.name, m.lat, m.lon, m.geojson FROM council_entities e "
               "JOIN council_entity_meta m ON m.slug = e.slug "
               "WHERE e.kind = 'place' AND m.lat IS NOT NULL AND m.geojson IS NOT NULL AND e.n >= ?")
        params: list = [min_decisions]
        if slug:
            sql += " AND e.slug = ?"
            params.append(slug)
        return self._conn.execute(sql, params).fetchall()

    #: Längste Antwort, die in einer Blitzrunde noch schnell zu lesen ist.
    BLITZ_MAX_OPTION = 45

    def pick_blitz_questions(self, limit: int) -> list[dict]:
        """Schnelle Fragen für die Blitzrunde (Plan Q6): Multiple Choice mit
        zwei Antworten (Antrag, Vergleich) oder leicht mit kurzen Antworten.
        Reizvolle zuerst, sonst zufällig; OHNE Lösung."""
        import random
        rows = self._conn.execute(
            "SELECT * FROM council_quiz_questions WHERE status = 'active' AND qtype = 'mc' "
            "AND (appeal IS NULL OR appeal >= ?)", (MIN_APPEAL,)).fetchall()
        fast = []
        for r in rows:
            try:
                opts = json.loads(r["options"] or "[]")
            except (json.JSONDecodeError, TypeError):
                continue
            if len(opts) == 2 or (r["difficulty"] == "easy" and len(opts) == 4
                                  and max(len(o) for o in opts) <= self.BLITZ_MAX_OPTION):
                fast.append(r)
        random.shuffle(fast)
        return [self._quiz_row(r, with_answer=False) for r in fast[:limit]]

    def playable_quiz_rows(self, ids: list[int], *, web: bool = True) -> list[sqlite3.Row]:
        """Those of ``ids`` that can still be asked: active, and known to this client."""
        if not ids:
            return []
        ph = ",".join("?" * len(ids))
        return [r for r in self._conn.execute(
            f"SELECT * FROM council_quiz_questions WHERE id IN ({ph}) AND status = 'active'",
            ids).fetchall() if web or r["qtype"] not in self.WEB_ONLY_QTYPES]

    def pick_quiz_questions_by_ids(self, ids: list[int], limit: int, *, web: bool = True) -> list[dict]:
        """Aktive Fragen (OHNE Lösung) zu einer Id-Liste, gemischt und gedeckelt —
        für den „Meine Fehler"-Wiederholmodus. Retirte Fragen fallen raus."""
        rows = self.playable_quiz_rows(ids, web=web)
        import random
        random.shuffle(rows)
        return [self._quiz_row(r, with_answer=False) for r in rows[:limit]]

    def daily_quiz_questions(self, day: str, n: int = 5) -> list[dict]:
        """Die Tages-Challenge: n aus dem Datum deterministisch geseedete Fragen,
        OHNE Lösung — derselbe Satz für alle an einem Tag. Über alle Gebiete,
        aber nur reizvolle: Sie ist das Schaufenster des Quiz."""
        ids = [r[0] for r in self._conn.execute(
            # Ohne Reihenfolge-Fragen: Die Challenge ist für alle dieselbe,
            # auch für die App.
            "SELECT id FROM council_quiz_questions WHERE status = 'active' AND qtype != 'order' "
            "AND (appeal IS NULL OR appeal >= ?) ORDER BY id", (MIN_APPEAL,)
        ).fetchall()]
        if not ids:
            return []
        import random
        pick = random.Random(day).sample(ids, min(n, len(ids)))
        ph = ",".join("?" * len(pick))
        by_id = {r["id"]: r for r in self._conn.execute(
            f"SELECT * FROM council_quiz_questions WHERE id IN ({ph})", pick).fetchall()}
        return [self._quiz_row(by_id[i], with_answer=False) for i in pick if i in by_id]

    def quiz_area_counts(self) -> dict:
        """Aktive Fragen je Gebiet: {(area_type, area_key): n}."""
        rows = self._conn.execute(
            "SELECT area_type, area_key, COUNT(*) n FROM council_quiz_questions "
            "WHERE status = 'active' GROUP BY area_type, area_key"
        ).fetchall()
        return {(r["area_type"], r["area_key"]): r["n"] for r in rows}

    def quiz_counts_below(self, target: int) -> dict:
        """Aktive Fragenzahl je Gebiet (für idempotenten Backfill: nur Gebiete
        unter dem Ziel neu befüllen)."""
        return {k: v for k, v in self.quiz_area_counts().items() if v < target}

    def set_quiz_appeal(self, notes: dict[int, int]) -> None:
        """Richter-Noten speichern: {question_id: 1–5}."""
        with self._conn:
            self._conn.executemany(
                "UPDATE council_quiz_questions SET appeal = ? WHERE id = ?",
                [(n, qid) for qid, n in notes.items()])

    def quiz_motion_context(self, decision_id: int) -> dict:
        """Was über einen Antrag vorliegt, um ihn zu beschreiben (ohne sein
        Ergebnis zu verraten): Beschlusstext und die Wortbeiträge zu seinem
        Tagesordnungspunkt — in allen Sitzungen, in denen er mit demselben
        Titel stand (vertagt, im Ausschuss, im Rat)."""
        d = self._conn.execute(
            "SELECT id, ksinr, item_number, title, official_text FROM council_decisions WHERE id = ?",
            (decision_id,)).fetchone()
        if not d:
            return {"official_text": "", "speeches": []}
        same = self._conn.execute(
            "SELECT ksinr, item_number FROM council_decisions WHERE title = ?", (d["title"],)).fetchall()
        speeches: list[dict] = []
        for row in same:
            num = (row["item_number"] or "").replace("Ö", "").replace("N", "").strip()
            if not num:
                continue
            speeches += [dict(r) for r in self._conn.execute(
                "SELECT speaker, party, text FROM council_speeches "
                "WHERE ksinr = ? AND (top = ? OR top LIKE ?) ORDER BY position",
                (row["ksinr"], num, num + " %")).fetchall()]
        return {"official_text": d["official_text"] or "", "speeches": speeches}

    def retire_quiz_area_except(self, area_type: str, area_key: str, keep: list[str]) -> int:
        """Aktive Fragen eines Gebiets ausmustern, deren Schlüssel nicht in
        ``keep`` steht — für Gebiete, die ein Lauf komplett neu baut (die
        Antrags-Fragen): Was nicht mehr gebaut wird, soll nicht stehen bleiben."""
        rows = self._conn.execute(
            "SELECT id, content_hash FROM council_quiz_questions "
            "WHERE area_type = ? AND area_key = ? AND status = 'active'", (area_type, area_key)).fetchall()
        gone = [r["id"] for r in rows if r["content_hash"] not in set(keep)]
        if gone:
            with self._conn:
                self._conn.executemany(
                    "UPDATE council_quiz_questions SET status = 'retired' WHERE id = ?", [(i,) for i in gone])
        return len(gone)

    def quiz_hints_by_hash(self, hashes: list[str]) -> dict[str, str]:
        """Schon gespeicherte Tipps zu stabilen Schlüsseln — damit der
        Wochenlauf eine Beschreibung nicht jedes Mal neu schreiben lässt."""
        if not hashes:
            return {}
        ph = ",".join("?" * len(hashes))
        return {r["content_hash"]: r["hint"] for r in self._conn.execute(
            f"SELECT content_hash, hint FROM council_quiz_questions WHERE content_hash IN ({ph}) "
            f"AND hint IS NOT NULL", hashes).fetchall()}

    def quiz_motion_rows(self, min_interest: int) -> list[sqlite3.Row]:
        """Beschlüsse mit klarem Ausgang und Gesprächswert — der Rohstoff der
        Antrags-Fragen (``council.quiz_formats.verdict_questions``)."""
        return self._conn.execute(
            "SELECT d.id, d.title, d.outcome, d.vote, d.interest, d.template_number, "
            "       d.simple_summary, s.committee, s.session_date "
            "FROM council_decisions d JOIN council_sessions s ON s.ksinr = d.ksinr "
            "WHERE d.kind = 'decision' AND d.outcome IN ('accepted', 'rejected') "
            "  AND COALESCE(d.interest, 0) >= ?", (min_interest,)).fetchall()

    def quiz_product_rows(self, product_nos: list[str]) -> tuple[int | None, list[sqlite3.Row]]:
        """(jüngstes Planjahr, dessen Zeilen der genannten Haushaltsprodukte) —
        der Rohstoff der Vergleichsfragen."""
        year = self._conn.execute("SELECT MAX(year) FROM council_products").fetchone()[0]
        if year is None or not product_nos:
            return None, []
        ph = ",".join("?" * len(product_nos))
        return year, self._conn.execute(
            f"SELECT product_no, expenses, revenues, source_url FROM council_products "
            f"WHERE year = ? AND product_no IN ({ph}) AND expenses > 0",
            (year, *product_nos)).fetchall()

    def quiz_active_rows(self) -> list[dict]:
        """Alle aktiven Fragen als rohe Zeilen (Optionen entpackt) — für den
        Aufräum-Lauf ``scripts/sweep_quiz.py``, der auch Note und Gebiet sieht."""
        out = []
        for r in self._conn.execute(
                "SELECT * FROM council_quiz_questions WHERE status = 'active' ORDER BY id"):
            q = dict(r)
            try:
                q["options"] = json.loads(q["options"] or "[]")
            except (json.JSONDecodeError, TypeError):
                q["options"] = []
            out.append(q)
        return out

    def quiz_questions_of_area(self, area_type: str, area_key: str) -> list[str]:
        """Fragetexte eines Gebiets — auch ausgemusterte: Eine Frage, die
        einmal rausflog, soll nicht als Umformulierung wiederkommen."""
        return [r[0] for r in self._conn.execute(
            "SELECT question FROM council_quiz_questions WHERE area_type = ? AND area_key = ?",
            (area_type, area_key)).fetchall()]

    def quiz_topics_of_area(self, area_type: str, area_key: str) -> list[str | None]:
        """What the active questions of an area are about (``same_subject``)."""
        return [r[0] for r in self._conn.execute(
            "SELECT topic FROM council_quiz_questions WHERE area_type = ? AND area_key = ? "
            "AND status = 'active'", (area_type, area_key)).fetchall()]

    def retire_quiz_question(self, question_id: int) -> None:
        with self._conn:
            self._conn.execute(
                "UPDATE council_quiz_questions SET status = 'retired' WHERE id = ?", (question_id,))

    def quiz_questions_by_ids(self, ids: list[int]) -> list[dict]:
        """Aktive Fragen (mit Lösung) zu einer Id-Liste — für die Admin-Sichtung.
        Bereits ausgemusterte Fragen fallen raus, damit sie nach dem Ausmustern
        aus der Bewertungs-Liste verschwinden (ihre Alt-Bewertungen bleiben in
        ratslotse.sqlite, laufen aber ins Leere)."""
        if not ids:
            return []
        ph = ",".join("?" * len(ids))
        rows = self._conn.execute(
            f"SELECT * FROM council_quiz_questions WHERE id IN ({ph}) AND status = 'active'",
            ids).fetchall()
        return [self._quiz_row(r, with_answer=True) for r in rows]

    def quiz_stats_total(self) -> dict:
        one = lambda sql: self._conn.execute(sql).fetchone()[0]  # noqa: E731
        return {
            "fragen": one("SELECT COUNT(*) FROM council_quiz_questions WHERE status='active'"),
            "gebiete": one("SELECT COUNT(DISTINCT area_type||area_key) FROM council_quiz_questions WHERE status='active'"),
        }

    def quiz_themes(self) -> list[dict]:
        """Themen-Gebiete mit aktiven Fragen: {area_key(slug), label(name),
        lat, lon}. Der Anzeigename kommt aus council_entities (Fallback:
        kuratierte Labels, dann slug); lat/lon aus der Entity-Geo (RL-U13:
        der Router ordnet darüber den Stadtteil zu — Themen ohne Geo gelten
        als stadtweit)."""
        rows = self._conn.execute(
            "SELECT DISTINCT q.area_key, e.name, m.lat, m.lon "
            "FROM council_quiz_questions q "
            "LEFT JOIN council_entities e ON e.slug = q.area_key "
            "LEFT JOIN council_entity_meta m ON m.slug = q.area_key "
            "WHERE q.area_type = 'topic' AND q.status = 'active'").fetchall()
        return [{"area_key": r["area_key"],
                 "label": r["name"] or self._THEMA_LABELS.get(r["area_key"], r["area_key"]),
                 "lat": r["lat"], "lon": r["lon"]}
                for r in rows]

    def refresh_quiz_payloads(self, rows: list[dict]) -> int:
        """Deterministisch erzeugte Fragen (gleicher content_hash — die Haushalts-
        Fragen nutzen STABILE Schlüssel statt des Fragetexts) auffrischen: Frage,
        Tipp, Optionen, Chart, Erklärung, Detail und Schätzwerte aktualisieren —
        z. B. wenn neue Haushaltsjahre die Trendlinie verlängern oder Texte
        nachgebessert werden. Neue Fragen legt weiterhin save_quiz_questions an
        (INSERT OR IGNORE)."""
        n = 0
        with self._conn:
            for r in rows:
                if not r.get("content_hash"):
                    continue
                cur = self._conn.execute(
                    "UPDATE council_quiz_questions SET question = ?, hint = ?, "
                    "options = ?, correct_index = ?, chart = ?, explanation = ?, "
                    "detail = ?, answer_value = ?, range_min = ?, range_max = ?, "
                    "source_ref = COALESCE(?, source_ref) "
                    "WHERE content_hash = ? AND status = 'active'",
                    (r.get("question"), r.get("hint"),
                     json.dumps(r.get("options") or [], ensure_ascii=False),
                     r.get("correct_index"), r.get("chart"), r.get("explanation"),
                     r.get("detail"), r.get("answer_value"), r.get("range_min"),
                     r.get("range_max"), r.get("source_ref"), r["content_hash"]))
                n += cur.rowcount
        return n
