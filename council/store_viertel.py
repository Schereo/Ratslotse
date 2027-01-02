"""„Mein Viertel": Vorhaben je Ortsbereich — Lese- und Schreibseite.

Was hier liegt, ruft genau eine Ecke: der Register-Lauf (``council/viertel.py``,
``scripts/build_district_projects.py``) und die Endpunkte unter
``/api/districts``. Die Orts-Pipeline selbst (welcher Beschluss nennt welchen
Ort) bleibt in ``store_orte.py`` — hier wird sie nur gelesen.

**Warum ein eigenes Register und kein Filter über die Orts-Tabellen.** Die
Orts-Pipeline sagt, dass ein Beschluss einen Ort *nennt*. Für „Was ändert sich
in meinem Viertel" reicht das nicht: Gemessen am 05.09.2026 gehörte rund die
Hälfte der so gefundenen Beschlüsse nicht ins Viertel (stadtweite Berichte mit
Beispielort, das Klinikum, Gedenktitel mit Straßennamen). Die zweite Stufe
(``council_district_reviews``) hält das Urteil je Beschluss UND Ortsbereich
fest, die Bündelung (``council_district_projects``) macht aus Ausschuss- und
Ratsbeschluss, Aufstellungs- und Satzungsbeschluss EIN Vorhaben mit Stand.
"""
from __future__ import annotations

import functools
import json
import re
import sqlite3
from datetime import date, datetime, UTC
from typing import TYPE_CHECKING

from council.locations import is_street_formality
from council.store_basis import StoreBasis
from council.viertel_zeitplan import schedule_state
from kern.dbfehler import tabelle_fehlt

#: Was als Vorhaben auf die Tafel darf. Darunter bleibt es im Register, aber
#: unsichtbar — die Schwelle ist die eine Stellschraube für Tims Messlatte
#: „nahezu 100 %": lieber ein Vorhaben zu wenig als eines aus dem falschen
#: Viertel.
PROJECT_MIN_CONFIDENCE = 90

#: Ausgeblendet ist ein Vorhaben NUR, wenn die Redaktion eine Meldung
#: bestätigt hat (``council_district_project_verdicts``). Bis 10/2026 reichten
#: zwei Meldungen — zwei Konten konnten so jedes Vorhaben dauerhaft von der
#: Tafel nehmen, und niemand sah die Meldungen. Als SQL-Ausdruck, weil Tafel
#: und Highlights ihn beide brauchen.
_HIDDEN_SQL = ("EXISTS (SELECT 1 FROM council_district_project_verdicts vd "
               "WHERE vd.project_key = p.project_key AND vd.verdict = 'hidden')")

#: Ein Konto, das mehr Vorhaben gemeldet hat als das, zählt fürs Ausblenden
#: nicht mehr mit. Zwei Stimmen reichen zum Ausblenden — und zwei Konten
#: konnten so per Schleife über alle Nummern JEDE Tafel der Stadt leeren
#: (Sicherheitsprüfung 10/2026, F19). Wer ehrlich meldet, meldet ein paar
#: falsch verortete Vorhaben in seinem Viertel, nicht Dutzende. Die Meldungen
#: bleiben gespeichert; sie wirken nur nicht mehr.
PROJECT_REPORTS_PER_ACCOUNT = 10

#: Die Meldungen, die zählen — als Unterabfrage auf ein Vorhaben ``p``.
_ZAEHLENDE_MELDUNGEN = (
    "(SELECT COUNT(*) FROM council_district_project_reports r "
    "WHERE r.project_key = p.project_key AND (SELECT COUNT(*) FROM "
    "council_district_project_reports r2 WHERE r2.owner_id = r.owner_id) "
    f"<= {PROJECT_REPORTS_PER_ACCOUNT})"
)

#: Wie weit zurück Beschlüsse als Kandidaten zählen (Monate). Ein Vorhaben
#: lebt über Jahre, aber ein Beschluss von 2019 sagt nichts über 2027 —
#: 24 Monate war die Messgrundlage des PoC.
CANDIDATE_MONTHS = 24

#: Ab diesem Flächenanteil im Ortsbereich zählt ein Ort als „dort". Eine
#: Straße, die zu 15 % durch das Viertel läuft, gehört in den Beschlussfilter
#: (dort will man sie sehen), aber nicht auf die Vorhaben-Tafel.
CANDIDATE_MIN_SHARE = 0.5

#: Ortsarten, deren Name in einer Vorhaben-Bezeichnung des Investitions-
#: programms als Ortsbezug zählt. Gebäude und Sammelbegriffe („Feuerwehr",
#: „Stadion") trafen im PoC Vorhaben aus der ganzen Stadt.
_INVESTMENT_LOCATION_KINDS = ("street", "square", "water")

_STRICT_METHODS = ("district_list", "place_catalog")


def _now() -> str:
    return datetime.now(UTC).isoformat(timespec="seconds")


class ViertelMixin(StoreBasis):
    """Die Viertel-Abfragen von :class:`council.store.CouncilStore` — nur zum Mitvererben."""

    if TYPE_CHECKING:
        # Die Nachbar-Methoden, die dieses Mixin am zusammengesetzten Store
        # aufruft. Zur Laufzeit steht hier nichts — die Auflösung läuft wie
        # immer über die MRO von ``CouncilStore``; für die Typprüfung leiht
        # sich die Klasse die Signatur beim Eigentümer, damit beide nicht
        # auseinanderlaufen. In ``StoreBasis`` gehören sie nicht: Die
        # beschreibt den gemeinsamen Nenner, nicht die Kopplung zweier Nachbarn.
        #
        # WER HIER FEHLT, FÄLLT NICHT AUF. Ein nicht eingetragener Nachbar
        # kostet einen Befund je AUFRUFSTELLE, nicht je Methode — und die
        # Sperrklinke in `scripts/pruefe_typschulden.py` meldet nur eine Zahl.
        # `bplan_outlines_by_keys` stand deshalb erst mit der zweiten
        # Aufrufstelle (#1163) über der Schranke, obwohl schon die erste einen
        # Befund erzeugt hatte. Wer hier eine Nachbar-Methode aufruft, trägt
        # sie mit ein.
        from council.store_bplan import BplanMixin
        from council.store_orte import OrteMixin
        from council.store_presse import PresseMixin

        resolve_place = OrteMixin.resolve_place
        list_beteiligungen = PresseMixin.list_beteiligungen
        bplan_outlines_by_keys = BplanMixin.bplan_outlines_by_keys

    # ------------------------------------------------------------ Kandidaten

    def district_candidates(self, place, *, since: str | None = None,
                            min_share: float = CANDIDATE_MIN_SHARE) -> list[dict]:
        """Beschlüsse, deren erkannte Orte im Ortsbereich liegen — mit allem,
        was die zweite Stufe zum Urteilen braucht.

        Je Beschluss: die Orte (mit Anteil, Quelle, Methode), ob mindestens
        einer davon *streng* erkannt wurde (aus dem Titel, der Stadtteil-Liste
        oder dem Katalog), welche anderen Ortsbereiche dieselben Orte berühren,
        und der Vorlagentext, soweit er da ist.
        """
        if since is None:
            since = _months_ago(CANDIDATE_MONTHS)
        plaene = self._plan_shares(since)
        rows = self._conn.execute(
            """
            SELECT d.id, d.title, d.summary, d.official_text, d.outcome, d.kind, d.kvonr,
                   se.session_date, se.committee,
                   dl.source, dl.method, dl.evidence,
                   l.slug AS location_slug, l.name AS location, l.kind AS location_kind, ld.share
            FROM council_decision_locations dl
            JOIN council_locations l ON l.slug = dl.location_slug
            JOIN council_location_districts ld ON ld.location_slug = dl.location_slug
            JOIN council_decisions d ON d.id = dl.decision_id
            JOIN council_sessions se ON se.ksinr = d.ksinr
            WHERE (ld.place_id = ? OR ld.district = ?) AND se.session_date >= ? AND ld.share >= ?
            ORDER BY se.session_date DESC, d.id
            """, (place.id, place.name, since, min_share)).fetchall()
        by_id: dict[int, dict] = {}
        for r in rows:
            d = by_id.setdefault(r["id"], {
                "id": r["id"], "title": r["title"], "summary": r["summary"],
                "official_text": r["official_text"], "outcome": r["outcome"], "kind": r["kind"],
                "kvonr": r["kvonr"], "date": r["session_date"], "committee": r["committee"],
                "locations": [], "strict": False, "other_districts": [],
            })
            strict = r["source"] == "title" or r["method"] in _STRICT_METHODS
            d["locations"].append({
                "slug": r["location_slug"], "name": r["location"], "kind": r["location_kind"],
                "share": round(r["share"], 2), "source": r["source"], "method": r["method"],
                "evidence": (r["evidence"] or "")[:160], "strict": strict,
            })
            d["strict"] = d["strict"] or strict
        # Bebauungspläne, deren Geltungsbereich hier liegt, sind Kandidaten —
        # auch wenn die Orts-Pipeline nur Straßen am Rand erkannt hat, die zu
        # weniger als der Hälfte im Viertel liegen (B-Plan 867 „Bremer
        # Heerstraße/Müllersweg" liegt zu 84 % in Tweelbäke, die beiden
        # Straßen nicht). Der Umring ist die bessere Auskunft als jede Straße.
        neue_plaene = [did for did, pl in plaene.items()
                       if did not in by_id and pl["shares"].get(place.name, 0) >= self.BPLAN_MIN_SHARE]
        if neue_plaene:
            ph = ",".join("?" * len(neue_plaene))
            for r in self._conn.execute(
                    f"SELECT d.id, d.title, d.summary, d.official_text, d.outcome, d.kind, d.kvonr, "
                    f"se.session_date, se.committee FROM council_decisions d "
                    f"JOIN council_sessions se ON se.ksinr = d.ksinr WHERE d.id IN ({ph}) "
                    f"ORDER BY se.session_date DESC, d.id", neue_plaene).fetchall():
                by_id[r["id"]] = {
                    "id": r["id"], "title": r["title"], "summary": r["summary"],
                    "official_text": r["official_text"], "outcome": r["outcome"], "kind": r["kind"],
                    "kvonr": r["kvonr"], "date": r["session_date"], "committee": r["committee"],
                    "locations": [], "strict": True, "other_districts": [],
                }
        for d in by_id.values():
            plan = plaene.get(d["id"])
            if plan:
                d["plan"] = plan
                anteil = plan["shares"].get(place.name, 0)
                if anteil >= self.BPLAN_MIN_SHARE and not any(loc["kind"] == "bplan" for loc in d["locations"]):
                    d["locations"].append({
                        "slug": f"bplan-{plan['key'].lower().replace(' ', '-')}", "name": plan["label"],
                        "kind": "bplan", "share": round(anteil, 2), "source": "title",
                        "method": "bplan_outline", "evidence": plan["label"], "strict": True,
                    })
            d["title_districts"] = [r[0] for r in self._conn.execute(
                "SELECT DISTINCT ld.district FROM council_decision_locations dl "
                "JOIN council_locations l ON l.slug = dl.location_slug "
                "JOIN council_location_districts ld ON ld.location_slug = l.slug "
                "WHERE dl.decision_id = ? AND dl.source = 'title' AND l.kind = 'district' AND ld.share >= ?",
                (d["id"], min_share)).fetchall()]
            others = self._conn.execute(
                "SELECT DISTINCT ld.district FROM council_decision_locations dl "
                "JOIN council_location_districts ld ON ld.location_slug = dl.location_slug "
                "WHERE dl.decision_id = ? AND ld.district != ? AND ld.share >= ?",
                (d["id"], place.name, min_share)).fetchall()
            d["other_districts"] = [o[0] for o in others]
            d["namesakes"] = self._namesakes(d["locations"], place)
            if d["kvonr"]:
                t = self._conn.execute(
                    "SELECT raw_text, proposed_decision, financial_impact FROM council_templates "
                    "WHERE kvonr = ?", (d["kvonr"],)).fetchone()
                if t:
                    d["template_text"] = t["raw_text"] or None
                    d["proposed_decision"] = (t["proposed_decision"] or "")[:600] or None
                    d["financial_impact"] = (t["financial_impact"] or "")[:300] or None
        return list(by_id.values())

    def _plan_shares(self, since: str) -> dict[int, dict]:
        """Je Beschluss seit ``since``, dessen Titel einen Bebauungsplan mit
        Umring nennt: der Plan und sein Flächenanteil je Ortsbereich.

        Das ist die eine Ortsangabe, die nicht geraten ist. Am 03.10.2026
        standen B-Plan 858 und 837 (beide ganz in Nadorst) auch in Bürgeresch,
        Dietrichsfeld und Ofenerdiek, B-Plan 847 (ganz in Tweelbäke) auch in
        Osternburg, der vorhabenbezogene Plan 73 (ganz im Bahnhofsviertel)
        auch in der Innenstadt — jedes Mal, weil eine Straße am Rand des
        Plans in das andere Viertel hineinreicht.

        Eine Flächennutzungsplan-Änderung trägt keine Plannummer, läuft aber
        fast immer parallel zu einem Bebauungsplan über dieselbe Fläche, und
        beide tragen dieselbe Ortsangabe in Klammern („Änderung 84 … (nördlich
        Eßkamp/östlich Südbäke)" neben „Bebauungsplan 837 (nördlich
        Eßkamp/östlich Südbäke)"), und Ausschuss und Rat beraten beide in
        derselben Sitzung. Über Klammer und Sitzungstag erbt sie den Umring.
        """
        from council import bplan
        try:
            rows = self._conn.execute(
                "SELECT d.id, d.title, se.session_date FROM council_decisions d "
                "JOIN council_sessions se ON se.ksinr = d.ksinr "
                "WHERE se.session_date >= ? AND (d.title LIKE '%plan%')", (since,)).fetchall()
        except sqlite3.OperationalError as fehler:
            if not tabelle_fehlt(fehler):
                raise
            return {}
        je_titel = {r["id"]: (r["title"] or "", bplan.plannummern_im_titel(r["title"])) for r in rows}
        datum = {r["id"]: r["session_date"] for r in rows}
        umringe = self.bplan_outlines_by_keys([k for _, keys in je_titel.values() for k in keys])
        if not umringe:
            return {}
        # Klammer und Sitzungstag → Plan. Der Tag gehört dazu, weil eine
        # Klammer wie „(Krugweg)" für sich zu dünn ist; im Parallelverfahren
        # beraten Ausschuss und Rat beide Pläne in derselben Sitzung.
        plan_je_klammer: dict[tuple[str, str], dict] = {}
        out: dict[int, dict] = {}
        for did, (titel, keys) in je_titel.items():
            treffer = next((umringe[k] for k in keys if k in umringe), None)
            if not treffer:
                continue
            out[did] = {"key": treffer["key"], "label": f"Bebauungsplan {treffer['nr']}",
                        "shares": _umring_anteile(treffer)}
            klammer = _ortsklammer(titel)
            if klammer:
                plan_je_klammer.setdefault((klammer, datum[did]), out[did])
        for did, (titel, keys) in je_titel.items():
            if did in out or keys or "flächennutzungsplan" not in titel.lower():
                continue
            plan = plan_je_klammer.get((_ortsklammer(titel) or "", datum[did]))
            if plan:
                out[did] = plan
        return out

    def _namesakes(self, locations: list[dict], place) -> list[dict]:
        """ANDERE Katalog-Orte anderer Ortsbereiche, die einen dieser Namen
        tragen oder enthalten.

        Der eine Fehler des PoC: „Schießstand" steht im Katalog als Fläche in
        Eversten (die Straße Am Schießstand), gemeint war der alte Schießstand
        auf dem Fliegerhorst. Beide Einträge existieren — die zweite Stufe
        muss nur wissen, dass es sie gibt.

        Nicht gemeint: derselbe Ort, der zu einem kleineren Teil auch im
        Nachbar-Ortsbereich liegt (die Sandkruger Straße läuft weiter nach
        Bümmerstede), und Hausnummern-Varianten („Cloppenburger Straße 35").
        """
        out: list[dict] = []
        eigene = {loc["slug"] for loc in locations}
        for loc in locations:
            name = loc["name"]
            # Der Ortsbereich selbst (Stadtteil-Liste) hat keine Namensvettern,
            # nur Zusammensetzungen — „Sportpark Osternburg" liegt in Tweelbäke
            # und macht einen Beschluss über Osternburg nicht zweideutig.
            if len(name) < 5 or loc.get("kind") == "district" or name == place.name:
                continue
            rows = self._conn.execute(
                "SELECT l.slug, l.name, ld.district FROM council_locations l "
                "JOIN council_location_districts ld ON ld.location_slug = l.slug "
                "WHERE ld.district != ? AND ld.share >= 0.5 AND (l.name = ? OR l.name LIKE ?) "
                "LIMIT 8", (place.name, name, f"%{name}%")).fetchall()
            ganzes_wort = re.compile(r"(?:^|[^A-Za-zÄÖÜäöüß])" + re.escape(name) + r"(?:$|[^a-zäöüß])")
            for r in rows:
                if r["slug"] in eigene or not ganzes_wort.search(r["name"]):
                    continue
                if re.match(re.escape(name) + r"\s*\d", r["name"]):
                    continue
                if not any(o["name"] == r["name"] and o["district"] == r["district"] for o in out):
                    out.append({"name": r["name"], "district": r["district"]})
        return out

    # --------------------------------------------------------------- Urteile

    def district_reviews(self, place_id: str) -> dict[int, dict]:
        """Die gespeicherten Urteile eines Ortsbereichs, je decision_id."""
        try:
            rows = self._conn.execute(
                "SELECT * FROM council_district_reviews WHERE place_id = ?", (place_id,)).fetchall()
        except sqlite3.OperationalError as fehler:
            if not tabelle_fehlt(fehler):
                raise
            return {}
        return {r["decision_id"]: dict(r) for r in rows}

    def save_district_reviews(self, place_id: str, reviews: list[dict], model: str) -> int:
        """Urteile eintragen oder ersetzen; ``source_hash`` macht den Lauf idempotent."""
        now = _now()
        with self._conn:
            self._conn.executemany(
                "INSERT INTO council_district_reviews (decision_id, place_id, relation, changes, what, "
                "when_text, stage, category, confidence, reason, source_hash, model, updated_at) "
                "VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?) "
                "ON CONFLICT(decision_id, place_id) DO UPDATE SET relation=excluded.relation, "
                "changes=excluded.changes, what=excluded.what, when_text=excluded.when_text, "
                "stage=excluded.stage, category=excluded.category, confidence=excluded.confidence, "
                "reason=excluded.reason, source_hash=excluded.source_hash, model=excluded.model, "
                "updated_at=excluded.updated_at",
                [(r["decision_id"], place_id, r["relation"], 1 if r.get("changes") else 0,
                  (r.get("what") or "")[:300], r.get("when"), r.get("stage"), r.get("category"),
                  int(r.get("confidence") or 0), (r.get("reason") or "")[:300],
                  r["source_hash"], model, now) for r in reviews])
        return len(reviews)

    # -------------------------------------------------------------- Vorhaben

    def replace_district_projects(self, place_id: str, projects: list[dict]) -> int:
        """Die Vorhaben eines Ortsbereichs auf den neuen Lauf bringen — EINE Transaktion.

        **Abgleich, nicht Ersetzen.** Bis 10/2026 löschte jeder Lauf alle
        Vorhaben und schrieb sie neu; die ids liefen so in einem Monat bis 769
        bei 199 Zeilen, und jeder ``?v=``-Link (geteilt, in einer Mail, im
        offenen Tab) zeigte nach dem nächsten Sonntag ins Leere. Jetzt erbt ein
        neues Vorhaben id und ``project_key`` des bisherigen, mit dem es die
        meisten Beschlüsse teilt (``_match_projects``). Das hält auch dann,
        wenn der älteste Beschluss herausfällt — der Schlüssel ist nur bei der
        Geburt ``place_id:<kleinste decision_id>``, danach eine Kennung.

        Was keinen Nachfolger hat, verschwindet aus dem Register. Wurde es mit
        einem anderen zusammengelegt (teilt Beschlüsse mit einem neuen
        Vorhaben, das schon einen Vorgänger hat), ziehen seine Meldungen und
        die Entscheidung der Redaktion dorthin um — still verlieren darf eine
        Bündelung sie nicht. Ohne jeden Nachfolger bleiben sie unter ihrem
        Schlüssel stehen; die Admin-Liste zeigt sie als „nicht mehr auf der Tafel".
        """
        now = _now()
        with self._conn:
            alte: dict[int, tuple[str, set[int]]] = {
                r[0]: (r[1], set()) for r in self._conn.execute(
                    "SELECT id, project_key FROM council_district_projects WHERE place_id = ?", (place_id,))}
            if alte:
                ph = ",".join("?" * len(alte))
                for pid, did in self._conn.execute(
                        f"SELECT project_id, decision_id FROM council_district_project_decisions "
                        f"WHERE project_id IN ({ph})", list(alte)):
                    alte[pid][1].add(did)
            neue = [(p, ids) for p in projects
                    if (ids := sorted({int(i) for i in p.get("decision_ids") or []}))]
            zuordnung = _match_projects({pid: d for pid, (_k, d) in alte.items()},
                                        [set(ids) for _p, ids in neue])
            vergeben: set[str] = set()
            behalten: set[int] = set()
            neue_ids: list[tuple[int, str, set[int]]] = []
            for (p, ids), alt in zip(neue, zuordnung):
                dates = self._conn.execute(
                    f"SELECT MIN(se.session_date), MAX(se.session_date) FROM council_decisions d "
                    f"JOIN council_sessions se ON se.ksinr = d.ksinr WHERE d.id IN ({','.join('?' * len(ids))})",
                    ids).fetchone()
                werte = ((p.get("name") or "")[:80], (p.get("what") or "")[:600],
                         p.get("stage") or "planning", p.get("when"), p.get("category") or "other",
                         int(p.get("confidence") or 0), dates[0], dates[1], now)
                if alt is not None:
                    pid, key = alt, alte[alt][0]
                    behalten.add(pid)
                    self._conn.execute(
                        "UPDATE council_district_projects SET name = ?, what = ?, stage = ?, when_text = ?, "
                        "category = ?, confidence = ?, first_date = ?, last_date = ?, updated_at = ? "
                        "WHERE id = ?", (*werte, pid))
                    self._conn.execute(
                        "DELETE FROM council_district_project_decisions WHERE project_id = ?", (pid,))
                else:
                    key = f"{place_id}:{ids[0]}"
                    belegt = vergeben | {alte[a][0] for a in zuordnung if a is not None}
                    n = 2
                    while key in belegt:
                        key, n = f"{place_id}:{ids[0]}-{n}", n + 1
                    cur = self._conn.execute(
                        "INSERT INTO council_district_projects (place_id, project_key, name, what, stage, "
                        "when_text, category, confidence, first_date, last_date, updated_at) "
                        "VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)", (place_id, key, *werte))
                    pid = int(cur.lastrowid or 0)
                vergeben.add(key)
                neue_ids.append((pid, key, set(ids)))
                self._conn.executemany(
                    "INSERT OR IGNORE INTO council_district_project_decisions (project_id, decision_id) "
                    "VALUES (?, ?)", [(pid, i) for i in ids])
            weg = [pid for pid in alte if pid not in behalten]
            for pid in weg:
                key, beschluesse = alte[pid]
                # Zusammengelegt? Dann gehören Meldungen und Entscheidung dem
                # Vorhaben, das die meisten seiner Beschlüsse übernommen hat.
                erbe = max(neue_ids, key=lambda n: len(n[2] & beschluesse), default=None)
                if erbe and erbe[2] & beschluesse and erbe[1] != key:
                    self._carry_district_reports(key, erbe[1])
            if weg:
                ph = ",".join("?" * len(weg))
                self._conn.execute(f"DELETE FROM council_district_project_decisions WHERE project_id IN ({ph})", weg)
                self._conn.execute(f"DELETE FROM council_district_projects WHERE id IN ({ph})", weg)
        return len(projects)

    def _carry_district_reports(self, old_key: str, new_key: str) -> None:
        """Meldungen und Entscheidung von ``old_key`` auf ``new_key`` umhängen.

        Ein Konto, das beide gemeldet hat, behält eine Meldung (UNIQUE je
        Konto und Vorhaben). Hat das Ziel schon eine Entscheidung, gilt die.
        """
        self._conn.execute("UPDATE OR IGNORE council_district_project_reports SET project_key = ? "
                           "WHERE project_key = ?", (new_key, old_key))
        self._conn.execute("DELETE FROM council_district_project_reports WHERE project_key = ?", (old_key,))
        self._conn.execute("UPDATE OR IGNORE council_district_project_verdicts SET project_key = ? "
                           "WHERE project_key = ?", (new_key, old_key))
        self._conn.execute("DELETE FROM council_district_project_verdicts WHERE project_key = ?", (old_key,))

    def district_projects(self, place_id: str, *, min_confidence: int = PROJECT_MIN_CONFIDENCE,
                          include_hidden: bool = False) -> list[dict]:
        """Die Vorhaben eines Ortsbereichs mit ihren Beschlüssen, sichtbare zuerst nach Stand."""
        try:
            rows = self._conn.execute(
                # Gezählt wird wie bei main (Vielmelder zählen nicht mit,
                # Sicherheitsprüfung 10/2026); ausgeblendet wird nur, was die
                # Redaktion bestätigt hat (_HIDDEN_SQL) — beides zusammen.
                f"SELECT p.*, {_ZAEHLENDE_MELDUNGEN} AS report_count, {_HIDDEN_SQL} AS hidden "
                "FROM council_district_projects p WHERE p.place_id = ? AND p.confidence >= ? "
                "ORDER BY p.last_date DESC, p.id", (place_id, min_confidence)).fetchall()
        except sqlite3.OperationalError as fehler:
            if not tabelle_fehlt(fehler):
                raise
            return []
        out = []
        for r in rows:
            if is_street_formality(r["name"]):     # until the weekly run has rewritten the register
                continue
            hidden = bool(r["hidden"])
            if hidden and not include_hidden:
                continue
            decisions = self._conn.execute(
                # Ein Beschluss ohne Titel (Fliegerhorst, 9501) ließ die ganze
                # Tafel mit 500 abbrechen — der Vertrag sagt ``title: str``.
                "SELECT d.id, COALESCE(d.title, d.summary, '') AS title, d.outcome, "
                "se.session_date AS date, se.committee, d.summary "
                "FROM council_district_project_decisions pd "
                "JOIN council_decisions d ON d.id = pd.decision_id "
                "JOIN council_sessions se ON se.ksinr = d.ksinr "
                "WHERE pd.project_id = ? ORDER BY se.session_date DESC, d.id DESC", (r["id"],)).fetchall()
            ids = [d["id"] for d in decisions]
            locations = self._project_locations(ids, place_id) if ids else []
            # „Zuletzt im Rat" allein sagt nicht, WAS dort war: Der jüngste
            # Beschluss kommt mit seinem Kernsatz, damit Heute und App den Stand
            # nennen können, ohne die Beschlussliste selbst zu sortieren. Am
            # selben Tag geht ein Beschluss einer Kenntnisnahme vor — sonst
            # stünde „Bericht zur Kenntnis genommen" statt „Aufstellung
            # beschlossen" (Krusenbusch, 21.05.2026).
            juengste = [d for d in decisions if d["date"] == decisions[0]["date"]] if decisions else []
            neuester = next((d for d in juengste if d["outcome"] not in (None, "noted")),
                            juengste[0] if juengste else None)
            latest_update = {
                "decision_id": neuester["id"], "date": neuester["date"], "committee": neuester["committee"],
                "title": neuester["title"], "outcome": neuester["outcome"], "summary": neuester["summary"],
            } if neuester else None
            out.append({
                "id": r["id"], "project_key": r["project_key"], "place_id": r["place_id"],
                "name": r["name"], "what": r["what"], "stage": r["stage"], "when": r["when_text"],
                "category": r["category"], "confidence": r["confidence"],
                "first_date": r["first_date"], "last_date": r["last_date"],
                "report_count": r["report_count"], "hidden": hidden,
                "decisions": [{k: d[k] for k in ("id", "title", "outcome", "date", "committee")}
                              for d in decisions],
                "latest_update": latest_update,
                "locations": locations,
                **schedule_state(r["stage"], r["when_text"], r["last_date"]),
            })
        return out

    def _project_locations(self, decision_ids: list[int], place_id: str) -> list[dict]:
        """Die Orte eines Vorhabens für die Karte: Punkt plus Linie, wo es eine gibt.

        Nur Orte, die im Ortsbereich liegen (Anteil ≥ 0,5) und Koordinaten
        haben. Eine Straße bekommt ihre Geometrie mit — ein Pin am
        Bounding-Box-Mittelpunkt läge bei einer Straße um die Ecke NEBEN ihr
        (dieselbe Falle wie in ``geo.ortsbereiche_der_geometrie``).
        """
        ph = ",".join("?" * len(decision_ids))
        rows = self._conn.execute(
            f"SELECT DISTINCT l.slug, l.name, l.kind, l.lat, l.lon, l.geojson "
            f"FROM council_decision_locations dl JOIN council_locations l ON l.slug = dl.location_slug "
            f"JOIN council_location_districts ld ON ld.location_slug = l.slug "
            f"WHERE dl.decision_id IN ({ph}) AND (ld.place_id = ? OR ld.district = (SELECT name FROM ("
            f"SELECT ? AS name))) AND ld.share >= ? AND l.lat IS NOT NULL AND l.lon IS NOT NULL "
            f"AND l.kind != 'district' ORDER BY l.kind, l.name",
            (*decision_ids, place_id, self._place_name(place_id), CANDIDATE_MIN_SHARE)).fetchall()
        place_name = self._place_name(place_id)
        # Die Texte des Vorhabens entscheiden, welcher Ort Gegenstand ist und
        # welcher nur eine Abschnittsgrenze („Am Schmeel bis Brahmweg") — in
        # Stufen: Titel vor Zusammenfassung vor Beschlusstext vor Vorlage vor
        # der Fundstelle der Orts-Pipeline (s. ``ortsrollen``). Die Vorlage
        # wird gesucht wie dort (``store_orte``): über kvonr, sonst über die
        # Vorlagen-Nummer — am 06.09.2026 hing sie bei „Tweelbäker Tredde"
        # nur an der Nummer, und ein Join allein über kvonr fand sie nicht.
        stufen: list[list[str]] = [[], [], [], [], []]
        for d in self._conn.execute(
                f"SELECT d.title, d.summary, d.official_text, COALESCE("
                f"(SELECT v.raw_text FROM council_templates v WHERE v.kvonr = d.kvonr AND v.status = 'ok' LIMIT 1), "
                f"(SELECT v.raw_text FROM council_templates v WHERE v.status = 'ok' "
                f" AND v.template_number = d.template_number ORDER BY v.kvonr DESC LIMIT 1)) AS raw_text "
                f"FROM council_decisions d WHERE d.id IN ({ph})",
                decision_ids).fetchall():
            for i, k in enumerate(("title", "summary", "official_text", "raw_text")):
                if d[k]:
                    stufen[i].append(d[k][:20000])
        for e in self._conn.execute(
                f"SELECT DISTINCT evidence FROM council_decision_locations WHERE decision_id IN ({ph})",
                decision_ids).fetchall():
            if e["evidence"]:
                stufen[4].append(e["evidence"])
        rollen = ortsrollen([r["name"] for r in rows], ["\n\n".join(t) for t in stufen],
                            kinds={r["name"]: r["kind"] for r in rows})
        out = []
        for r in rows:
            geometry = None
            lat, lon = _rounded(r["lat"]), _rounded(r["lon"])
            if r["geojson"]:
                geometry_json, pin = _board_geometry(r["geojson"], place_name)
                # Je Aufruf ein frisches Objekt: Der Zwischenspeicher hält
                # Text, kein dict, das ein Aufrufer verändern könnte.
                geometry = json.loads(geometry_json) if geometry_json else None
                if pin:
                    lat, lon = pin
            out.append({"slug": r["slug"], "name": r["name"], "kind": r["kind"],
                        "lat": lat, "lon": lon, "geometry": geometry,
                        "role": rollen.get(r["name"], "subject")})
        out.extend(self._bplan_locations(stufen[0], place_name))
        return out

    #: Ab diesem Flächenanteil im Ortsbereich gehört ein Bebauungsplan auf die
    #: Tafel. Niedriger als bei Straßen (0,5): Ein Plan wie „Fliegerhorst/
    #: Alexanderstraße" liegt zu einem guten Teil im Nachbarbereich, und wer
    #: den Beschluss dazu auf der Tafel sieht, soll auch die Fläche sehen.
    BPLAN_MIN_SHARE = 0.3

    def _bplan_locations(self, titles: list[str], place_name: str) -> list[dict]:
        """Die Geltungsbereiche der Bebauungspläne, die die Beschlusstitel eines
        Vorhabens nennen (``bplan.plannummern_im_titel``) — als Fläche auf der
        Karte, wo OpenStreetMap noch nichts kennt, weil noch nichts gebaut ist.

        Je Titel gilt der erste Schlüssel, zu dem es einen Umring gibt: die
        Änderung vor dem Ursprungsplan. Ein Plan zählt nur, wenn er zu
        ``BPLAN_MIN_SHARE`` in diesem Ortsbereich liegt — sonst zöge ein
        stadtweit genannter Plan Flächen aus fremden Vierteln herein.
        """
        from council import bplan
        je_titel = [bplan.plannummern_im_titel(t) for t in titles]
        alle = [k for keys in je_titel for k in keys]
        if not alle:
            return []
        umringe = self.bplan_outlines_by_keys(alle)
        out: list[dict] = []
        gesehen: set[str] = set()
        for keys in je_titel:
            treffer = next((umringe[k] for k in keys if k in umringe), None)
            if not treffer or treffer["key"] in gesehen:
                continue
            gesehen.add(treffer["key"])
            geometry_json, _ = _board_geometry(treffer["geojson"], None)
            if not geometry_json:
                continue
            # Der Flächenanteil hängt nur am Umring — derselbe Zwischenspeicher
            # wie im Register-Lauf, statt ihn je Tafel-Aufruf neu zu zählen.
            if _umring_anteile(treffer).get(place_name, 0) < self.BPLAN_MIN_SHARE:
                continue
            if treffer["lat"] is None or treffer["lon"] is None:
                continue
            out.append({
                "slug": f"bplan-{treffer['key'].lower().replace(' ', '-')}",
                "name": f"Bebauungsplan {treffer['nr']}",
                "kind": "bplan", "lat": _rounded(treffer["lat"]), "lon": _rounded(treffer["lon"]),
                "geometry": json.loads(geometry_json), "role": "subject",
                "plan": {
                    "nr": treffer["nr"], "name": treffer["name"], "status": treffer["status"],
                    "resolution_date": treffer["resolution_date"],
                    "adoption_date": treffer["adoption_date"],
                    "effective_date": treffer["effective_date"],
                    "note": treffer["note"],
                    "source": bplan.QUELLE_LABEL, "source_url": bplan.QUELLE_URL,
                },
            })
        return out

    def _place_name(self, place_id: str) -> str:
        place = self.resolve_place(place_id)
        return place.name if place else place_id

    def _visible_project_rows(self, min_confidence: int) -> list[sqlite3.Row]:
        """Die Vorhaben, die auf einer Tafel stehen: sicher genug und nicht
        von der Redaktion nach einer Meldung ausgeblendet.

        EINE Stelle für „sichtbar" — Übersicht, Stadtzahl und Highlights
        zählten bis 10/2026 die gemeldeten mit, die Tafel nicht; die Zahl
        im Kopf passte dann nicht zur Liste darunter."""
        return [r for r in self._conn.execute(
            "SELECT p.id, p.place_id, p.name, p.what, p.stage, p.when_text, p.category, p.last_date, "
            f"p.updated_at, p.project_key, {_HIDDEN_SQL} AS hidden "
            "FROM council_district_projects p WHERE p.confidence >= ?", (min_confidence,)).fetchall()
            if not r["hidden"] and not is_street_formality(r["name"])]

    def district_projects_overview(self, *, min_confidence: int = PROJECT_MIN_CONFIDENCE) -> dict[str, dict]:
        """Je Ortsbereich: wie viele sichtbare Vorhaben, wann zuletzt etwas
        dazukam und wie viele je Stand (trägt die Wärmekarte der Auswahl:
        Wo gebaut wird, ist mehr los als wo nur eine Idee steht)."""
        try:
            rows = self._visible_project_rows(min_confidence)
        except sqlite3.OperationalError as fehler:
            if not tabelle_fehlt(fehler):
                raise
            return {}
        out: dict[str, dict] = {}
        for r in rows:
            o = out.setdefault(r["place_id"], {"count": 0, "last_date": None, "updated_at": None, "stages": {}})
            o["count"] += 1
            o["stages"][r["stage"]] = o["stages"].get(r["stage"], 0) + 1
            for k in ("last_date", "updated_at"):
                if r[k] and (o[k] is None or r[k] > o[k]):
                    o[k] = r[k]
        return out

    def district_city_totals(self, *, min_confidence: int = PROJECT_MIN_CONFIDENCE) -> dict:
        """Die Stadtzahl: sichtbare Vorhaben, **jedes nur einmal**, und je Stand.

        Ein Vorhaben an der Grenze steht zu Recht auf zwei Tafeln (ein
        Bebauungsplan, der zu je einem guten Teil in zwei Ortsbereichen
        liegt) — in der Stadtzahl aber nur einmal. Dasselbe Vorhaben heißt:
        teilt mindestens einen Beschluss UND trägt im Wesentlichen denselben
        Namen (``_gleicher_name``). Der Beschluss allein reicht nicht: Ein
        Sammelbericht über drei Sporthallen ist drei Vorhaben in drei Vierteln.

        ``stages`` summiert sich zu ``total`` — auch Idee, fertig und
        abgelehnt stehen darin. Die Seite zeigt die drei großen Stände und
        nennt den Rest, statt eine Lücke zwischen Kopfzahl und Aufteilung zu
        lassen (147 gegen 11 + 47 + 63 = 121 am 03.10.2026).
        """
        try:
            rows = self._visible_project_rows(min_confidence)
            pd = self._conn.execute(
                "SELECT project_id, decision_id FROM council_district_project_decisions").fetchall()
        except sqlite3.OperationalError as fehler:
            if not tabelle_fehlt(fehler):
                raise
            return {"total": 0, "stages": {}, "shared": 0}
        ids = {r["id"] for r in rows}
        by_decision: dict[int, list[int]] = {}
        for p, d in pd:
            if p in ids:
                by_decision.setdefault(d, []).append(p)
        by_id = {r["id"]: r for r in rows}
        eltern = {i: i for i in ids}

        def wurzel(i: int) -> int:
            while eltern[i] != i:
                eltern[i] = eltern[eltern[i]]
                i = eltern[i]
            return i

        for gruppe in by_decision.values():
            for a in gruppe:
                for b in gruppe:
                    if a < b and by_id[a]["place_id"] != by_id[b]["place_id"] \
                            and _gleicher_name(by_id[a]["name"], by_id[b]["name"]):
                        eltern[wurzel(a)] = wurzel(b)
        gruppen: dict[int, list[sqlite3.Row]] = {}
        for i in ids:
            gruppen.setdefault(wurzel(i), []).append(by_id[i])
        stages: dict[str, int] = {}
        for mitglieder in gruppen.values():
            # Der Stand der Gruppe ist der des jüngsten Eintrags — er kennt
            # den letzten Beschluss.
            jung = max(mitglieder, key=lambda r: (r["last_date"] or "", r["id"]))
            stages[jung["stage"]] = stages.get(jung["stage"], 0) + 1
        return {"total": len(gruppen), "stages": stages, "shared": len(ids) - len(gruppen)}

    def district_decisions_until(self) -> str | None:
        """Bis zu welchem Sitzungstag das Register Beschlüsse gesehen hat.

        Das ist der jüngste Beschluss, den der Richter beurteilt hat — nicht
        der Zeitpunkt des Laufs (``updated_at``). Am 03.10.2026 stand auf der
        Seite „Stand 27.09.2026", der jüngste Beschluss war vom 27.08.; wer
        einen Beschluss aus dem September suchte, fand ihn nicht und konnte
        nicht wissen, warum."""
        try:
            row = self._conn.execute(
                "SELECT MAX(se.session_date) FROM council_district_reviews r "
                "JOIN council_decisions d ON d.id = r.decision_id "
                "JOIN council_sessions se ON se.ksinr = d.ksinr").fetchone()
        except sqlite3.OperationalError as fehler:
            if not tabelle_fehlt(fehler):
                raise
            return None
        return row[0] if row and row[0] else None

    #: Reihenfolge der Stände für die Stadt-Highlights: was gerade passiert,
    #: zuerst. Abgelehnt und fertig sind kein Blickfang.
    _HIGHLIGHT_ORDER = ("building", "decided", "planning", "idea")

    def district_highlights(self, *, limit: int = 6,
                            min_confidence: int = PROJECT_MIN_CONFIDENCE,
                            today: date | None = None) -> list[dict]:
        """Die Vorhaben, die stadtweit gerade am meisten hergeben — für die
        Auswahl-Seite, bevor man ein Viertel gewählt hat.

        Reihenfolge: im Bau vor beschlossen vor Planung, dazwischen die mit
        Termin vor denen ohne, dann das jüngste zuerst. Und **je Ortsbereich
        höchstens eines**, solange die Auswahl reicht: Sechs Karten aus
        Eversten sagen nichts über die Stadt, sie sagen, dass Eversten groß ist.
        Vorhaben, die die Redaktion nach einer Meldung ausgeblendet hat,
        bleiben weg — wie auf der Tafel.

        **Nichts, dessen Zeit vorbei ist** (``viertel_zeitplan``): Am
        03.10.2026 standen hier vier von sechs Vorhaben „Im Bau“, deren
        genannter Zeitraum seit Monaten abgelaufen war — ganz oben, weil
        „Im Bau“ zuerst kommt. Ein Vorhaben mit abgelaufenem Zeitraum oder
        ohne Beschluss seit einem Jahr bleibt auf seiner Tafel (dort
        gekennzeichnet), ist aber nicht „gerade in der Stadt".
        """
        rang = {s: i for i, s in enumerate(self._HIGHLIGHT_ORDER)}
        try:
            rows = [r for r in self._visible_project_rows(min_confidence) if r["stage"] in rang]
        except sqlite3.OperationalError as fehler:
            if not tabelle_fehlt(fehler):
                raise
            return []
        rows = [r for r in rows
                if schedule_state(r["stage"], r["when_text"], r["last_date"], today)["schedule"] is None]
        # Stabil sortiert in drei Schritten — die letzte Sortierung ist die wichtigste.
        rows.sort(key=lambda r: r["id"])
        rows.sort(key=lambda r: r["last_date"] or "", reverse=True)
        rows.sort(key=lambda r: (rang[r["stage"]], r["when_text"] is None))
        gewaehlt: list = []
        gesehen: set[str] = set()
        for r in rows:
            if r["place_id"] in gesehen:
                continue
            gesehen.add(r["place_id"])
            gewaehlt.append(r)
            if len(gewaehlt) >= limit:
                break
        if len(gewaehlt) < limit:
            rest = [r for r in rows if r not in gewaehlt]
            gewaehlt.extend(rest[: limit - len(gewaehlt)])
        return [{
            "id": r["id"], "place_id": r["place_id"], "place_name": self._place_name(r["place_id"]),
            "name": r["name"], "what": r["what"], "stage": r["stage"], "when": r["when_text"],
            "category": r["category"], "last_date": r["last_date"],
        } for r in gewaehlt]

    def district_lookup_streets(self, q: str, *, limit: int = 6) -> list[dict]:
        """Straßen und Plätze zu einer Eingabe, mit dem Ortsbereich, in dem sie
        liegen — die Antwort auf „Ich wohne in der …".

        Nur Orte, die ein Beschluss je genannt hat (das ist der Bestand von
        ``council_locations``), und nur mit einem Flächenanteil ab
        ``CANDIDATE_MIN_SHARE``: Eine Straße, die durch drei Viertel läuft,
        bekommt das, in dem ihr größtes Stück liegt. Ein Anfang gewinnt vor
        einem Treffer mittendrin, Kürzeres vor Längerem — „Haupt" soll die
        Hauptstraße zeigen, nicht „Hauptstraße 12–14".

        Compared is the spelling-independent form (``_street_folded``):
        „Nadorster Strasse", „Nadorster Str." and „Nadorsterstraße" are the
        same street, and a house number nobody decided on is left out.
        """
        q = (q or "").strip()
        if len(q) < 2:
            return []
        try:
            rows = self._conn.execute(
                "SELECT l.slug, l.name, l.kind, ld.place_id, MAX(ld.share) AS share "
                "FROM council_locations l JOIN council_location_districts ld ON ld.location_slug = l.slug "
                "WHERE l.kind IN ('street', 'square') AND ld.place_id IS NOT NULL AND ld.share >= ? "
                "GROUP BY l.slug ORDER BY LENGTH(l.name), l.name",
                (CANDIDATE_MIN_SHARE,)).fetchall()
        except sqlite3.OperationalError as fehler:
            if not tabelle_fehlt(fehler):
                raise
            return []
        folded = [(_street_folded(r["name"]), r) for r in rows]
        # With the house number, without it, and as typed so far („Am Str…").
        needles = [n for n in dict.fromkeys((
            _street_folded(q), _street_folded(re.sub(r"\s+\d.*$", "", q)),
            _street_folded(q, expand=False))) if n]
        rows = [r for n in needles for name, r in folded if name.startswith(n)]
        rows += [r for n in needles for name, r in folded if n in name and not name.startswith(n)]
        rows = rows[:limit * 6]
        # „Ziegelhofstr", „Ziegelhofstraße" und „Ziegelhofstr. 125-127" sind
        # derselbe Ort; Abkürzung und Hausnummer sind nur die Schreibweise
        # einer Vorlage. Je Schlüssel bleibt die ausgeschriebene Form ohne
        # Nummer — sie ist die, die man selbst eintippen würde.
        beste: dict[tuple[str, str], sqlite3.Row] = {}
        reihenfolge: list[tuple[str, str]] = []
        for r in rows:
            key = (_street_key(r["name"]), r["place_id"])
            if key not in beste:
                beste[key] = r
                reihenfolge.append(key)
            elif _street_rank(r["name"]) > _street_rank(beste[key]["name"]):
                beste[key] = r
        return [{"slug": r["slug"], "name": r["name"], "kind": r["kind"],
                 "place_id": r["place_id"], "place_name": self._place_name(r["place_id"])}
                for r in (beste[k] for k in reihenfolge[:limit])]

    def district_projects_updated_at(self, place_id: str) -> str | None:
        try:
            row = self._conn.execute(
                "SELECT MAX(updated_at) FROM council_district_projects WHERE place_id = ?",
                (place_id,)).fetchone()
        except sqlite3.OperationalError as fehler:
            if not tabelle_fehlt(fehler):
                raise
            return None
        return row[0] if row else None

    def save_district_project_report(self, project_key: str, place_id: str, owner_id: int,
                                     reason: str | None, project_name: str | None = None) -> bool:
        """„Gehört nicht hierher" — einmal je Konto und Vorhaben. False, wenn schon gemeldet.

        Die Meldung blendet nichts aus; sie landet in der Admin-Liste
        (``district_report_groups``), und erst die Redaktion entscheidet."""
        with self._conn:
            cur = self._conn.execute(
                "INSERT OR IGNORE INTO council_district_project_reports "
                "(project_key, place_id, owner_id, reason, created_at, project_name) VALUES (?, ?, ?, ?, ?, ?)",
                (project_key, place_id, owner_id, (reason or "").strip()[:300] or None, _now(),
                 (project_name or "")[:80] or None))
        return cur.rowcount == 1

    def delete_district_project_report(self, project_key: str, owner_id: int) -> bool:
        """Die eigene Meldung zurücknehmen. False, wenn es keine gab."""
        with self._conn:
            cur = self._conn.execute(
                "DELETE FROM council_district_project_reports WHERE project_key = ? AND owner_id = ?",
                (project_key, owner_id))
        return cur.rowcount > 0

    def district_project_hidden(self, project_key: str) -> bool:
        row = self._conn.execute(
            "SELECT 1 FROM council_district_project_verdicts WHERE project_key = ? AND verdict = 'hidden'",
            (project_key,)).fetchone()
        return row is not None

    def district_report_groups(self, status: str = "open") -> list[dict]:
        """Die Meldungen für die Admin-Liste, je Vorhaben gebündelt, jüngste zuerst.

        ``status``: ``open`` (noch keine Entscheidung), ``decided`` oder ``all``.
        Wer gemeldet hat, steht NICHT darin — für die Frage „liegt das Vorhaben
        im richtigen Viertel?" ist das ohne Belang, und die Liste soll keine
        Verhaltensspur über Konten werden. Ein Vorhaben, das ein späterer Lauf
        nicht mehr kennt, steht mit ``project = None`` da.
        """
        gruppen: dict[str, dict] = {}
        for r in self._conn.execute(
                "SELECT project_key, place_id, reason, created_at, project_name "
                "FROM council_district_project_reports ORDER BY created_at DESC, id DESC"):
            g = gruppen.setdefault(r["project_key"], {
                "project_key": r["project_key"], "place_id": r["place_id"],
                "place_name": self._place_name(r["place_id"]), "name": r["project_name"],
                "reports": [], "last_at": r["created_at"], "verdict": None, "note": None,
                "decided_at": None, "project": None})
            g["reports"].append({"reason": r["reason"], "created_at": r["created_at"]})
            g["name"] = g["name"] or r["project_name"]
        if not gruppen:
            return []
        keys = list(gruppen)
        ph = ",".join("?" * len(keys))
        for v in self._conn.execute(
                f"SELECT project_key, verdict, note, decided_at FROM council_district_project_verdicts "
                f"WHERE project_key IN ({ph})", keys):
            gruppen[v["project_key"]].update(verdict=v["verdict"], note=v["note"], decided_at=v["decided_at"])
        for p in self._conn.execute(
                f"SELECT id, project_key, name, what, stage, confidence FROM council_district_projects "
                f"WHERE project_key IN ({ph})", keys):
            g = gruppen[p["project_key"]]
            g["project"] = {"id": p["id"], "name": p["name"], "what": p["what"], "stage": p["stage"]}
            g["name"] = p["name"]
        out = [g for g in gruppen.values()
               if status == "all" or (status == "open") == (g["verdict"] is None)]
        for g in out:
            g["count"] = len(g["reports"])
            g["name"] = g["name"] or g["project_key"]
        return out

    def set_district_project_verdict(self, project_key: str, verdict: str | None,
                                     note: str | None = None) -> bool:
        """Die Entscheidung der Redaktion: ``hidden`` blendet aus, ``kept`` lässt
        stehen, ``None`` nimmt sie zurück (die Meldungen sind wieder offen).

        False, wenn es zu diesem Schlüssel weder Meldung noch Vorhaben gibt —
        entschieden wird nur, was jemand gemeldet hat oder was auf der Tafel steht.
        """
        with self._conn:
            if verdict is None:
                cur = self._conn.execute(
                    "DELETE FROM council_district_project_verdicts WHERE project_key = ?", (project_key,))
                return cur.rowcount > 0
            if verdict not in ("hidden", "kept"):
                raise ValueError(f"Unbekannte Entscheidung: {verdict}")
            row = self._conn.execute(
                "SELECT place_id FROM council_district_project_reports WHERE project_key = ? "
                "UNION ALL SELECT place_id FROM council_district_projects WHERE project_key = ? LIMIT 1",
                (project_key, project_key)).fetchone()
            if not row:
                return False
            self._conn.execute(
                "INSERT INTO council_district_project_verdicts (project_key, place_id, verdict, note, decided_at) "
                "VALUES (?, ?, ?, ?, ?) ON CONFLICT(project_key) DO UPDATE SET verdict = excluded.verdict, "
                "note = excluded.note, decided_at = excluded.decided_at",
                (project_key, row[0], verdict, (note or "").strip()[:300] or None, _now()))
        return True

    def district_project_by_id(self, project_id: int) -> dict | None:
        try:
            row = self._conn.execute(
                "SELECT id, place_id, project_key, name FROM council_district_projects WHERE id = ?",
                (project_id,)).fetchone()
        except sqlite3.OperationalError as fehler:
            if not tabelle_fehlt(fehler):
                raise
            return None
        return dict(row) if row else None

    def district_project_report_count(self, project_key: str) -> int:
        """Die Meldungen, die fürs Ausblenden zählen (s. ``PROJECT_REPORTS_PER_ACCOUNT``)."""
        row = self._conn.execute(
            f"SELECT {_ZAEHLENDE_MELDUNGEN} FROM (SELECT ? AS project_key) p",
            (project_key,)).fetchone()
        return int(row[0]) if row else 0

    def district_project_reports_by(self, owner_id: int, place_id: str) -> set[str]:
        try:
            rows = self._conn.execute(
                "SELECT project_key FROM council_district_project_reports WHERE owner_id = ? AND place_id = ?",
                (owner_id, place_id)).fetchall()
        except sqlite3.OperationalError as fehler:
            if not tabelle_fehlt(fehler):
                raise
            return set()
        return {r[0] for r in rows}

    # -------------------------------------------------------- Weitere Quellen

    def district_location_names(self, place, *, kinds: tuple[str, ...] | None = None,
                                min_share: float = CANDIDATE_MIN_SHARE) -> list[str]:
        """Die Ortsnamen des Ortsbereichs (länge-absteigend, längster Treffer gewinnt)."""
        sql = ("SELECT DISTINCT l.name FROM council_locations l JOIN council_location_districts ld "
               "ON ld.location_slug = l.slug WHERE (ld.place_id = ? OR ld.district = ?) AND ld.share >= ?")
        args: list = [place.id, place.name, min_share]
        if kinds:
            sql += f" AND l.kind IN ({','.join('?' * len(kinds))})"
            args += list(kinds)
        rows = self._conn.execute(sql, args).fetchall()
        return sorted({r[0] for r in rows if r[0] and len(r[0]) >= 6}, key=len, reverse=True)

    def district_investments(self, place) -> list[dict]:
        """Vorhaben des jüngsten Investitionsprogramms, deren Bezeichnung eine
        Straße oder einen Platz des Ortsbereichs nennt — mit Programmjahr und Summe."""
        try:
            jahr = self._conn.execute(
                "SELECT MAX(year) FROM council_investment_measures").fetchone()[0]
        except sqlite3.OperationalError as fehler:
            if not tabelle_fehlt(fehler):
                raise
            return []
        if not jahr:
            return []
        names = self.district_location_names(place, kinds=_INVESTMENT_LOCATION_KINDS)
        if not names:
            return []
        rows = self._conn.execute(
            "SELECT code, label, grand_total FROM council_investment_measures "
            "WHERE year = ? AND level = 'measure' AND grand_total > 0 ORDER BY grand_total DESC",
            (jahr,)).fetchall()
        # EINE Alternation über alle Namen als Vorfilter. Bis 11/2026 lief jede
        # Maßnahme gegen jeden Namen einzeln — 543 × rund 90 Suchen, 37 ms für
        # eine Antwort von 0,4 KB. Die Schleife darunter bleibt: Sie entscheidet
        # weiter, WELCHER Name gilt (der längste, so ist `names` sortiert), und
        # läuft nur noch für die paar Maßnahmen, in denen überhaupt einer steht.
        prefilter = re.compile("(?:" + "|".join(re.escape(n) for n in names) + r")(?![a-zäöüß])",
                               re.IGNORECASE)
        out = []
        for r in rows:
            label = r["label"] or ""
            if not prefilter.search(label):
                continue
            for name in names:
                if re.search(re.escape(name) + r"(?![a-zäöüß])", label, re.IGNORECASE):
                    out.append({"programme_year": jahr, "code": r["code"], "label": label,
                                "total_eur": r["grand_total"], "location": name})
                    break
        return out

    def district_upcoming_items(self, place, *, days: int = 60) -> list[dict]:
        """Tagesordnungspunkte kommender Sitzungen, deren Titel einen Ort des
        Ortsbereichs (oder ihn selbst) nennt — der Haken für „Mitreden": Da
        wird demnächst entschieden, und Einwohner*innen dürfen fragen."""
        from council.locations import affects_whole_city
        today = date.today().isoformat()
        bis = date.fromordinal(date.today().toordinal() + days).isoformat()
        # Nur Straßen, Plätze, Flächen — ein Gebäude wie das Klinikum steht
        # zwar im Viertel, wirkt aber stadtweit; das ist die Erfahrung der
        # zweiten Stufe, und hier gibt es keine.
        names = self.district_location_names(place, kinds=("street", "square", "area", "water")) + [place.name]
        rows = self._conn.execute(
            "SELECT a.id, a.ksinr, a.item_number, a.title, a.kvonr, se.session_date, se.session_time, "
            "se.committee FROM council_agenda_items a JOIN council_sessions se ON se.ksinr = a.ksinr "
            "WHERE se.session_date >= ? AND se.session_date <= ? AND a.is_public = 1 "
            "ORDER BY se.session_date, se.session_time, a.id", (today, bis)).fetchall()
        out = []
        for r in rows:
            title = r["title"] or ""
            if affects_whole_city(title):
                continue
            hit = next((n for n in names if re.search(re.escape(n) + r"(?![a-zäöüß])", title, re.IGNORECASE)), None)
            if hit:
                out.append({"id": r["id"], "ksinr": r["ksinr"], "item_number": r["item_number"],
                            "title": title, "kvonr": r["kvonr"], "session_date": r["session_date"],
                            "session_time": r["session_time"], "committee": r["committee"], "location": hit})
        return out

    def district_participations(self, place) -> list[dict]:
        """Laufende Bauleitplan-Beteiligungen (planungsbeteiligung.de) mit Ortsbezug
        hierher — und, wo das Geoportal den Plan kennt, mit seinem Geltungs-
        bereich als Fläche (``geometry``), damit „Mitreden" auf der Karte einen
        Ort hat. Eine Beteiligung läuft meist zu einem Plan in Aufstellung;
        genau die trägt die Ebene 19 des Geoportals (``council/bplan.py``).
        Fehlt der Umring, bleibt die Beteiligung ohne Fläche — sie steht dann
        nur in der Tafel."""
        from council import bplan
        names = self.district_location_names(place) + [place.name]
        out = []
        for b in self.list_beteiligungen(nur_laufende=True):
            text = f"{b.get('title') or ''} {b.get('ort') or ''}"
            if not any(re.search(re.escape(n) + r"(?![a-zäöüß])", text, re.IGNORECASE) for n in names):
                continue
            zeile = {"title": b.get("title"), "place": b.get("ort"), "step": b.get("schritt"),
                     "valid_from": b.get("valid_from"), "valid_until": b.get("valid_until"),
                     "url": b.get("url"), "plan_nrs": b.get("plan_nrs") or [],
                     "geometry": None, "lat": None, "lon": None, "plan_nr": None, "plan_status": None}
            # Die Plannummer aus dem Titel der Beteiligung — dieselbe Lesart wie
            # bei den Beschlüssen (Änderung vor Ursprungsplan, VhB erkannt).
            keys = bplan.plannummern_im_titel(b.get("title"))
            umringe = self.bplan_outlines_by_keys(keys) if keys else {}
            treffer = next((umringe[k] for k in keys if k in umringe), None)
            if treffer:
                try:
                    zeile["geometry"] = json.loads(treffer["geojson"])
                except (TypeError, ValueError):
                    zeile["geometry"] = None
                zeile.update({"lat": treffer["lat"], "lon": treffer["lon"],
                              "plan_nr": treffer["nr"], "plan_status": treffer["status"]})
            out.append(zeile)
        return out


_NAME_FUELLWOERTER = {"der", "die", "das", "des", "dem", "den", "am", "an", "im", "in", "auf", "und", "zum",
                      "zur", "von", "vom", "für", "mit", "bei", "neue", "neuer", "neues", "neubau"}


def _namensworte(name: str) -> set[str]:
    worte = re.findall(r"[a-zäöüß0-9]+", (name or "").lower())
    # „Eßkamp" und „Eßkamps", „Straße" und „Straßen" — ein Genitiv-s macht
    # kein anderes Vorhaben.
    return {re.sub(r"(?<=[a-zäöüß]{4})(?:es|s|n)$", "", w) for w in worte if w not in _NAME_FUELLWOERTER}


def _gleicher_name(a: str, b: str) -> bool:
    """Zwei Vorhaben-Namen meinen im Wesentlichen dasselbe (Jaccard ≥ 0,5 der
    Inhaltswörter): „Wohngebiet nördlich Eßkamp" = „Wohngebiet nördlich des
    Eßkamps", aber „Sanierung der Sporthalle der Grundschule Bürgeresch" ≠
    „Sanierung der Sporthalle der IGS Kreyenbrück"."""
    wa, wb = _namensworte(a), _namensworte(b)
    if not wa or not wb:
        return False
    return len(wa & wb) / len(wa | wb) >= 0.5


def _street_key(name: str) -> str:
    """Schreibweisen einer Straße auf einen Schlüssel: Hausnummern weg,
    „straße"/„str."/„str" gleich."""
    base = re.sub(r"[\s.,]*\d.*$", "", name).lower().strip()
    return re.sub(r"stra(ß|ss)e\b|str\.?\b", "str", base)


def _street_folded(name: str, *, expand: bool = True) -> str:
    """A street name for searching: „Nadorster Straße", „Nadorster Strasse",
    „Nadorster Str." and „Nadorsterstraße" fold to the same string, umlauts
    match their two-letter spelling."""
    base = name.lower()
    for umlaut, plain in (("ß", "ss"), ("ä", "ae"), ("ö", "oe"), ("ü", "ue")):
        base = base.replace(umlaut, plain)
    if expand:
        base = re.sub(r"str(\.|\b)", "strasse", base)
    return re.sub(r"[\s.\-]+", "", base)


def _street_rank(name: str) -> int:
    """Welche Schreibweise gezeigt wird: ohne Hausnummer vor mit, ausgeschrieben vor abgekürzt."""
    return (0 if re.search(r"\d", name) else 2) + (1 if re.search(r"stra(ß|ss)e", name, re.IGNORECASE) else 0)


#: Wörter, die vor einem Ortsnamen sagen: Das ist eine GRENZE des Abschnitts,
#: nicht der Ort, an dem sich etwas ändert. „Tweelbäker Tredde (Am Schmeel bis
#: Brahmweg)" baut die Tredde aus — Am Schmeel und Brahmweg bleiben, wie sie
#: sind (Tims Befund 06.09.2026: als Linie markiert sahen sie betroffen aus).
_GRENZWORT = r"(?:zwischen|von|vom|ab|bis|bis\s+zur|bis\s+zum|bis\s+an|in\s+höhe|höhe|und)"
_GRENZ_VOR_RE = re.compile(_GRENZWORT + r"\s+(?:der|dem|des|die|das)?\s*$", re.IGNORECASE)


def ortsrollen(names: list[str], texts: list[str], kinds: dict[str, str] | None = None) -> dict[str, str]:
    """Je Ortsname ``subject`` (dort ändert sich etwas), ``boundary`` (nur
    Abschnittsgrenze: „von X bis Y") oder ``context`` (eine Straße, die den
    Ort nur benennt: „Quartier Am Schmeel", „Flächen Am Schmeel/Brahmweg").

    ``texts`` sind Stufen in absteigender Verbindlichkeit (Titel, Zusammen-
    fassung, Beschlusstext, Vorlage, Fundstelle der Orts-Pipeline). **Die
    erste Stufe, die den Namen nennt, entscheidet.** Dort ist er Grenze, wenn
    jede Fundstelle hinter einem Grenzwort steht („zwischen X und Y", „von X
    bis Y", „(X bis Y)", „ab X", „in Höhe X") oder in einem Satz übers
    Straßennetz („bindet … an"). Eine **Straße** (``kinds``) ist darüber
    hinaus nur Gegenstand, wenn ein Satz mit ihr von Bauen an der Straße
    spricht (Ausbau, Sanierung, Kreuzung, Radweg, …) — sonst ist sie Bezug:
    Beim Wohnquartier Krusenbusch stehen Am Schmeel, Tredde und Brahmweg in
    jedem Titel, gebaut wird auf den Flächen dahinter. Flächen, Gebäude und
    Plätze bleiben Gegenstand, sobald sie frei stehen.

    Warum Stufen und nicht ein Blob: Die Vorlage erzählt auch drumherum —
    über alle Fundstellen gerechnet machte ein Satz übers Straßennetz Am
    Schmeel wieder zum Gegenstand, obwohl der Titel „(Am Schmeel bis
    Brahmweg)" die Rolle längst geklärt hat (Krusenbusch, 06.09.2026). Kommt
    ein Name nirgends vor (Katalog-Variante), bleibt er Gegenstand: Lieber
    einmal zu viel markiert als still verschwunden.
    """
    rollen: dict[str, str] = {}
    for name in names:
        muster = re.compile(re.escape(name) + r"(?![a-zäöüß])", re.IGNORECASE)
        rollen[name] = "subject"
        for blob in texts:
            treffer = list(muster.finditer(blob or ""))
            if not treffer:
                continue
            if all(_ist_grenzfund(blob, m) for m in treffer):
                rollen[name] = "boundary"
            elif (kinds or {}).get(name) == "street" and not any(_BAUWORT_RE.search(_satz(blob, m)) for m in treffer):
                rollen[name] = "context"
            break
    return rollen


_BEZUGSSATZ_RE = re.compile(r"\b(?:bindet|binden|anbind|angebunden|Anbindung)", re.IGNORECASE)
#: Woran man erkennt, dass an der Straße selbst gebaut wird.
_BAUWORT_RE = re.compile(
    r"ausbau|ausgebaut|sanier|umbau|umgebaut|neubau|erneuer|instandsetz|straßenbau|fahrbahn|gehweg|radweg"
    r"|fußweg|querung|kreuzung|einmündung|verkehrsberuhig|tempo|sperrung|umleitung|beleuchtung|stellplätz"
    r"|baumaßnahm|bauabschnitt|umgestalt|markierung|ampel|lichtsignal|haltestelle|asphalt|pflaster|parkplatz"
    r"|straßenraum|verkehrsführung|einbahn|schulweg|zebrastreifen|fahrradstraße|straßenverkehr|verkehrssicher",
    re.IGNORECASE)


def _satz(blob: str, m: re.Match) -> str:
    # Satzgrenze ist der Punkt (oder eine Leerzeile zwischen zwei Titeln),
    # nicht der Zeilenumbruch — der PDF-Text der Vorlagen bricht mitten im
    # Satz um („die Straßen\nDießelweg, …").
    anfang = max(blob.rfind(z, 0, m.start()) for z in (".", "!", "?", "\n\n")) + 1
    ende = min((i for i in (blob.find(z, m.end()) for z in (".", "!", "?", "\n\n")) if i >= 0), default=len(blob))
    return blob[anfang:ende]


def _ist_grenzfund(blob: str, m: re.Match) -> bool:
    davor = blob[max(0, m.start() - 40):m.start()]
    danach = blob[m.end():m.end() + 12]
    if _GRENZ_VOR_RE.search(davor):
        return True
    # „… bindet die Straßen Dießelweg und Brahmweg an die Straße Am Schmeel
    # an": ein Satz über das Straßennetz, kein Vorhaben an diesen Straßen.
    if _BEZUGSSATZ_RE.search(_satz(blob, m)):
        return True
    if not re.match(r"\s*(?:bis|und)\s", danach, re.IGNORECASE):
        return False
    return ("zwischen" in davor.lower() or "(" in davor[-3:] or bool(re.search(r"\bvon\b", davor, re.IGNORECASE))
            or re.match(r"\s*bis\s", danach, re.IGNORECASE) is not None)


#: Nachkommastellen der Koordinaten auf der Tafel. Fünf Stellen sind gut ein
#: Meter, mehr braucht keine Karte; OSM und das Geoportal liefern sieben (ein
#: Zentimeter). Die Geometrie war der größte Teil der Tafel-Antwort — gemessen
#: 11/2026: Eversten 27 von 49 KB, Drielaker Moor 66 von 90 KB.
COORDINATE_DECIMALS = 5


def _rounded(value):
    """Eine Koordinate oder eine GeoJSON-Koordinatenliste (beliebig tief) gerundet."""
    if isinstance(value, float):
        return round(value, COORDINATE_DECIMALS)
    if isinstance(value, list):
        return [_rounded(v) for v in value]
    return value


@functools.lru_cache(maxsize=1024)
def _board_geometry(geojson: str, place_name: str | None
                    ) -> tuple[str | None, tuple[float, float] | None]:
    """Die Geometrie eines Orts für die Tafel — als JSON-Text, gerundet — und
    ihr Pin, wo die Geometrie ihn bestimmt (sonst ``None``).

    Eine Straße bekommt nur ihr Stück im Viertel (``place_name``) und ihren
    Pin auf dieses Stück, nicht auf die Mitte der ganzen Straße, die außerhalb
    liegen kann. Flächen bleiben ganz; ohne ``place_name`` wird nur gerundet.

    **Zwischengespeichert, weil das Ergebnis nur an (Geometrie, Ortsbereich)
    hängt.** Der Zuschnitt prüft jeden Stützpunkt gegen alle 31 Polygone und
    war 82 % der Tafel (gemessen 11/2026: 15.185 Punkt-Abfragen je fünf
    Aufrufe von Drielaker Moor). Der Schlüssel ist der GeoJSON-Text selbst,
    nicht der Ort: Ändert die Orts-Pipeline eine Geometrie, ist das ein neuer
    Schlüssel und kein veralteter Treffer. Gehalten wird Text, damit kein
    Aufrufer das gespeicherte Objekt verändern kann. Rund 400 Orte mit
    zusammen 0,4 MB GeoJSON stehen auf allen Tafeln — die Grenze ist Luft.
    """
    from council import geo
    try:
        parsed = json.loads(geojson)
    except (TypeError, ValueError):
        return None, None
    if not isinstance(parsed, dict):
        return None, None
    kind = parsed.get("type")
    pin = None
    if kind in ("LineString", "MultiLineString"):
        geometry = geo.auf_ortsbereich_beschneiden(parsed, place_name) if place_name else parsed
        middle = geo.linien_mittelpunkt(geometry)
        if middle:
            pin = (round(float(middle[0]), COORDINATE_DECIMALS), round(float(middle[1]), COORDINATE_DECIMALS))
    elif kind in ("Polygon", "MultiPolygon"):
        geometry = parsed
    else:
        return None, None
    if not isinstance(geometry, dict):
        return None, pin
    rounded = {**geometry, "coordinates": _rounded(geometry.get("coordinates") or [])}
    return json.dumps(rounded, ensure_ascii=False, separators=(",", ":")), pin


#: Flächenanteile je Umring — die Geometrie ändert sich innerhalb eines
#: Prozesses nicht, und der Register-Lauf fragt je Ortsbereich (31-mal).
_ANTEILE_CACHE: dict[tuple[str, str | None], dict[str, float]] = {}


def _umring_anteile(umring: dict) -> dict[str, float]:
    """Flächenanteil eines Bebauungsplan-Umrings je Ortsbereich (Summe 1)."""
    from council import geo
    schluessel = (umring["key"], umring.get("updated_at"))
    if schluessel not in _ANTEILE_CACHE:
        try:
            anteile = geo.ortsbereiche_der_geometrie(json.loads(umring["geojson"]))
        except (TypeError, ValueError):
            anteile = {}
        gesamt = sum(anteile.values()) or 1
        _ANTEILE_CACHE[schluessel] = {name: n / gesamt for name, n in anteile.items()}
    return _ANTEILE_CACHE[schluessel]


def _ortsklammer(titel: str) -> str | None:
    """Die Ortsangabe in Klammern eines Plantitels, vereinheitlicht —
    „(nördlich Eßkamp / östlich Südbäke)" = „(nördlich Eßkamp/östlich Südbäke)".
    Eine Klammer mit Fraktion oder Datum ist keine Ortsangabe."""
    for m in re.finditer(r"\(([^()]{6,})\)", titel or ""):
        inhalt = m.group(1)
        if re.search(r"fraktion|gruppe|vom\s+\d|\d{1,2}\.\d{1,2}\.\d{2,4}|antrag|bericht", inhalt, re.IGNORECASE):
            continue
        return re.sub(r"\s*/\s*", "/", re.sub(r"\s+", " ", inhalt.strip().lower()))
    return None


def _match_projects(old: dict[int, set[int]], new: list[set[int]]) -> list[int | None]:
    """Je neuem Vorhaben das bisherige, dessen id es erbt — oder ``None``.

    Gierig über die gemeinsamen Beschlüsse: das Paar mit den meisten zuerst,
    bei Gleichstand das mit dem größeren Anteil (Jaccard), dann die kleinere
    alte id. Jedes alte Vorhaben vererbt höchstens einmal — teilt sich eins in
    zwei, behält die größere Hälfte die id, die andere ist neu.
    """
    paare = []
    for i, ids in enumerate(new):
        for pid, alt in old.items():
            gemeinsam = len(ids & alt)
            if gemeinsam:
                paare.append((-gemeinsam, -gemeinsam / len(ids | alt), pid, i))
    paare.sort()
    out: list[int | None] = [None] * len(new)
    vergeben: set[int] = set()
    for _g, _j, pid, i in paare:
        if out[i] is None and pid not in vergeben:
            out[i] = pid
            vergeben.add(pid)
    return out


def _months_ago(months: int) -> str:
    heute = date.today()
    monat = heute.month - months
    jahr = heute.year
    while monat <= 0:
        monat += 12
        jahr -= 1
    return date(jahr, monat, min(heute.day, 28)).isoformat()


def project_key_ids(project: dict) -> list[int]:
    """Hilfe für Tests und Skripte: die Beschluss-IDs eines Vorhabens, sortiert."""
    return sorted({int(i) for i in project.get("decision_ids") or []})


__all__ = ["ViertelMixin", "PROJECT_MIN_CONFIDENCE", "PROJECT_REPORTS_PER_ACCOUNT", "CANDIDATE_MONTHS",
           "CANDIDATE_MIN_SHARE", "project_key_ids", "ortsrollen", "json"]
