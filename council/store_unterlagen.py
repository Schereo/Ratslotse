"""Unterlagen: Steckbriefe je Dokument und die Unterlagen eines Punkts über
alle Stationen (docs/plan-vorlagen-aufbereiten.md, § 3.1, PR 6).

Alles hängt an der getfile-Kennung (``document_id``) — Vorlagen-PDF,
Vorlagen-Anlage und Punkt-Anlage gleichermaßen. ``council_agenda_attachments``
wird bei jedem Abgleich neu geschrieben; was am Dokument hängen bleiben soll,
steht deshalb hier in ``council_documents``.
"""
from __future__ import annotations

import json
from datetime import datetime, UTC

from council.kontaktdaten import maskieren
from council.store_basis import StoreBasis


class UnterlagenMixin(StoreBasis):

    def save_document_profile(self, document_id: int, doc_type: str, *, applicants: list[str] | None = None,
                              n_pages: int | None = None, is_scan: bool = False,
                              page_offsets: list[int] | None = None, text_hash: str | None = None) -> None:
        with self._conn:
            self._conn.execute(
                "INSERT INTO council_documents (document_id, doc_type, applicants, n_pages, is_scan, "
                "page_offsets, text_hash, classified_at) VALUES (?, ?, ?, ?, ?, ?, ?, ?) "
                "ON CONFLICT(document_id) DO UPDATE SET doc_type = excluded.doc_type, "
                "applicants = excluded.applicants, n_pages = COALESCE(excluded.n_pages, n_pages), "
                "is_scan = excluded.is_scan, "
                "page_offsets = COALESCE(excluded.page_offsets, page_offsets), "
                "text_hash = COALESCE(excluded.text_hash, text_hash), classified_at = excluded.classified_at",
                (int(document_id), doc_type, json.dumps(applicants or [], ensure_ascii=False), n_pages,
                 int(bool(is_scan)), json.dumps(page_offsets) if page_offsets else None, text_hash,
                 datetime.now(UTC).isoformat(timespec="seconds")))

    def save_document_structure(self, document_id: int, structure: object) -> None:
        """Ergebnis eines Speziallesers (Synopse) am Dokument ablegen."""
        with self._conn:
            self._conn.execute("UPDATE council_documents SET structure = ? WHERE document_id = ?",
                               (json.dumps(structure, ensure_ascii=False), int(document_id)))

    def document_profiles(self, ids: list[int]) -> dict[int, dict]:
        ids = sorted({int(i) for i in ids if i})
        if not ids:
            return {}
        ph = ",".join("?" * len(ids))
        out = {}
        for r in self._conn.execute(f"SELECT * FROM council_documents WHERE document_id IN ({ph})", ids):
            d = dict(r)
            d["applicants"] = json.loads(d["applicants"] or "[]")
            d["page_offsets"] = json.loads(d["page_offsets"]) if d["page_offsets"] else None
            d["structure"] = json.loads(d["structure"]) if d.get("structure") else None
            out[d["document_id"]] = d
        return out

    def document_texts(self, ids: list[int]) -> dict[int, str]:
        """Return stored raw text per ``document_id`` from templates, template
        attachments, or agenda attachments. First non-empty text wins; only
        document IDs with text are included."""
        clean = sorted({int(i) for i in ids if i})
        if not clean:
            return {}
        out: dict[int, str] = {}
        for i in range(0, len(clean), 400):
            batch = clean[i:i + 400]
            ph = ",".join("?" * len(batch))
            for sql in (
                f"SELECT document_id, raw_text FROM council_templates "  # noqa: S608
                f"WHERE document_id IN ({ph}) AND raw_text IS NOT NULL AND raw_text != '' ORDER BY kvonr DESC",
                f"SELECT document_id, raw_text FROM council_attachments "  # noqa: S608
                f"WHERE document_id IN ({ph}) AND raw_text IS NOT NULL AND raw_text != ''",
                f"SELECT document_id, raw_text FROM council_agenda_attachments "  # noqa: S608
                f"WHERE document_id IN ({ph}) AND raw_text IS NOT NULL AND raw_text != '' ORDER BY id DESC",
            ):
                for r in self._conn.execute(sql, batch):
                    did = int(r["document_id"])
                    text = r["raw_text"]
                    if did not in out and text and text.strip():
                        out[did] = text
        return out

    def templates_with_title_words(self, words: list[str]) -> list[dict]:
        """Return ``kvonr, template_number, document_id, title`` for templates whose
        title contains all given words (cheap SQL pre-filter for predecessor lookup)."""
        clean = [w.strip() for w in words if w and w.strip()]
        if not clean:
            return []
        conds = " AND ".join("title LIKE ?" for _ in clean)
        params = [f"%{w}%" for w in clean]
        rows = self._conn.execute(
            f"SELECT kvonr, template_number, document_id, title FROM council_templates "  # noqa: S608
            f"WHERE {conds} AND template_number IS NOT NULL ORDER BY kvonr DESC",
            params,
        ).fetchall()
        return [dict(r) for r in rows]

    def punkt_anlagen_ohne_text(self, seit: str, bis: str | None = None) -> list[dict]:
        """Punkt-Anlagen kommender und jüngster Sitzungen, deren Text noch nie
        geladen wurde (``raw_text IS NULL``; ``""`` heißt „geladen, aber Scan").
        Mit ``bis`` nur bis zu diesem Tag, die frühesten zuerst — für den
        Nachholer des Dossier-Laufs, dem der Sitzungstag am dringendsten ist."""
        grenze, folge = ("AND s.session_date <= ? ", "ASC") if bis else ("", "DESC")
        return [dict(r) for r in self._conn.execute(
            "SELECT DISTINCT aa.document_id, aa.label, aa.url FROM council_agenda_attachments aa "
            "JOIN council_sessions s ON s.ksinr = aa.ksinr "
            f"WHERE s.session_date >= ? {grenze}AND aa.raw_text IS NULL AND aa.document_id IS NOT NULL "
            f"AND aa.label != 'Vorlage' ORDER BY s.session_date {folge}", (seit, bis) if bis else (seit,))]

    def session_documents_without_text(self, ksinr: int) -> list[dict]:
        """The same for one session, whatever its date — for the sessions
        ``council/session_refresh.py`` reads again. Not the ones already read
        at their template (three in five): every reader looks there first."""
        return [dict(r) for r in self._conn.execute(
            "SELECT DISTINCT document_id, label, url FROM council_agenda_attachments aa "
            "WHERE ksinr = ? AND raw_text IS NULL AND document_id IS NOT NULL AND label != 'Vorlage' "
            "AND NOT EXISTS (SELECT 1 FROM council_attachments t WHERE t.document_id = aa.document_id "
            "AND t.status IN ('ok', 'empty')) ORDER BY id", (ksinr,))]

    def set_punkt_anlagentext(self, url: str, text: str) -> str:
        """Den Text einer Punkt-Anlage setzen — an jeder Zeile mit dieser URL.
        ``save_session`` übernimmt ihn beim nächsten Abgleich (je URL).

        Returns what is stored: of a resident's question only subject and
        questions, never who asks (``council/citizen_questions.py``)."""
        from council import citizen_questions as cq  # noqa: PLC0415

        with self._conn:
            if any(cq.is_question(r["label"]) for r in self._conn.execute(
                    "SELECT label FROM council_agenda_attachments WHERE url = ?", (url,))):
                text = cq.without_sender(text)
            self._conn.execute("UPDATE council_agenda_attachments SET raw_text = ? WHERE url = ?", (text, url))
        return text

    def _question_texts_without_sender(self) -> None:
        """The same for the texts stored before 12/2026 — once."""
        from council import citizen_questions as cq  # noqa: PLC0415

        mark = "question_texts_without_sender"
        if self._conn.execute("SELECT 1 FROM council_migration_marks WHERE marke = ?", (mark,)).fetchone():
            return
        rows: list = []
        if "raw_text" in {r[1] for r in self._conn.execute("PRAGMA table_info(council_agenda_attachments)")}:
            rows = [(cq.without_sender(r["raw_text"]), r["id"]) for r in self._conn.execute(
                "SELECT id, label, raw_text FROM council_agenda_attachments "
                "WHERE label LIKE 'Einwohnerfrage%' AND raw_text != ''") if cq.is_question(r["label"])]
        with self._conn:
            if rows:
                self._conn.executemany("UPDATE council_agenda_attachments SET raw_text = ? WHERE id = ?", rows)
            self._conn.execute("INSERT OR REPLACE INTO council_migration_marks (marke, gesetzt_am) "
                               "VALUES (?, datetime('now'))", (mark,))

    def _labelled_questions(self, ksinr: int, item_number: str, files: list[dict]) -> list[dict]:
        """The files of a question time, named by subject (council/citizen_questions.py)."""
        from council import citizen_questions  # noqa: PLC0415

        return citizen_questions.label_questions(files, {
            r["url"]: r["raw_text"] for r in self._conn.execute(
                "SELECT url, raw_text FROM council_agenda_attachments WHERE ksinr = ? AND item_number = ?",
                (ksinr, item_number))})

    def item_documents(self, ksinr: int, item_number: str) -> list[dict]:
        """Alle Unterlagen eines Punkts über alle Stationen seiner Vorlage:
        das Vorlagen-PDF, die Anlagen an der Vorlage und an jedem Punkt, an dem
        sie beraten wird — je Dokument einmal, mit Steckbrief und dem Datum,
        an dem es zuerst an einem Punkt auftauchte."""
        punkt = self._conn.execute(
            "SELECT template_number, title FROM council_agenda_items WHERE ksinr = ? AND item_number = ?",
            (int(ksinr), item_number)).fetchone()
        if not punkt:
            return []
        tn = (punkt["template_number"] or "").strip()
        from council.citizen_questions import QUESTION_TIME_RE  # noqa: PLC0415

        # What residents ask is no motion, even where it quotes one: the stored
        # profile says „motion" for a question about „Beschlussantrag der Gruppe …".
        questions = bool(QUESTION_TIME_RE.search(punkt["title"] or ""))
        docs: dict[int, dict] = {}

        def merke(did: int | None, label: str | None, url: str | None, quelle: str, datum: str | None = None) -> None:
            if not did:
                return
            d = docs.setdefault(int(did), {"document_id": int(did), "label": label or "Dokument",
                                           "url": url, "source": quelle, "first_seen": datum})
            if datum and (not d["first_seen"] or datum < d["first_seen"]):
                d["first_seen"] = datum

        if tn:
            base = "/".join(tn.split("/")[:2])
            v = self._conn.execute(
                "SELECT kvonr, document_id, document_url FROM council_templates WHERE template_number IN (?, ?) "
                "ORDER BY (template_number = ?) DESC, kvonr DESC LIMIT 1", (tn, base, tn)).fetchone()
            if v:
                merke(v["document_id"], f"Vorlage {tn}", v["document_url"], "template")
                for a in self._conn.execute(
                        "SELECT document_id, label, url FROM council_attachments WHERE kvonr = ?", (v["kvonr"],)):
                    merke(a["document_id"], a["label"], a["url"], "template_attachment")
            stationen = self._conn.execute(
                "SELECT aa.document_id, aa.label, aa.url, s.session_date FROM council_agenda_attachments aa "
                "JOIN council_agenda_items a ON a.ksinr = aa.ksinr AND a.item_number = aa.item_number "
                "JOIN council_sessions s ON s.ksinr = aa.ksinr WHERE a.template_number = ?", (tn,)).fetchall()
        else:
            stationen = self._conn.execute(
                "SELECT aa.document_id, aa.label, aa.url, s.session_date FROM council_agenda_attachments aa "
                "JOIN council_sessions s ON s.ksinr = aa.ksinr WHERE aa.ksinr = ? AND aa.item_number = ?",
                (int(ksinr), item_number)).fetchall()
        if questions:
            stationen = self._labelled_questions(int(ksinr), item_number, [dict(a) for a in stationen])
        for a in stationen:
            # Die Punkt-Anlage „Vorlage" ist das Vorlagen-PDF selbst (498 von 504).
            if a["label"] == "Vorlage" and tn:
                continue
            merke(a["document_id"], a["label"], a["url"], "item_attachment", a["session_date"])
        steckbriefe = self.document_profiles(list(docs))
        from council import document_types, motions  # noqa: PLC0415

        out, labels = [], set()
        # An der Vorlage zuerst: Dasselbe Dokument liegt oft unter zwei Kennungen
        # an Vorlage und Punkt („Anlage Geschäftsordnung"); gleiches Label heißt
        # dann ein Eintrag.
        for did, d in sorted(docs.items(), key=lambda kv: kv[1]["source"] != "template_attachment"):
            schluessel = " ".join((d["label"] or "").lower().split())
            if d["source"] != "template" and schluessel in labels:
                continue
            labels.add(schluessel)
            sb = steckbriefe.get(did) or {}
            art = "template" if d["source"] == "template" else (sb.get("doc_type") or document_types.classify(d["label"]))
            if art == "other":
                # The profile keeps what the rules knew when the document came in.
                art = document_types.classify(d["label"])
            if art in ("motion", "amendment", "report_request") and document_types.is_reply(d["label"]):
                art = "statement"
            if questions:
                art, absender = "other", []
            elif art == "report_request":
                absender = motions.inquirers(d["label"], self._dokument_text(did)[0])
            elif art in ("motion", "amendment"):
                # Read from the text each time, not from the stored extract: the
                # rule was corrected twice in 12/2026, and the stored senders
                # stayed wrong („Piraten" for the group Zukunft Oldenburg).
                own = punkt["title"] if art == "motion" else None
                absender = motions.applicants(d["label"], self._dokument_text(did)[0], own)
                if not absender and not motions.ADVISORY_RE.search(own or ""):
                    absender = sb.get("applicants") or []
            elif art in ("template", "plan") or document_types.is_reply(d["label"]):
                # The answer of the administration names whom it answers, and
                # the „Lageplan Grüne Straße" is not by the Greens.
                absender = []
            else:
                # The profile holds every party on the first pages; without
                # one the text is not worth reading.
                absender = motions.sender(d["label"], self._dokument_text(did)[0] if sb.get("applicants") else None)
            out.append({**d, "doc_type": art, "applicants": absender,
                        "n_pages": sb.get("n_pages"), "is_scan": bool(sb.get("is_scan"))})
        out.sort(key=lambda d: (document_types.rank(d["doc_type"]), d["first_seen"] or "", d["label"]))
        return out

    # ---- Antrags-Auszüge (council/motions.py, PR 9) ------------------------

    def motion_extract(self, document_id: int) -> dict | None:
        r = self._conn.execute("SELECT * FROM motion_extracts WHERE document_id = ?", (int(document_id),)).fetchone()
        if not r:
            return None
        d = dict(r)
        d["payload"] = json.loads(d["payload"]) if d["payload"] else None
        return d

    def save_motion_extract(self, document_id: int, *, base_subject_key: str | None, base_hash: str | None,
                            text_hash: str, status: str, payload: dict | None, prompt_version: int,
                            model: str | None, cost_usd: float | None) -> None:
        with self._conn:
            self._conn.execute(
                "INSERT OR REPLACE INTO motion_extracts (document_id, base_subject_key, base_hash, text_hash, "
                "status, payload, prompt_version, model, cost_usd, created_at) VALUES (?,?,?,?,?,?,?,?,?,?)",
                (int(document_id), base_subject_key, base_hash, text_hash, status,
                 json.dumps(payload, ensure_ascii=False) if payload is not None else None, prompt_version,
                 model, cost_usd, datetime.now(UTC).isoformat(timespec="seconds")))

    def _dokument_text(self, document_id: int) -> tuple[str | None, str | None, str | None]:
        """(Text, Label, URL) eines Dokuments — an der Vorlage oder am Punkt."""
        r = self._conn.execute(
            "SELECT raw_text, label, url FROM council_attachments WHERE document_id = ? AND raw_text IS NOT NULL "
            "AND raw_text != ''", (int(document_id),)).fetchone() or self._conn.execute(
            "SELECT raw_text, label, url FROM council_agenda_attachments WHERE document_id = ? "
            "AND raw_text IS NOT NULL AND raw_text != '' LIMIT 1", (int(document_id),)).fetchone()
        return (r["raw_text"], r["label"], r["url"]) if r else (None, None, None)

    def readable_attachment(self, document_id: int) -> dict | None:
        """One attachment with its full text and the template it belongs to —
        at the template or directly at the agenda item. ``None`` without a
        stored text: a scan, or a PDF nobody has loaded yet."""
        r = self._conn.execute(
            "SELECT a.document_id, a.label, a.url, a.raw_text, a.n_pages, v.template_number, "
            "v.title AS template_title FROM council_attachments a "
            "LEFT JOIN council_templates v ON v.kvonr = a.kvonr "
            "WHERE a.document_id = ? AND a.raw_text IS NOT NULL AND a.raw_text != ''",
            (int(document_id),)).fetchone() or self._conn.execute(
            "SELECT document_id, label, url, raw_text, NULL AS n_pages, NULL AS template_number, "
            "NULL AS template_title FROM council_agenda_attachments "
            "WHERE document_id = ? AND raw_text IS NOT NULL AND raw_text != '' "
            "AND upper(item_number) NOT LIKE 'N%' LIMIT 1",  # N: closed part of the agenda
            (int(document_id),)).fetchone()
        return dict(r) if r else None

    #: So viel Seitentext geht höchstens in den Prompt — eine Seite ist selten
    #: länger; eine Planlegende oder Tabelle soll den Rest nicht verdrängen.
    SEITE_MAX = 6000

    def document_page(self, document_id: int, page: int | None) -> dict | None:
        """Eine Stelle in einer Unterlage, auf die eine Notiz verweist und zu
        der jemand fragt (Tims Wunsch 23.11.2026: Notiz-Verweise, über die man
        mit „Frag den Rat“ sprechen kann).

        Vorlagen-PDF, Anlage (an der Vorlage oder am Punkt) oder Protokoll —
        alle hängen an der getfile-Kennung. Die Seite entsteht aus den
        gespeicherten Seitenanfängen (``council_documents.page_offsets``, bei
        Protokollen in der eigenen Spalte). ``text`` ist ``None``, wenn es
        keinen gibt (Scan, noch nicht geladen); ``whole`` sagt, dass die
        Seitengrenzen fehlen und der Anfang der ganzen Unterlage drinsteht.
        ``None`` nur, wenn die Kennung keine bekannte Unterlage ist."""
        from council import evidence  # noqa: PLC0415

        did = int(document_id)
        text = label = url = None
        offsets: list[int] | None = None
        kind = "attachment"
        prot = self._conn.execute(
            "SELECT raw_text, page_offsets, document_url, protocol_nr FROM council_protocols "
            "WHERE document_id = ? LIMIT 1", (did,)).fetchone()
        if prot:
            kind, text, url = "protocol", prot["raw_text"], prot["document_url"]
            label = f"Protokoll {prot['protocol_nr']}" if prot["protocol_nr"] else "Protokoll"
            offsets = json.loads(prot["page_offsets"]) if prot["page_offsets"] else None
        else:
            v = self._conn.execute(
                "SELECT template_number, raw_text, document_url FROM council_templates WHERE document_id = ? "
                "ORDER BY kvonr DESC LIMIT 1", (did,)).fetchone()
            if v:
                kind, text, url = "template", v["raw_text"], v["document_url"]
                label = f"Vorlage {v['template_number']}" if v["template_number"] else "Vorlage"
            else:
                text, label, url = self._dokument_text(did)
                if not label:
                    r = self._conn.execute(
                        "SELECT label, url FROM council_attachments WHERE document_id = ? UNION ALL "
                        "SELECT label, url FROM council_agenda_attachments WHERE document_id = ? LIMIT 1",
                        (did, did)).fetchone()
                    if not r:
                        return None
                    label, url = r["label"], r["url"]
            offsets = (self.document_profiles([did]).get(did) or {}).get("page_offsets")
        if not (text or "").strip():
            text = None
        seiten = evidence.pages_from_offsets(text, offsets) if text else None
        out: dict = {"document_id": did, "kind": kind, "label": label or "Unterlage", "url": url,
                     "page": page, "n_pages": len(seiten) if seiten else None, "text": None, "whole": False}
        if not text:
            return out
        # Phone numbers and e-mail addresses stay in the stored text but do not
        # leave it, as in the search index (council/kontaktdaten.py).
        if page and seiten:
            if 1 <= page <= len(seiten):
                out["text"] = maskieren(seiten[page - 1]).strip()[:self.SEITE_MAX] or None
            return out
        # Ohne Seite (oder ohne Seitengrenzen): der Anfang der ganzen Unterlage.
        out["text"] = maskieren(text).strip()[:self.SEITE_MAX]
        out["whole"] = True
        return out

    def document_source(self, document_id: int) -> dict | None:
        """Adresse und (falls bekannt) Seitenzahl einer Unterlage — für die
        Seitenbilder (``council/page_images.py``). Nur, was in den eigenen
        Tabellen steht: Die Vorschau holt nie eine Adresse vom Client."""
        did = int(document_id)
        r = self._conn.execute(
            "SELECT document_url AS url FROM council_protocols WHERE document_id = ? UNION ALL "
            "SELECT document_url FROM council_templates WHERE document_id = ? UNION ALL "
            "SELECT url FROM council_attachments WHERE document_id = ? UNION ALL "
            "SELECT url FROM council_agenda_attachments WHERE document_id = ? LIMIT 1",
            (did, did, did, did)).fetchone()
        if not r or not r["url"]:
            return None
        n = (self.document_profiles([did]).get(did) or {}).get("n_pages")
        return {"document_id": did, "url": r["url"], "n_pages": n}

    def motion_material(self, document_id: int, ksinr: int, item_number: str) -> dict | None:
        """Was ``motions.extract`` braucht: Antrag, Vorlage des Punkts (mit
        Seiten), Regelwerke am Punkt (für §-Anker). ``None`` ohne Antragstext."""
        from council import evidence  # noqa: PLC0415

        text, label, url = self._dokument_text(document_id)
        if not text:
            return None
        sb = self.document_profiles([document_id]).get(int(document_id)) or {}
        motion = {"document_id": int(document_id), "label": label, "url": url, "text": text,
                  "pages": evidence.pages_from_offsets(text, sb.get("page_offsets"))}
        punkt = self._conn.execute(
            "SELECT template_number FROM council_agenda_items WHERE ksinr = ? AND item_number = ?",
            (int(ksinr), item_number)).fetchone()
        tn = (punkt["template_number"] or "").strip() if punkt else ""
        template = None
        if tn:
            v = self.get_vorlage_by_nr(tn)
            if v and v.get("status") == "ok":
                off = (self.document_profiles([v["document_id"]]).get(v["document_id"]) or {}).get("page_offsets") \
                    if v.get("document_id") else None
                template = {"template_number": tn, "document_id": v.get("document_id"),
                            "proposed_decision": v.get("proposed_decision"), "raw_text": v.get("raw_text"),
                            "pages": evidence.pages_from_offsets(v.get("raw_text") or "", off)}
        statutes = []
        for d in self.item_documents(int(ksinr), item_number):
            if d["doc_type"] in ("statute", "synopsis") and d["document_id"] != int(document_id):
                st_text, st_label, _ = self._dokument_text(d["document_id"])
                if st_text:
                    off = (self.document_profiles([d["document_id"]]).get(d["document_id"]) or {}).get("page_offsets")
                    statutes.append({"document_id": d["document_id"], "label": st_label, "text": st_text,
                                     "pages": evidence.pages_from_offsets(st_text, off)})
        return {"motion": motion, "template": template, "statutes": statutes, "item_template": tn or None,
                "base_subject_key": f"tn:{tn}" if tn else f"doc:{document_id}"}

    def antraege_kommender_punkte(self, seit: str, bis: str) -> list[dict]:
        """(ksinr, Punkt, document_id) aller Anträge an Punkten von Sitzungen
        zwischen ``seit`` und ``bis`` — an der Vorlage oder am Punkt."""
        punkte = self._conn.execute(
            "SELECT a.ksinr, a.item_number FROM council_agenda_items a JOIN council_sessions s ON s.ksinr = a.ksinr "
            "WHERE s.session_date BETWEEN ? AND ? AND a.is_public = 1 ORDER BY s.session_date", (seit, bis)).fetchall()
        out, gesehen = [], set()
        for p in punkte:
            for d in self.item_documents(p["ksinr"], p["item_number"]):
                if d["doc_type"] in ("amendment", "motion") and d["document_id"] not in gesehen:
                    gesehen.add(d["document_id"])
                    out.append({"ksinr": p["ksinr"], "item_number": p["item_number"], "document_id": d["document_id"]})
        return out

    def _subvotes(self, ksinr: int, item_number: str) -> list[dict]:
        import re  # noqa: PLC0415

        nr = re.sub(r"^\D+", "", item_number).strip()
        return [dict(r) | {"factions": json.loads(r["factions"] or "[]")} for r in self._conn.execute(
            "SELECT id, title, factions, outcome FROM council_decisions WHERE ksinr = ? "
            "AND kind = 'subvote' AND parent_item = ?", (int(ksinr), nr))]

    def _amendments_of_later_sessions(self, ksinr: int, item_number: str, docs: list[dict]) -> set[int]:
        """The amendments among ``docs`` (``item_documents``: all stations of the
        template) that only came in for a later session and have no place in the
        count of this one. What an earlier session had before it always stays,
        and so does every case in doubt (``motions.came_later``). The list of
        documents keeps them, marked as added after the session."""
        from council import motions  # noqa: PLC0415

        docs = [d for d in docs if d["doc_type"] == "amendment" and d["first_seen"]]
        if not docs:
            return set()
        punkt = self._conn.execute(
            "SELECT a.template_number, s.session_date FROM council_agenda_items a "
            "JOIN council_sessions s ON s.ksinr = a.ksinr WHERE a.ksinr = ? AND a.item_number = ?",
            (int(ksinr), item_number)).fetchone()
        later = [d for d in docs if d["first_seen"] > punkt["session_date"]]
        if not later:
            return set()

        def name(label: str | None) -> str:
            return " ".join((label or "").lower().split())

        # The same paper gets a new number at every station, and ``docs`` keeps
        # one of them: if this session had one of that name, it had this one.
        had = {name(r["label"]) for r in self._conn.execute(
            "SELECT aa.label FROM council_agenda_attachments aa "
            "JOIN council_agenda_items a ON a.ksinr = aa.ksinr AND a.item_number = aa.item_number "
            "JOIN council_sessions s ON s.ksinr = aa.ksinr WHERE a.template_number = ? AND s.session_date <= ?",
            (punkt["template_number"], punkt["session_date"]))}
        subs = self._subvotes(ksinr, item_number)
        return {d["document_id"] for d in later if name(d["label"]) not in had and motions.came_later(
            self._dokument_text(d["document_id"])[0], d["applicants"], punkt["session_date"], d["first_seen"], subs)}

    def item_amendments(self, ksinr: int, item_number: str) -> list[dict]:
        """Die gelesenen Anträge eines Punkts für die Anzeige (Plan § 6.1,
        Punkt 3): je Antrag Antragsteller, Ziel, Muster, alt/neu, Wortdiff,
        Bedeutung, Begründung, die Nummer in der Gegenlese-Liste — und nach dem
        Protokoll das Ergebnis der Teilabstimmung, wenn sie sich eindeutig
        zuordnen lässt."""
        from council import motions  # noqa: PLC0415

        docs = [d for d in self.item_documents(int(ksinr), item_number) if d.get("url")]
        later = self._amendments_of_later_sessions(ksinr, item_number, docs)
        nummer = {d["document_id"]: n for n, d in enumerate(docs, 1)}
        punkt = self._conn.execute("SELECT template_number, title FROM council_agenda_items WHERE ksinr = ? "
                                   "AND item_number = ?", (int(ksinr), item_number)).fetchone()
        tn = (punkt["template_number"] or "").strip() if punkt else ""
        subs = None
        out = []
        for d in docs:
            if d["doc_type"] not in ("amendment", "motion") or d["document_id"] in later:
                continue
            ex = self.motion_extract(d["document_id"])
            p = (ex or {}).get("payload") if ex and ex.get("status") == "ok" else None
            alone = d["doc_type"] == "motion" and motions.ADVISORY_RE.search((punkt["title"] if punkt else "") or "")
            eintrag = {"document_id": d["document_id"], "list_no": nummer[d["document_id"]], "label": d["label"],
                       "url": d["url"], "doc_type": d["doc_type"],
                       "applicants": d["applicants"] or (not alone and (p or {}).get("applicants")) or [],
                       "read": p is not None, "outcome": None, "decision_id": None}
            if p:
                for k in ("target", "pattern", "before", "after", "diff", "meaning", "reason", "base_template", "base_missing"):
                    eintrag[k] = p.get(k)
                # The model only knows that IT had no older wording; the motion or
                # statute to be changed is often in the same list (27 of 36).
                eintrag["base_missing"] = bool(p.get("base_missing")) and not any(
                    o["doc_type"] in ("motion", "statute", "synopsis") for o in docs
                    if o["document_id"] != d["document_id"])
                text = self._dokument_text(d["document_id"])[0]
                if text:
                    # Without a model, so always by today's rule.
                    eintrag["wording"] = motions.wording(text)
                    eintrag["base_template"] = motions.base_reference(text, tn)
            # Nur ÄNDERUNGSanträge haben eine eigene Teilabstimmung: Über einen
            # Hauptantrag stimmt die Hauptabstimmung ab, die Teilabstimmungen an
            # seinem Punkt sind die Änderungen der anderen (13.11.2026: drei
            # Fehlzuordnungen von 30, eval/run_zuordnung.py).
            if p and d["doc_type"] == "amendment":
                if subs is None:
                    subs = self._subvotes(ksinr, item_number)
                treffer = motions.match_subvote({"applicants": eintrag["applicants"], "label": d["label"],
                                                 "target": p.get("target"),
                                                 "meaning": (p.get("meaning") or {}).get("text")}, subs)
                if treffer:
                    sv = next(s for s in subs if s["id"] == treffer)
                    eintrag["outcome"], eintrag["decision_id"] = sv["outcome"], sv["id"]
            out.append(eintrag)
        return out

    def amendment_summary(self, ksinr: int, item_number: str) -> tuple[int, list[str]]:
        """(Zahl der Änderungsanträge, Antragsteller) — für die Karte der Sitzungsseite."""
        n, parteien = 0, []
        docs = self.item_documents(int(ksinr), item_number)
        later = self._amendments_of_later_sessions(ksinr, item_number, docs)
        for d in docs:
            if d["doc_type"] == "amendment" and d["document_id"] not in later:
                n += 1
                for p in d["applicants"]:
                    if p not in parteien:
                        parteien.append(p)
        return n, parteien

    def agenda_item_for_decision(self, ksinr: int, item_number: str | None) -> str | None:
        """„Ö 5" zur Beschluss-Nummer „5" derselben Sitzung."""
        import re  # noqa: PLC0415

        ziel = (item_number or "").strip()
        for r in self._conn.execute("SELECT item_number FROM council_agenda_items WHERE ksinr = ?", (int(ksinr),)):
            if re.sub(r"^\D+", "", r["item_number"]).strip() == ziel:
                return r["item_number"]
        return None
    # ---- Dossier je Vorlage (council/template_dossier.py, PR 12) -----------

    def dossier_material(self, template_number: str) -> dict | None:
        """Vorlage, Form und die Unterlagen aller Stationen — ohne Anträge
        (die haben ihren eigenen Auszug). ``None`` ohne Vorlagentext."""
        from council import dossier_harvest  # noqa: PLC0415

        v = self.get_vorlage_by_nr(template_number)
        if not v or v.get("status") != "ok" or not (v.get("raw_text") or "").strip():
            return None
        punkt = self._conn.execute(
            "SELECT a.ksinr, a.item_number FROM council_agenda_items a JOIN council_sessions s ON s.ksinr = a.ksinr "
            "WHERE a.template_number = ? ORDER BY s.session_date DESC LIMIT 1", (template_number,)).fetchone()
        docs = []
        for d in (self.item_documents(punkt["ksinr"], punkt["item_number"]) if punkt else []):
            if d["doc_type"] in ("template", "amendment", "motion"):
                continue
            text, _, _ = self._dokument_text(d["document_id"])
            sb = self.document_profiles([d["document_id"]]).get(d["document_id"]) or {}
            docs.append({**d, "text": text or "", "page_offsets": sb.get("page_offsets"),
                         "structure": sb.get("structure")})
        docs.sort(key=lambda d: (d["doc_type"], d["document_id"]))   # deterministisch: Prompt-Cache
        return {"template": {**v, "template_number": template_number}, "documents": docs,
                "form": dossier_harvest.form(v.get("title"), v.get("kind"), [d["doc_type"] for d in docs])}

    def template_dossier(self, subject_key: str, sources_hash: str | None = None) -> dict | None:
        """Ein Dossier — zur Quellenlage ``sources_hash`` oder das jüngste fertige."""
        if sources_hash:
            r = self._conn.execute("SELECT * FROM template_dossiers WHERE subject_key = ? AND sources_hash = ?",
                                   (subject_key, sources_hash)).fetchone()
        else:
            r = self._conn.execute("SELECT * FROM template_dossiers WHERE subject_key = ? AND status = 'ok' "
                                   "ORDER BY created_at DESC LIMIT 1", (subject_key,)).fetchone()
        if not r:
            return None
        d = dict(r)
        d["payload"] = json.loads(d["payload"]) if d["payload"] else None
        return d

    def dossier_sperren(self, subject_key: str, sources_hash: str) -> bool:
        """Sperre in der Datenbank statt im Prozess (gilt über uvicorn-Worker
        hinweg): ``True``, wenn dieser Aufrufer erzeugen darf."""
        jetzt = datetime.now(UTC).isoformat(timespec="seconds")
        with self._conn:
            r = self._conn.execute("SELECT status, started_at FROM template_dossiers WHERE subject_key = ? "
                                   "AND sources_hash = ?", (subject_key, sources_hash)).fetchone()
            if r and r["status"] == "running" and r["started_at"] and r["started_at"] > \
                    datetime.fromtimestamp(datetime.now(UTC).timestamp() - 300, UTC).isoformat(timespec="seconds"):
                return False
            self._conn.execute(
                "INSERT INTO template_dossiers (subject_key, sources_hash, prompt_version, status, started_at, created_at) "
                "VALUES (?, ?, 0, 'running', ?, ?) ON CONFLICT(subject_key, sources_hash) DO UPDATE SET "
                "status = 'running', started_at = excluded.started_at", (subject_key, sources_hash, jetzt, jetzt))
        return True

    def save_template_dossier(self, subject_key: str, sources_hash: str, *, status: str, form: str | None,
                              payload: dict | None, model: str | None, cost_usd: float | None,
                              prompt_version: int) -> None:
        jetzt = datetime.now(UTC).isoformat(timespec="seconds")
        with self._conn:
            self._conn.execute(
                "INSERT INTO template_dossiers (subject_key, sources_hash, prompt_version, model, form, status, "
                "payload, cost_usd, created_at) VALUES (?,?,?,?,?,?,?,?,?) ON CONFLICT(subject_key, sources_hash) "
                "DO UPDATE SET prompt_version = excluded.prompt_version, model = excluded.model, form = excluded.form, "
                "status = excluded.status, payload = excluded.payload, cost_usd = excluded.cost_usd, "
                "created_at = excluded.created_at",
                (subject_key, sources_hash, prompt_version, model, form, status,
                 json.dumps(payload, ensure_ascii=False) if payload is not None else None, cost_usd, jetzt))

    # --- Fachwörter aus der Vorlage (council/vorlage_begriffe.py) --------------------

    def terms_material(self, template_number: str) -> dict | None:
        """Was die Begriffssuche liest: die Lesetexte der Punkt-Seite (jüngste
        Station der Vorlage, wie die Seite sie zeigt) und der Vorlagentext als
        Hintergrund. ``None`` ohne Vorlagentext oder ohne Punkt."""
        from council import seitenbegriffe  # noqa: PLC0415

        v = self.get_vorlage_by_nr(template_number)
        if not v or v.get("status") != "ok" or not (v.get("raw_text") or "").strip():
            return None
        r = self._conn.execute(
            "SELECT a.ksinr, a.item_number FROM council_agenda_items a JOIN council_sessions s ON s.ksinr = a.ksinr "
            "WHERE a.template_number = ? AND a.is_public = 1 ORDER BY s.session_date DESC LIMIT 1",
            (template_number,)).fetchone()
        punkt = self.session_item(r["ksinr"], r["item_number"]) if r else None
        if not punkt:
            return None
        dossier = self.item_dossier_view(r["ksinr"], r["item_number"])
        if dossier:
            punkt["dossier"] = dossier
        antraege = self.item_amendments(r["ksinr"], r["item_number"])
        if antraege:
            punkt["amendments"] = antraege
        texte = seitenbegriffe.item_texts(punkt)
        if not texte:
            return None
        return {"title": punkt["item"].get("title") or v.get("title") or "", "texts": texte,
                "template_text": v["raw_text"]}

    def template_terms(self, template_number: str) -> dict | None:
        r = self._conn.execute("SELECT * FROM template_terms WHERE template_number = ?", (template_number,)).fetchone()
        if not r:
            return None
        d = dict(r)
        d["payload"] = json.loads(d["payload"]) if d["payload"] else None
        return d

    def template_terms_for(self, template_numbers: list[str]) -> dict[str, list[dict]]:
        """Die geprüften Begriffe mehrerer Vorlagen auf einmal (Sitzungsseite):
        Vorlagennummer → Begriffe; nur Vorlagen, die welche haben."""
        nummern = sorted({n for n in template_numbers if n})
        aus: dict[str, list[dict]] = {}
        for i in range(0, len(nummern), 400):
            teil = nummern[i:i + 400]
            for r in self._conn.execute(
                    f"SELECT template_number, payload FROM template_terms WHERE status = 'ok' "  # noqa: S608 — nur Platzhalter
                    f"AND template_number IN ({','.join('?' * len(teil))})", teil):
                begriffe = (json.loads(r["payload"]) if r["payload"] else {}).get("terms") or []
                if begriffe:
                    aus[r["template_number"]] = begriffe
        return aus

    def save_template_terms(self, template_number: str, sources_hash: str, *, status: str, payload: dict | None,
                            model: str | None, verify_model: str | None, cost_usd: float | None,
                            prompt_version: int) -> None:
        with self._conn:
            self._conn.execute(
                "INSERT OR REPLACE INTO template_terms (template_number, sources_hash, prompt_version, model, "
                "verify_model, status, payload, cost_usd, created_at) VALUES (?,?,?,?,?,?,?,?,?)",
                (template_number, sources_hash, prompt_version, model, verify_model, status,
                 json.dumps(payload, ensure_ascii=False) if payload is not None else None, cost_usd,
                 datetime.now(UTC).isoformat(timespec="seconds")))

    # --- Wahlprogramme zum Tagesordnungspunkt (council/programm_bezug.py) ----------

    def program_vectors(self, slug: str, text_hash: str):
        """Die Einbettungen der Abschnitte eines Programms (N × dim, float32)
        — ``None``, wenn es sie zu diesem Stand der Programmdatei nicht gibt."""
        import numpy as np  # noqa: PLC0415 — nur im Stapellauf

        r = self._conn.execute("SELECT n, vectors FROM program_vectors WHERE slug = ? AND text_hash = ?",
                               (slug, text_hash)).fetchone()
        return np.frombuffer(r["vectors"], dtype="float32").reshape(r["n"], -1) if r and r["n"] else None

    def save_program_vectors(self, slug: str, text_hash: str, vectors) -> None:
        with self._conn:
            self._conn.execute("INSERT OR REPLACE INTO program_vectors (slug, text_hash, n, vectors) VALUES (?,?,?,?)",
                               (slug, text_hash, int(len(vectors)), vectors.astype("float32").tobytes()))

    def program_stances(self, template_number: str) -> dict | None:
        r = self._conn.execute("SELECT * FROM template_program_stances WHERE template_number = ?",
                               (template_number,)).fetchone()
        if not r:
            return None
        d = dict(r)
        d["payload"] = json.loads(d["payload"]) if d["payload"] else None
        return d

    def save_program_stances(self, template_number: str, sources_hash: str, *, status: str, payload: dict | None,
                             model: str | None, verify_model: str | None, cost_usd: float | None,
                             prompt_version: int) -> None:
        with self._conn:
            self._conn.execute(
                "INSERT OR REPLACE INTO template_program_stances (template_number, sources_hash, prompt_version, "
                "model, verify_model, status, payload, cost_usd, created_at) VALUES (?,?,?,?,?,?,?,?,?)",
                (template_number, sources_hash, prompt_version, model, verify_model, status,
                 json.dumps(payload, ensure_ascii=False) if payload is not None else None, cost_usd,
                 datetime.now(UTC).isoformat(timespec="seconds")))

    # ---- Was der Haushaltsentwurf zeigt (council/budget_findings.py) -------

    def budget_reports(self, since: str | None = None, until: str | None = None) -> list[dict]:
        """Anlagen mit „Vorbericht“ im Namen — an Vorlagen und an Punkten, je
        Dokument einmal, mit dem Titel der Vorlage bzw. des Punkts (daraus das
        Haushaltsjahr). Mit ``since``/``until`` nur die an Punkten in diesem
        Zeitraum (über die Vorlage auch an ihren anderen Stationen)."""
        period = "" if since is None else " AND s.session_date BETWEEN ? AND ?"
        params: tuple = () if since is None else (since, until or "9999-12-31")
        rows = self._conn.execute(
            "SELECT aa.document_id, aa.label, aa.url, a.title, a.template_number, MAX(s.session_date) AS session_date "
            "FROM council_agenda_attachments aa JOIN council_agenda_items a "
            "ON a.ksinr = aa.ksinr AND a.item_number = aa.item_number JOIN council_sessions s ON s.ksinr = aa.ksinr "
            f"WHERE aa.label LIKE '%Vorbericht%' AND aa.document_id IS NOT NULL{period} GROUP BY aa.document_id "
            "UNION ALL "
            "SELECT ca.document_id, ca.label, ca.url, t.title, t.template_number, MAX(s.session_date) "
            "FROM council_attachments ca JOIN council_templates t ON t.kvonr = ca.kvonr "
            "LEFT JOIN council_agenda_items a ON a.template_number = t.template_number "
            "LEFT JOIN council_sessions s ON s.ksinr = a.ksinr "
            f"WHERE ca.label LIKE '%Vorbericht%' AND ca.document_id IS NOT NULL{period} GROUP BY ca.document_id "
            "ORDER BY session_date DESC", params + params).fetchall()
        profiles = self.document_profiles([int(r["document_id"]) for r in rows])
        out: dict[int, dict] = {}
        for r in rows:
            did = int(r["document_id"])
            out.setdefault(did, {**dict(r), "n_pages": (profiles.get(did) or {}).get("n_pages")})
        return list(out.values())

    def budget_draft_findings(self, document_id: int) -> dict | None:
        r = self._conn.execute("SELECT * FROM budget_draft_findings WHERE document_id = ?",
                               (int(document_id),)).fetchone()
        if not r:
            return None
        d = dict(r)
        d["payload"] = json.loads(d["payload"]) if d["payload"] else None
        return d

    def save_budget_draft_findings(self, document_id: int, sources_hash: str, *, status: str, payload: dict | None,
                                   model: str | None, verify_model: str | None, cost_usd: float | None,
                                   prompt_version: int) -> None:
        with self._conn:
            self._conn.execute(
                "INSERT OR REPLACE INTO budget_draft_findings (document_id, sources_hash, prompt_version, model, "
                "verify_model, status, payload, cost_usd, created_at) VALUES (?,?,?,?,?,?,?,?,?)",
                (int(document_id), sources_hash, prompt_version, model, verify_model, status,
                 json.dumps(payload, ensure_ascii=False) if payload is not None else None, cost_usd,
                 datetime.now(UTC).isoformat(timespec="seconds")))

    def budget_report_items(self, since: str, until: str) -> list[dict]:
        """Punkte mit einem Vorbericht unter den Unterlagen (am Punkt oder an
        seiner Vorlage), deren Sitzung im Zeitraum liegt — jüngste zuerst. Die
        „Zahl der Woche“ sucht darunter einen Haushaltsentwurf mit Befunden."""
        return [dict(r) for r in self._conn.execute(
            "SELECT DISTINCT a.ksinr, a.item_number, s.session_date, s.committee "
            "FROM council_agenda_items a JOIN council_sessions s ON s.ksinr = a.ksinr "
            "WHERE s.session_date BETWEEN ? AND ? AND a.is_public = 1 AND ("
            " EXISTS (SELECT 1 FROM council_agenda_attachments aa WHERE aa.ksinr = a.ksinr "
            "  AND aa.item_number = a.item_number AND aa.label LIKE '%Vorbericht%')"
            " OR EXISTS (SELECT 1 FROM council_templates t JOIN council_attachments ca ON ca.kvonr = t.kvonr "
            "  WHERE t.template_number = a.template_number AND COALESCE(a.template_number, '') != '' "
            "  AND ca.label LIKE '%Vorbericht%')) "
            "ORDER BY s.session_date DESC", (since, until))]

    def item_budget_findings(self, ksinr: int, item_number: str) -> dict | None:
        """Die Befunde für die Punkt-Seite: aus dem Vorbericht unter den
        Unterlagen des Punkts (auch an einer anderen Station seiner Vorlage)."""
        from council.budget_findings import ABOUT, is_budget_report  # noqa: PLC0415

        for d in self.item_documents(ksinr, item_number):
            if not is_budget_report(d.get("label"), d.get("n_pages")):
                continue
            stored = self.budget_draft_findings(d["document_id"])
            if not stored or stored["status"] != "ok" or not (stored["payload"] or {}).get("findings"):
                continue
            out = {"document_id": d["document_id"], "label": d["label"], "url": d.get("url"),
                   "budget_year": stored["payload"].get("budget_year"), "about": ABOUT,
                   "findings": stored["payload"]["findings"], "created_at": stored["created_at"]}
            if stored["payload"].get("overview"):
                out["overview"] = stored["payload"]["overview"]
            if stored["payload"].get("notice"):
                out["notice"] = stored["payload"]["notice"]
            return out
        return None

    def vorlagen_kommender_sitzungen(self, seit: str, bis: str) -> list[str]:
        return [r[0] for r in self._conn.execute(
            "SELECT DISTINCT a.template_number FROM council_agenda_items a JOIN council_sessions s ON s.ksinr = a.ksinr "
            "WHERE s.session_date BETWEEN ? AND ? AND a.is_public = 1 AND COALESCE(a.template_number, '') != '' "
            "ORDER BY s.session_date", (seit, bis))]

    def item_dossier_view(self, ksinr: int, item_number: str) -> dict | None:
        """Das Dossier für die Punkt-Seite (Plan § 6.1): Abschnitte mit
        Überschrift je Form, jede Aussage mit Beleg — Nummer in der
        Gegenlese-Liste, Dokument, Seite, Sprung ins PDF. Eine vergangene
        Station zeigt das jüngste Dossier bis zum Sitzungstag."""
        from council import template_dossier  # noqa: PLC0415

        r = self._conn.execute(
            "SELECT a.template_number, s.session_date FROM council_agenda_items a JOIN council_sessions s "
            "ON s.ksinr = a.ksinr WHERE a.ksinr = ? AND a.item_number = ?", (int(ksinr), item_number)).fetchone()
        tn = (r["template_number"] or "").strip() if r else ""
        if not tn:
            return None
        from datetime import date as _date  # noqa: PLC0415

        key = f"tn:{tn}"
        if r["session_date"] and r["session_date"] < _date.today().isoformat():
            z = self._conn.execute(
                "SELECT sources_hash FROM template_dossiers WHERE subject_key = ? AND status = 'ok' "
                "AND substr(created_at, 1, 10) <= ? ORDER BY created_at DESC LIMIT 1", (key, r["session_date"])).fetchone()
            d = self.template_dossier(key, z["sources_hash"]) if z else self.template_dossier(key)
            # Der Stand zum Sitzungstag soll keine Unterlage zeigen, die erst
            # danach kam. Wurde dasselbe Material später nur neu GELESEN —
            # Berichte mit eigenem Auftrag, reparierte Ligaturen (11/2026) —,
            # gilt die neuere Lesung; sonst bliebe sie an jeder vergangenen
            # Station unsichtbar. „Dasselbe Material" heißt: dieselben Dokumente.
            if z and d and d.get("payload"):
                def dokumente(pl: dict) -> set:
                    # „material": alle Dokumente, die der Lauf kannte — auch die ohne
                    # Text. Eine Anlage, deren Text erst später geladen wurde, ist
                    # dieselbe Unterlage (Review 23.11.2026). Ältere Dossiers kennen
                    # nur ihre Quellen.
                    if isinstance(pl.get("material"), list):
                        return set(pl["material"])
                    return {q.get("document_id") for q in (pl.get("sources") or {}).values() if isinstance(q, dict)}
                gleich = dokumente(d["payload"])
                for n in self._conn.execute(
                        "SELECT sources_hash, payload FROM template_dossiers WHERE subject_key = ? AND status = 'ok' "
                        "AND created_at > ? AND payload IS NOT NULL ORDER BY created_at DESC",
                        (key, d["created_at"])).fetchall():
                    if dokumente(json.loads(n["payload"])) == gleich:
                        d = self.template_dossier(key, n["sources_hash"])
                        break
        else:
            d = self.template_dossier(key)
        if not d or not d.get("payload"):
            return None
        p = d["payload"]
        liste = [x for x in self.item_documents(int(ksinr), item_number) if x.get("url")]
        nummer = {x["document_id"]: (n, x) for n, x in enumerate(liste, 1)}

        def beleg(a: dict) -> dict:
            q = (p.get("sources") or {}).get(a.get("source")) or {}
            n, doc = nummer.get(q.get("document_id"), (None, None))
            url = (doc or {}).get("url")
            if url and a.get("page"):
                url = f"{url}#page={a['page']}"
            return {**a, "list_no": n, "doc_label": (doc or {}).get("label") or q.get("label"), "url": url}

        abschnitte = []
        for key_, titel in template_dossier.titles(p.get("form")):
            feld = p.get(key_) or {}
            aussagen = []
            for liste_name in ("plain", "not_included", "items", "coverage", "points", "dates", "open"):
                for a in feld.get(liste_name) or []:
                    # „Was danach passiert": the template lists its own route
                    # through the committees. Stations up to this session are
                    # not „danach" (seen 12/2026: 02.12. on a page for 21.12.).
                    if (key_ == "next" and liste_name == "dates" and a.get("date")
                            and r["session_date"] and a["date"][:10] <= r["session_date"]):
                        continue
                    aussagen.append({**beleg(a), "kind": liste_name})
            if aussagen or feld.get("status") in ("stated_none",):
                abschnitte.append({"key": key_, "title": titel, "status": feld.get("status"),
                                   "stance": feld.get("stance"), "statements": aussagen})
        # New is what the reading did not know — compared by document, not by
        # date: the only date at hand is that of the first SESSION a document
        # hangs on, so until 12/2026 nearly every dossier written before its
        # session called its own sources „danach dazugekommen" (68 of 90 notes).
        # Motions stay out of the dossier on purpose and have their own cards.
        # Older dossiers without the list ("material") cannot answer that.
        bekannt = p.get("material") if isinstance(p.get("material"), list) else None
        danach = [] if bekannt is None else [
            x["label"] for x in liste
            if x["document_id"] not in bekannt and x["doc_type"] not in ("template", "motion", "amendment")]
        return {"form": p.get("form"), "created_at": d.get("created_at"), "sections": abschnitte,
                "documents_read": len(p.get("sources") or {}), "added_after": danach,
                "gists": [{**beleg(g["gist"]), "source": g.get("source")} for g in p.get("documents") or []]}

    def dossier_cost_label(self, template_number: str | None) -> str | None:
        """„89.000 € jährlich" — only when ONE amount is clearly what the city
        pays for this item (Plan § 6.2).

        The chip stands without the sentence it comes from, so it has to be
        right on its own. Until 12/2026 it was the first amount of the dossier:
        „30 €" (attendance fee), „6 €" (rent per m²), „400 € einmalig" (what
        the applicants wanted to charge). Now several candidates, or none,
        mean no chip — the item page has every amount with its sentence.
        Measured on 384 dossiers with amounts: 74 keep a chip."""
        from council import template_dossier  # noqa: PLC0415

        if not template_number:
            return None
        d = self.template_dossier(f"tn:{template_number}")
        return template_dossier.cost_label(((d or {}).get("payload") or {}).get("costs", {}).get("items") or [])

    def dossier_lines(self, ksinr: int, item_number: str, limit: int = 30) -> list[str]:
        """Das Dossier als Kontextzeilen für Frag den Rat und Lotti (Plan § 6.5):
        „Abschnitt: Satz (Dokument, S. n)" — nur, was die Seite auch zeigt."""
        v = self.item_dossier_view(int(ksinr), item_number)
        out: list[str] = []
        for s in (v or {}).get("sections") or []:
            for a in s["statements"]:
                quelle = ", ".join(x for x in (a.get("doc_label"), f"S. {a['page']}" if a.get("page") else None) if x)
                out.append(f"{s['title']}: {a['text']}" + (f" ({quelle})" if quelle else ""))
        return out[:limit]
