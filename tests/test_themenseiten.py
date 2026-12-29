"""Curated topic pages (flag ``themenseiten``): endpoint visibility, linking
metadata, pinned Lotti context, and flag gating."""
from __future__ import annotations

import re
import sys
from collections import Counter
from pathlib import Path

from fastapi.testclient import TestClient

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "web" / "backend"))

from council import akte_suche, matters, page_context, themenakten, themenakten_grundlage, themenakten_modell
from council.store import CouncilStore


def _build_store(tmp_path) -> CouncilStore:
    store = CouncilStore(str(tmp_path / "themenseiten.sqlite"))
    c = store._conn
    c.executemany(
        "INSERT INTO council_sessions (ksinr, committee, session_date, session_time, "
        "location, fetched_at) VALUES (?, ?, ?, '', '', '2026-12-01')",
        [
            (100, "Ausschuss für Stadtgrün", "2007-02-08"),
            (102, "Rat", "2024-04-15"),
            (104, "Rat", "2025-12-15"),
            (105, "Rat", "2026-04-13"),
            (107, "Rat", "2026-06-01"),
            (110, "Ausschuss für Finanzen", "2026-12-02"),
            (111, "Rat", "2026-12-02"),
        ],
    )
    c.executemany(
        "INSERT INTO council_templates (kvonr, template_number, title, raw_text, fetched_at) "
        "VALUES (?, ?, ?, ?, '2026-12-01')",
        [
            (10, "07/0095", "Neubau LzO Straßburger Straße / Maastrichter Straße", "LzO"),
            (12, "24/0158", "Stadionneubau Maastrichter Straße - Beschluss", "Grundsatzbeschluss"),
            (14, "25/0875", "Richtlinien über die Überlassung des Marschwegstadions", "Marschweg"),
            (15, "26/0172", "Bebauungsplan 831 (Stadion Maastrichter Straße) - Satzungsbeschluss", "B-Plan 831"),
            (17, "26/0396", "Stadion Oldenburg GmbH & Co. KG: Stadionneubau Maastrichter Straße - Beschluss", "57,339 Mio"),
            (19, "26/0944", "Stadionneubau Maastrichter Straße: Gesamtkosten und EU-Beihilferahmen", "75 Mio"),
            (20, "26/0999", "Stadionneubau Maastrichter Straße: Vertrauliche Vertragsverhandlung", "Geheim"),
        ],
    )
    # Public open deliberation for 26/0944, non-public deliberation for 26/0999.
    c.executemany(
        "INSERT INTO council_deliberations (id, kvonr, date, committee, is_public, result, ksinr, fetched_at) "
        "VALUES (?, ?, ?, ?, ?, ?, ?, '2026-12-01')",
        [
            (501, 19, "2026-12-02", "Ausschuss für Finanzen", 1, "Kenntnisnahme", 110),
            (502, 20, "2026-12-02", "Ausschuss für Finanzen", 0, "Kenntnisnahme", 110),
        ],
    )
    c.executemany(
        "INSERT INTO council_agenda_items (id, ksinr, item_number, title, "
        "template_number, kvonr, is_public) VALUES (?, ?, ?, ?, ?, ?, ?)",
        [
            (901, 110, "Ö 16.4", "Stadionneubau: Gesamtkosten", "26/0944", 19, 1),
            (902, 110, "N 1", "Stadionneubau: Vertrauliche Vertragsverhandlung", "26/0999", 20, 0),
            (903, 107, "N 2", "Stadionneubau: Nichtöffentlicher Einzelpunkt", None, None, 0),
            # The same template again, later that day in the council.
            (904, 111, "Ö 7", "Stadionneubau: Gesamtkosten (Gruppe Beispiel vom 18.11.2026) - Bericht",
             "26/0944", 19, 1),
        ],
    )
    c.executemany(
        "INSERT INTO council_decisions (id, ksinr, position, item_number, title, "
        "template_number, kind, outcome, summary) VALUES (?, ?, ?, ?, ?, ?, 'decision', ?, ?)",
        [
            (33552, 100, 1, "1", "Neubau LzO Straßburger Straße / Maastrichter Straße",
             "07/0095", "noted", "LzO-Neubau zur Kenntnis genommen."),
            (19127, 102, 1, "8", "Stadionneubau Maastrichter Straße",
             "24/0158", "accepted", "Grundsatzbeschluss für das Stadion mit 10.000 Plätzen."),
            (20588, 104, 1, "9", "Richtlinien über die Überlassung des Marschwegstadions",
             "25/0875", "accepted", "Nutzungsrichtlinien Marschwegstadion beschlossen."),
            (20885, 105, 1, "6.2", "Bebauungsplan 831 (Stadion Maastrichter Straße) - Satzungsbeschluss",
             "26/0172", "accepted", "Bebauungsplan 831 als Satzung beschlossen."),
            (20947, 107, 1, "6.1", "Stadion Oldenburg GmbH & Co. KG: Stadionneubau Maastrichter Straße - Beschluss",
             "26/0396", "accepted", "Vergabe zum Pauschalpreis von 57,339 Mio. Euro beschlossen."),
            (20987, 107, 2, "6.3", "Beauftragung Totalunternehmer Stadionneubau erst nach EU-Rückmeldung",
             None, "rejected", "Der Rat lehnte den Antrag ab."),
            (29999, 107, 9, "N 2", "Stadionneubau: Nichtöffentlicher Einzelpunkt",
             None, "accepted", "Sollte nicht öffentlich erscheinen."),
        ],
    )
    c.executemany(
        "INSERT INTO council_entities (id, slug, name, kind, n) VALUES (?, ?, ?, ?, ?)",
        [
            (1, "maastrichter-strasse", "Maastrichter Straße", "place", 51),
            (2, "stadionneubau-maastrichter-strasse", "Stadionneubau Maastrichter Straße", "project", 16),
            (3, "stadion-maastrichter-strasse", "Stadion Maastrichter Straße", "project", 18),
            (4, "marschwegstadion", "Marschwegstadion", "place", 45),
        ],
    )
    c.executemany(
        "INSERT INTO council_entity_links (entity_id, decision_id) VALUES (?, ?)",
        [
            (1, 33552), (1, 19127), (1, 20885), (1, 20947),
            (2, 19127), (2, 20947),
            (3, 20885), (3, 20947),
            (4, 20588),
        ],
    )
    c.execute(
        "INSERT INTO council_press (id, url, title, date, text, fetched_at) "
        "VALUES (3112, 'https://example.org/p3112', "
        "'Stadion-Neubau: EU und Kommunalaufsicht geben grünes Licht', '2026-08-12', "
        "'EU genehmigt Beihilfe für Stadionneubau Maastrichter Straße.', '2026-12-01')"
    )
    c.commit()
    return store


def test_endpoint_404_when_flag_off_or_unmaterialized_or_unknown(tmp_path, monkeypatch):
    from app.deps import get_council_store
    from app.main import app

    store = _build_store(tmp_path)
    app.dependency_overrides[get_council_store] = lambda: store
    try:
        client = TestClient(app)

        # Flag off: 404 on dossier endpoint, null linking fields on entity & decision.
        monkeypatch.setenv("FEATURE_FLAGS", "")
        assert client.get("/api/council/themenakte/stadion-maastrichter-strasse").status_code == 404
        ent_off = client.get("/api/council/entity/stadion-maastrichter-strasse")
        assert ent_off.status_code == 200
        assert ent_off.json()["themenakte"] is None
        dec_off = client.get("/api/council/decision/20947")
        assert dec_off.status_code == 200
        assert dec_off.json()["themenakte"] is None

        # Flag on, but not materialized yet: still 404 and null (no recompute on request).
        monkeypatch.setenv("FEATURE_FLAGS", "themenseiten")
        assert client.get("/api/council/themenakte/stadion-maastrichter-strasse").status_code == 404
        assert client.get("/api/council/entity/stadion-maastrichter-strasse").json()["themenakte"] is None
        assert client.get("/api/council/decision/20947").json()["themenakte"] is None

        # Materialize: unknown key stays 404, known key succeeds.
        matters.build(store)
        assert client.get("/api/council/themenakte/gibts-nicht").status_code == 404
        assert client.get("/api/council/themenakte/stadion-maastrichter-strasse").status_code == 200
    finally:
        app.dependency_overrides.pop(get_council_store, None)
        store.close()


def test_endpoint_visibility_outcomes_and_linking(tmp_path, monkeypatch):
    from app.deps import get_council_store
    from app.main import app

    store = _build_store(tmp_path)
    matters.build(store)
    monkeypatch.setenv("FEATURE_FLAGS", "themenseiten")
    app.dependency_overrides[get_council_store] = lambda: store
    try:
        client = TestClient(app)
        resp = client.get("/api/council/themenakte/stadion-maastrichter-strasse")
        assert resp.status_code == 200
        data = resp.json()

        assert data["key"] == "stadion-maastrichter-strasse"
        assert data["page_slug"] == "stadion-maastrichter-strasse"
        assert data["stand"] == "2026-12-02"
        assert len(data["beispielfragen"]) == 3

        # The timeline runs from the oldest year to the newest, each station once.
        jahre = [j["jahr"] for j in data["zeitstrahl"]]
        assert jahre == sorted(jahre, key=lambda j: j or "9999") and len(jahre) == len(set(jahre))
        stationen = [e["href"] for j in data["zeitstrahl"] for e in j["rat"]]
        assert {f"/council/decision?id={i}" for i in (19127, 20885, 20947)} <= set(stationen)
        assert len(stationen) == len(set(stationen))
        assert "/council/decision?id=29999" not in stationen

        # Non-public template (kvonr=20 / 26/0999) and non-public decision (29999)
        # must never leak into the timeline or subtopic entries.
        all_entries = [e for st in data["teilthemen"] for e in st["eintraege"]]
        all_entry_ids = {(e["art"], e["id"]) for e in all_entries}
        assert ("template", 20) not in all_entry_ids
        assert ("decision", 29999) not in all_entry_ids
        assert ("template", 19) in all_entry_ids
        assert ("press", 3112) in all_entry_ids

        # Accepted vs rejected decisions are clearly distinguished by outcome.
        by_dec_id = {e["id"]: e for e in all_entries if e["art"] == "decision"}
        assert by_dec_id[20947]["outcome"] == "accepted"
        assert by_dec_id[20987]["outcome"] == "rejected"
        assert by_dec_id[20947]["outcome_label"] != by_dec_id[20987]["outcome_label"]

        # Linking metadata on entities and decisions.
        expected_link = {
            "key": "stadion-maastrichter-strasse",
            "title": themenakten.STADION_THEMENAKTE.title,
            "page_slug": "stadion-maastrichter-strasse",
            "topic_name": "Stadion Maastrichter Straße",
        }
        assert client.get("/api/council/entity/stadion-maastrichter-strasse").json()["themenakte"] == expected_link
        assert client.get("/api/council/entity/stadionneubau-maastrichter-strasse").json()["themenakte"] == expected_link
        assert client.get("/api/council/entity/maastrichter-strasse").json()["themenakte"] is None
        assert client.get("/api/council/entity/marschwegstadion").json()["themenakte"] is None
        assert client.get("/api/council/decision/20947").json()["themenakte"] == expected_link
        assert client.get("/api/council/decision/33552").json()["themenakte"] is None
    finally:
        app.dependency_overrides.pop(get_council_store, None)
        store.close()


def test_pinned_dossier_neutral_vs_excluded_query(tmp_path, monkeypatch):
    store = _build_store(tmp_path)
    matters.build(store)
    try:
        monkeypatch.setenv("FEATURE_FLAGS", "akten-suche,themenakten,themenseiten")
        unrelated_candidates = [{"id": 33552}]

        # Neutral question without dossier_key does NOT activate Stadion dossier.
        without_pin = akte_suche.material(store, "Was kostet der Bau?", unrelated_candidates)
        assert not without_pin.get("curated")

        # Neutral question WITH dossier_key activates Stadion dossier (even with empty candidates).
        with_pin = akte_suche.material(
            store, "Was kostet der Bau?", unrelated_candidates,
            dossier_key=themenakten.STADION_KEY,
        )
        assert with_pin.get("curated") is True
        dec_ids = {d["id"] for d in with_pin["decisions"]}
        assert 20947 in dec_ids
        assert 33552 not in dec_ids

        followup = akte_suche.material(
            store, "Und wer hat dagegen gestimmt?", [],
            dossier_key=themenakten.STADION_KEY,
        )
        assert followup.get("curated") is True
        assert 20947 in {d["id"] for d in followup["decisions"]}

        # Excluded queries remain unaffected even with pinned dossier_key.
        for excluded_q in (
            "Was wurde zum Marschwegstadion beschlossen?",
            "Was hat der Rat zum Neubau der LzO beschlossen?",
        ):
            assert themenakten.match_dossier(
                store, excluded_q, [20588], allow_compute=False,
                dossier_key=themenakten.STADION_KEY,
            ) is None
            res = akte_suche.material(
                store, excluded_q, [{"id": 20588}],
                dossier_key=themenakten.STADION_KEY,
            )
            assert not res.get("curated")

        # Without `themenakten`, dossier_key stays inactive.
        monkeypatch.setenv("FEATURE_FLAGS", "akten-suche,themenseiten")
        off_res = akte_suche.material(
            store, "Was kostet der Bau?", unrelated_candidates,
            dossier_key=themenakten.STADION_KEY,
        )
        assert not off_res.get("curated")
    finally:
        store.close()


def test_page_context_entity_lines_flag_gate(tmp_path, monkeypatch):
    store = _build_store(tmp_path)
    matters.build(store)
    try:
        monkeypatch.setenv("FEATURE_FLAGS", "")
        lines_off = "\n".join(page_context.entity_lines(store, themenakten.STADION_KEY))
        assert "Meilensteine der Akte:" not in lines_off

        monkeypatch.setenv("FEATURE_FLAGS", "themenseiten")
        lines_on = "\n".join(page_context.entity_lines(store, themenakten.STADION_KEY))
        assert themenakten.STADION_THEMENAKTE.title in lines_on
        assert "Meilensteine der Akte:" in lines_on
        assert "Nr. 20947" in lines_on
    finally:
        store.close()


def test_preview_thema_curated_dossier_flag_and_scope(tmp_path, monkeypatch):
    from app.deps import get_council_store
    from app.main import app

    store = _build_store(tmp_path)
    app.dependency_overrides[get_council_store] = lambda: store
    try:
        client = TestClient(app)

        # Flag off: bare entity preview even for the dossier's page_slug.
        monkeypatch.setenv("FEATURE_FLAGS", "")
        off_resp = client.get("/api/council/preview/thema/stadion-maastrichter-strasse")
        assert off_resp.status_code == 200
        off_data = off_resp.json()
        assert off_data["title"] == "Stadion Maastrichter Straße — 18 Beschlüsse"
        assert off_data["description"] != themenakten.STADION_THEMENAKTE.public_description

        # Flag on, not materialized yet: still bare entity preview.
        monkeypatch.setenv("FEATURE_FLAGS", "themenseiten")
        unmat_resp = client.get("/api/council/preview/thema/stadion-maastrichter-strasse")
        assert unmat_resp.status_code == 200
        assert unmat_resp.json() == off_data

        # Materialize: page_slug carries dossier title and public description.
        matters.build(store)
        curated_resp = client.get("/api/council/preview/thema/stadion-maastrichter-strasse")
        assert curated_resp.status_code == 200
        curated = curated_resp.json()
        assert curated["title"] == "Stadionneubau Maastrichter Straße"
        assert curated["page_title"] == "Stadionneubau Maastrichter Straße · Oldenburger Stadtrat | Ratslotse"
        assert curated["description"] == themenakten.STADION_THEMENAKTE.public_description

        # Neighbouring entity linking to the dossier stays on its bare entity preview.
        neighbour_resp = client.get("/api/council/preview/thema/stadionneubau-maastrichter-strasse")
        assert neighbour_resp.status_code == 200
        neighbour = neighbour_resp.json()
        assert neighbour["title"] == "Stadionneubau Maastrichter Straße — 16 Beschlüsse"
        assert neighbour["description"] != themenakten.STADION_THEMENAKTE.public_description

        # Unrelated topic and unknown slug behave as before.
        other_resp = client.get("/api/council/preview/thema/marschwegstadion")
        assert other_resp.status_code == 200
        assert other_resp.json()["title"] == "Marschwegstadion — 45 Beschlüsse"
        assert client.get("/api/council/preview/thema/gibts-nicht").status_code == 404

        # Flag turned back off with materialized data: reverts to bare entity preview.
        monkeypatch.setenv("FEATURE_FLAGS", "")
        assert client.get("/api/council/preview/thema/stadion-maastrichter-strasse").json() == off_data
    finally:
        app.dependency_overrides.pop(get_council_store, None)


def test_upcoming_only_public_points_and_stand_not_in_future(tmp_path, monkeypatch):
    """Two days before a session: the page announces its public point, never
    the non-public one, and "Stand" stays on what has already happened."""
    import datetime

    class TwoDaysBefore(datetime.date):
        @classmethod
        def today(cls):
            return cls(2026, 11, 30)

    store = _build_store(tmp_path)
    try:
        matters.build(store)
        monkeypatch.setattr(themenakten, "date", TwoDaysBefore)
        scope = themenakten.load_dossier(store, "stadion-maastrichter-strasse", allow_compute=False)
        view = themenakten.public_dossier_view(store, scope)

        assert [(t["date"], t["when_label"], t["date_label"]) for t in view["anstehend"]] == [
            ("2026-12-02", "in 2 Tagen", "Mittwoch, 2. Dezember 2026"),
        ]
        # One template in two sessions of the day is one point with two stops;
        # the non-public point of session 110 appears nowhere.
        assert [(p["title"], [(s["ksinr"], s["top"]) for s in p["stationen"]])
                for p in view["anstehend"][0]["punkte"]] == [
            ("Stadionneubau: Gesamtkosten", [(110, "16.4"), (111, "7")]),
        ]
        assert view["stand"] == "2026-08-12"

        # Figures only with a public decision behind them: of the cost figure
        # the two parts whose decision this fixture holds (loan and grant have
        # their own), and no yearly deficits without the business plan.
        assert [(k["value"], [t["label"] for t in k["teile"]]) for k in view["kennzahlen"]] == [
            ("10.604", ["Sitzplätze", "Stehplätze", "Business-Seats", "Logenplätze", "Rollstuhlplätze"]),
            ("59,7", ["Pauschalpreis der Baufirma", "Baunebenkosten"]),
        ]
        # The state line follows the steps: last reached, first open. The
        # approval from Brussels is no council decision — reached by its date.
        assert view["status_label"] == "Vorarbeiten begonnen · Baubeginn geplant für Juli 2027"
        assert [(ph["label"], ph["date"]) for ph in view["phasen"] if ph["erreicht"]] == [
            ("Neubau beschlossen", "2024-04-15"), ("Bebauungsplan 831", "2026-04-13"),
            ("Bauvertrag", "2026-06-01"), ("EU-Beihilfe genehmigt", "2026-08-12"),
            ("Erster Spatenstich", "2026-10-01"),
        ]
        # A fact stands only with its source: the rows whose decision this
        # fixture lacks (company, tenant, plot) are left out, not shown bare.
        assert [(f["label"], f["quelle"]["label"]) for f in view["steckbrief"]] == [
            ("Ort", "Rat · 15.04.2024"), ("Baufirma", "Stadt Oldenburg · 05.06.2026"),
            ("Ausbau", "Rat · 15.04.2024"),
        ]
        # Chapters: sources are numbered in the order the text first cites
        # them, and only those that are public here — the guarantee and the plot
        # transfer are not in this fixture.
        kosten = next(k for k in view["kapitel"] if k["key"] == "kosten")
        assert [(q["nr"], q["label"]) for q in kosten["quellen"]] == [
            (1, "26/0396 · Rat · 01.06.2026"), (2, "Stadt Oldenburg · 08.05.2026"),
            (3, "26/0944 · Ausschuss für Finanzen · 02.12.2026"), (4, "Stadt Oldenburg · 22.12.2026"),
        ]
        zitiert = {z["nr"] for t in kosten["teile"] for x in (*t["stuecke"], *t["zeilen"]) for z in x["quellen"]}
        assert zitiert == {1, 2, 3, 4}
        # No marker reaches the page as text.
        assert not [t["text"] for k in view["kapitel"] for t in k["teile"] if "[[" in (t["text"] or "")]
    finally:
        store.close()


def test_chapters_name_a_source_for_every_statement():
    """Guard for "no statement without its source": in every curated chapter
    each paragraph ends on a marker, each marker names a source of its
    chapter, a page only for an attachment or minutes, and no source stands
    unused. The same for a party's position, its answer in the table and the
    steps of a series that moved."""
    fehler: list[str] = []
    for dossier in themenakten.THEMENAKTEN.values():
        for ch in dossier.chapters:
            quellen = {src.ref: src for src in ch.sources}
            if len(quellen) != len(ch.sources):
                fehler.append(f"{dossier.key}/{ch.key}: two sources share a ref")
            benutzt: set[str] = set()
            for part in ch.parts:
                marken = [m.group(1) for m in themenakten.CITATION_MARKER.finditer(part.text)]
                marken += [c for _a, _b, c in part.rows]
                if part.text and not part.text.rstrip().endswith("]]"):
                    fehler.append(f"{dossier.key}/{ch.key}/{part.title!r}: the last sentence names no source")
                if "[[" in themenakten.CITATION_MARKER.sub("", part.text):
                    fehler.append(f"{dossier.key}/{ch.key}/{part.title!r}: a marker the pattern does not read")
                for marke in marken:
                    for roh in marke.split(","):
                        ref, _, seite = roh.strip().partition(":")
                        if ref not in quellen:
                            fehler.append(f"{dossier.key}/{ch.key}/{part.title!r}: [[{ref}]] is no source of the chapter")
                            continue
                        benutzt.add(ref)
                        if seite and not (seite.isdigit() and (quellen[ref].document_id or quellen[ref].ksinr)):
                            fehler.append(f"{dossier.key}/{ch.key}/{part.title!r}: [[{roh.strip()}]] names a page, "
                                          "but the source is neither an attachment (document_id) nor minutes (ksinr)")
            fehler += [f"{dossier.key}/{ch.key}: source {ref!r} is cited nowhere" for ref in quellen if ref not in benutzt]
            # What grows beyond three parts is split — on a page with many chapters.
            if len(dossier.chapters) > 4 and len(ch.parts) > 3:
                fehler.append(f"{dossier.key}/{ch.key}: {len(ch.parts)} parts, at most three with this many chapters")
            # The figure on a tile is one of the chapter's text, where its source is.
            text = " ".join([p.text for p in ch.parts] + [r[1] for p in ch.parts for r in p.rows])
            fehler += [f"{dossier.key}/{ch.key}: the tile says {ch.fact[0]!r}, the text does not name {zahl}"
                       for zahl in re.findall(r"\d[\d.]*", ch.fact[0]) if zahl not in text]
        kapitel = {ch.key for ch in dossier.chapters}
        for shift in dossier.shifts:
            fehler += [f"{dossier.key}/{shift.title!r}: the step of {st.said_label} names no source"
                       for st in shift.steps if not (st.ksinr and st.page) and not st.source_url and not st.matter_key]
        fehler += [f"{dossier.key}: block {b.title!r} points to chapter {b.chapter!r}, which does not exist"
                   for b in dossier.public_blocks if b.chapter and b.chapter not in kapitel]
        # A position by hand names the page behind each statement and a party
        # the register knows; an answer in the table rests on one of these pages.
        seiten = {stance.party: set(stance.sources) for stance in dossier.stances}
        for frage in dossier.party_questions:
            for a in frage.answers:
                if a.kind not in themenakten_modell.ANSWER_KINDS or not (a.ksinr and a.page):
                    fehler.append(f"{dossier.key}/{frage.year}/{a.party}: answer without kind or page of the minutes")
                if a.party in seiten and (a.ksinr, a.page) not in seiten[a.party]:
                    fehler.append(f"{dossier.key}/{frage.year}/{a.party}: page {a.page} of {a.ksinr} is not in the position")
                if themenakten_grundlage._partei(a.party) != a.party:
                    fehler.append(f"{dossier.key}/{frage.year}/{a.party}: not a party label of council.parties")
        for stance in dossier.stances:
            if not stance.text.rstrip().endswith("]]") or "[[" in themenakten_modell.MINUTES_MARKER.sub("", stance.text):
                fehler.append(f"{dossier.key}/{stance.party}: the position needs [[ksinr:page]] behind its statements")
            if themenakten_grundlage._partei(stance.party) != stance.party:
                fehler.append(f"{dossier.key}/{stance.party}: not a party label of council.parties")
        doppelt = [p for p, n in Counter(s.party for s in dossier.stances).items() if n > 1]
        fehler += [f"{dossier.key}/{p}: two positions for one party" for p in doppelt]
        # The timeline names stations by their key: a typo would drop one silently.
        stationen = {k for k, _ in dossier.stations}
        fehler += [f"{dossier.key}: station {k!r} is not in key_matter_keys" for k in stationen - set(dossier.key_matter_keys)]
        fehler += [f"{dossier.key}: phase {ph.label!r} is a council decision without a station"
                   for ph in dossier.phases if stationen and ph.matter_key and ph.matter_key not in stationen]
        if len(dossier.beispielfragen_kurz) != len(dossier.beispielfragen):
            fehler.append(f"{dossier.key}: every example question needs its short form")
        # A place drawn by hand is an outline in Oldenburg, written as (lon, lat).
        if dossier.site and (len(dossier.site) < 3 or any(
                not (8.0 < lon < 8.4 and 53.0 < lat < 53.3) for lon, lat in dossier.site)):
            fehler.append(f"{dossier.key}: site needs at least three points as (lon, lat) inside Oldenburg")
        if dossier.site and dossier.site_plan:
            fehler.append(f"{dossier.key}: either site or site_plan")
    assert not fehler, "Chapter sources in council/themenakten.py:\n" + "\n".join(fehler)


def test_every_topic_page_has_a_title_picture_and_a_free_photo_names_its_licence():
    """Guard for two rules: a topic page never goes out without a title
    picture, and a photo from outside the council documents — at the head or
    in a chapter — lies in the repo in its widths, names author and licence at the picture and links its
    source — the licence asks for exactly that."""
    ordner = Path(themenakten.__file__).parent / "themenbilder"
    quellen = (ordner / "QUELLEN.md").read_text(encoding="utf-8")
    fehler: list[str] = []
    for dossier in themenakten.THEMENAKTEN.values():
        if not dossier.images:
            fehler.append(f"{dossier.key}: no title picture")
        for ch in dossier.chapters:
            if ch.image is None and not all(ch.fact):
                fehler.append(f"{dossier.key}/{ch.key}: a tile needs a picture or a fact")
            # The credit of the dossier stands at the head; a chapter picture brings its own.
            if ch.image is not None and not ch.image.credit:
                fehler.append(f"{dossier.key}/{ch.key}: chapter picture without credit")
        for img in themenakten.pictures(dossier):
            if not img.file:
                if not img.document_id or img.page < 1:
                    fehler.append(f"{dossier.key}: picture without attachment page or file")
                continue
            title = img == dossier.images[dossier.title_image]
            for w in (400, 640, 1280) if title else (640, 1280):
                if not (ordner / f"{img.file}-{w}.jpg").is_file():
                    fehler.append(f"{dossier.key}: {img.file}-{w}.jpg is missing")
            if "CC" not in img.credit and "gemeinfrei" not in img.credit.lower():
                fehler.append(f"{dossier.key}: {img.file} names no licence in its credit")
            if not img.credit_url.startswith("https://"):
                fehler.append(f"{dossier.key}: {img.file} links no source")
            if f"`{img.file}`" not in quellen:
                fehler.append(f"{dossier.key}: {img.file} has no line in QUELLEN.md")
    assert not fehler, "\n".join(fehler)


def test_page_foot_counts_only_what_the_register_holds_and_what_is_public():
    """Guard for "Grundlage dieser Seite": the foot states how much was read
    for a topic page. A number there must come from the entries of the
    reading register, a page counts as read only inside an attachment's
    outline, and an attachment of a template that is not public on the page
    is neither listed nor counted."""
    from council import themenakten_grundlage as grundlage

    fehler: list[str] = []
    for datei in sorted((Path(themenakten.__file__).parent / "themenakten_sichtung").glob("*.json")):
        key = datei.stem
        if key not in themenakten.THEMENAKTEN:
            fehler.append(f"{key}: register without a topic page")
            continue
        reg = grundlage.register(key)
        assert reg is not None
        for a in reg["anlagen"]:
            gedeckt = {s for g in a["gliederung"] for s in range(g["von"], g["bis"] + 1)}
            if not 0 <= a["doppelt"] <= a["gelesen"] <= len(gedeckt) or (gedeckt and max(gedeckt) > a["seiten"]):
                fehler.append(f"{key}: attachment {a['document_id']} counts {a['gelesen']} pages read, "
                              f"outline covers {len(gedeckt)} of {a['seiten']}")
            if not a["vorlagen"] or not a["worum"]:
                fehler.append(f"{key}: attachment {a['document_id']} without template or summary")
        for d in reg["debatten"]:
            if d["beitraege"] < 1 or not d["positionen"] or not all(p["fraktion"] and p["satz"] for p in d["positionen"]):
                fehler.append(f"{key}: debate {d['ksinr']}-{d['top']} without speeches or positions")
    assert not fehler, "\n".join(fehler)

    class _Store:
        def protokoll_urls_fuer(self, ksinrs):
            return {k: f"https://example.org/protokoll/{k}" for k in ksinrs}

    key = "caecilienbruecke"
    reg = grundlage.register(key)
    alle = {v for a in reg["anlagen"] for v in a["vorlagen"]}
    voll = grundlage.counts(_Store(), key, alle)
    listen = grundlage.lists(_Store(), key, alle)
    assert voll["anlagen"] == len(listen["anlagen"]) == len(reg["anlagen"])
    assert voll["debatten"] == len(listen["debatten"]) == len(reg["debatten"])
    # A page that repeats one of an older attachment is counted once.
    assert voll["seiten_gelesen"] == sum(a["gelesen"] - a["doppelt"] for a in reg["anlagen"])
    assert voll["seiten"] == voll["seiten_gelesen"] + voll["seiten_doppelt"] + voll["seiten_ohne_text"]
    assert voll["wortbeitraege"] == sum(d["beitraege"] for d in listen["debatten"])
    # One template taken off the page: its attachments leave list and count.
    eine = sorted(alle)[0]
    weniger = grundlage.counts(_Store(), key, alle - {eine})
    weg = [a for a in reg["anlagen"] if set(a["vorlagen"]) <= {eine}]
    assert weg and weniger["anlagen"] == voll["anlagen"] - len(weg)
    assert weniger["seiten"] == voll["seiten"] - sum(a["seiten"] for a in weg)
    # No template public and no minutes: nothing to state.

    class _Leer:
        def protokoll_urls_fuer(self, ksinrs):
            return {}

    assert grundlage.counts(_Leer(), key, set()) is None
    assert grundlage.counts(_Store(), "gibts-nicht", alle) is None


def _model_says(monkeypatch, content: str) -> list[dict]:
    """Let the analysis model answer ``content``; returns the calls it got."""
    from types import SimpleNamespace

    from council import qa

    calls: list[dict] = []

    def chat_complete(**kwargs):
        calls.append(kwargs)
        return SimpleNamespace(choices=[SimpleNamespace(message=SimpleNamespace(content=content))])

    qa._ANALYSE_CACHE.clear()
    monkeypatch.setattr(qa.llm, "chat_complete", chat_complete)
    return calls


def _decision_says(monkeypatch, result):
    from council import qa

    calls: list[dict] = []

    def decide(**kwargs):
        calls.append(kwargs)
        if isinstance(result, BaseException):
            raise result
        return result

    qa._ANALYSE_CACHE.clear()
    monkeypatch.setattr(qa.llm, "decide", decide)
    return calls


def test_topic_page_analysis_reads_the_judgement_and_searches_decisions_only(monkeypatch):
    """Topic-page analysis runs ``llm.decide`` first and falls through to the
    short chat analysis only when undecided, unclear, a party question or on
    error; both paths emit a valid decisions-only plan."""
    from council import qa
    from kern import llm

    # Confident no -> on_topic False, no chat call at all.
    chat_calls = _model_says(monkeypatch, "{}")
    dec_calls = _decision_says(monkeypatch, {
        "zum_thema": {"type": "noul", "noul": 0.03},
        "typ": {"type": "choice", "choice": "money"},
        "eng": {"type": "noul", "noul": 0.9},
        "unklar": {"type": "noul", "noul": 0.02},
    })
    fremd = qa.analyse_topic_question("Was kostet das Stadion?", topic="Cäcilienbrücke — Neubau")
    assert fremd["on_topic"] is False
    assert fremd["weg"] == "entscheidung"
    assert len(dec_calls) == 1 and chat_calls == []

    # Confident yes -> typed result, valid decisions-only plan, no chat call;
    # with history, the topic title is added to `terms`.
    chat_calls = _model_says(monkeypatch, "{}")
    dec_calls = _decision_says(monkeypatch, {
        "zum_thema": {"type": "noul", "noul": 0.95},
        "typ": {"type": "choice", "choice": "money"},
        "eng": {"type": "noul", "noul": 0.85},
        "unklar": {"type": "noul", "noul": 0.05},
    })
    ja = qa.analyse_topic_question("Was kostet das?", topic="Cäcilienbrücke — Neubau")
    assert ja["on_topic"] is True
    assert ja["weg"] == "entscheidung"
    assert (ja["question"], ja["terms"], ja["kind"], ja["party"], ja["variants"],
            ja["eng"], ja["unklar"]) == ("Was kostet das?", "Was kostet das?",
                                         "money", None, [], True, False)
    plan = ja["rechercheplan"]
    assert plan["valid"] is True
    assert qa.research_channel_enabled(plan, "decisions", fallback=False) is True
    assert qa.research_channel_enabled(plan, "press", fallback=True) is False
    assert qa.research_channel_enabled(plan, "debates", fallback=True) is False
    assert len(dec_calls) == 1 and chat_calls == []

    mit_verlauf = qa.analyse_topic_question(
        "Was kostet das?", topic="Cäcilienbrücke — Neubau",
        verlauf=[{"question": "Wann wird gebaut?", "answer": "2027"}],
    )
    assert mit_verlauf["terms"] == "Was kostet das? Cäcilienbrücke"
    assert mit_verlauf["weg"] == "entscheidung" and chat_calls == []

    # Undecided (0.4), unclear (0.9), `typ` party, and `decide` raising ->
    # each falls through to the chat path, whose stubbed answer comes back.
    fallbacks = [
        {"zum_thema": {"type": "noul", "noul": 0.4}, "typ": {"type": "choice", "choice": "topic"},
         "eng": {"type": "noul", "noul": 0.1}, "unklar": {"type": "noul", "noul": 0.05}},
        {"zum_thema": {"type": "noul", "noul": 0.9}, "typ": {"type": "choice", "choice": "topic"},
         "eng": {"type": "noul", "noul": 0.1}, "unklar": {"type": "noul", "noul": 0.9}},
        {"zum_thema": {"type": "noul", "noul": 0.9}, "typ": {"type": "choice", "choice": "party"},
         "eng": {"type": "noul", "noul": 0.1}, "unklar": {"type": "noul", "noul": 0.05}},
        llm.EntscheidungFehler("timeout"),
    ]
    for antwort in fallbacks:
        chat_calls = _model_says(
            monkeypatch,
            '{"zum_thema": true, "question": "Wie steht die SPD zur Cäcilienbrücke?", '
            '"terms": "Cäcilienbrücke SPD", "kind": "party", "party": "SPD", "eng": false}',
        )
        _decision_says(monkeypatch, antwort)
        res = qa.analyse_topic_question("Wie steht die SPD dazu?", topic="Cäcilienbrücke — Neubau")
        assert len(chat_calls) == 1
        assert res["weg"] == "llm"
        assert (res["kind"], res["party"], res["on_topic"]) == ("party", "SPD", True)

    # On the chat path a missing field is a yes: the page must not turn a
    # reader away on a model that forgot a key.
    _decision_says(monkeypatch, llm.EntscheidungFehler("timeout"))
    _model_says(monkeypatch, '{"question": "Wann wird gebaut?", "terms": "Baubeginn", "kind": "history"}')
    assert qa.analyse_topic_question("Wann wird gebaut?", topic="Cäcilienbrücke")["on_topic"] is True

    # No JSON on the LLM fallback -> caller takes the general analysis.
    _model_says(monkeypatch, "Das kann ich nicht beurteilen.")
    _decision_says(monkeypatch, llm.EntscheidungFehler("timeout"))
    assert qa.analyse_topic_question("Wann wird gebaut?", topic="Cäcilienbrücke") is None


def test_question_block_sends_another_subject_on_and_lottis_window_does_not(tmp_path, monkeypatch):
    """Asked in the question block of a topic page (``surface: page``), a
    question about something else ends with ``done.other_topic`` — no search,
    nothing stored. A hard exclusion of the dossier gets there without a model
    call of either kind."""
    import json

    from app.deps import get_council_store
    from app.main import app
    from council import qa

    store = _build_store(tmp_path)
    matters.build(store)
    themenakten.load_dossier(store, themenakten.STADION_KEY)
    monkeypatch.setenv("FEATURE_FLAGS", "akten-suche,themenakten,themenseiten")
    app.dependency_overrides[get_council_store] = lambda: store
    monkeypatch.setattr(qa, "analyse_query", lambda *a, **k: (_ for _ in ()).throw(
        AssertionError("the general analysis must not run for the question block")))

    def ask(client, question: str, surface: str) -> list[dict]:
        screen = {"route": "/council/thema", "surface": surface,
                  "refs": {"slug": "stadion-maastrichter-strasse"}}
        with client.stream("POST", "/api/council/ask", json={"question": question, "screen": screen}) as r:
            assert r.status_code == 200
            text = "".join(r.iter_text())
        return [json.loads(line[6:]) for line in text.splitlines() if line.startswith("data: ")]

    try:
        client = TestClient(app)
        client.post("/api/auth/register", json={
            "display_name": "Testkonto", "email": "frage@example.org", "password": "password123"})

        chat_calls = _model_says(monkeypatch, "{}")
        dec_calls = _decision_says(monkeypatch, {
            "zum_thema": {"type": "noul", "noul": 0.04},
            "typ": {"type": "choice", "choice": "topic"},
            "eng": {"type": "noul", "noul": 0.2},
            "unklar": {"type": "noul", "noul": 0.05},
        })
        events = ask(client, "Wann tagt der Rat das nächste Mal?", "page")
        assert len(dec_calls) == 1 and chat_calls == []
        assert not {"sources", "suggestions"} & {e["type"] for e in events}
        assert events[-1]["other_topic"] is True
        assert "conversation_id" not in events[-1]

        chat_calls = _model_says(monkeypatch, "{}")
        dec_calls = _decision_says(monkeypatch, {})
        events = ask(client, "Was wurde zum Marschwegstadion beschlossen?", "page")
        assert dec_calls == [] and chat_calls == []
        assert events[-1].get("other_topic") is True

        # Lotti's window on the same page answers anything: the same question
        # takes the general path there (which this test forbids, hence the error
        # event instead of an answer — but never `other_topic`).
        events = ask(client, "Wann tagt der Rat das nächste Mal?", "lotti")
        assert not any(e.get("other_topic") for e in events)
    finally:
        app.dependency_overrides.pop(get_council_store, None)
        store.close()


def test_search_finds_the_topic_page_and_only_a_meant_one(monkeypatch):
    """"Stadion" led to the Marschwegstadion, never to the stadium page: the
    list of entities sorts by number of decisions. Every page must answer to its
    own title, and none may claim a neighbour's name."""
    monkeypatch.setenv("FEATURE_FLAGS", "themenseiten")

    class Store:
        def has_curated_dossier(self, _key: str) -> bool:
            return True

    def page(query: str) -> str | None:
        return (themenakten.page_for_search(Store(), query) or {}).get("slug")

    for dossier in themenakten.THEMENAKTEN.values():
        assert page(dossier.title) == themenakten.dossier_page_slug(dossier)
    stadium = page("Stadionneubau Maastrichter Straße")
    assert {page(q) for q in ("Stadion", "stadionneubau", "Bebauungsplan 831", "Was kostet das Stadion?")} == {stadium}
    assert page("Caecilienbruecke") == page("Neubau der Cäcilienbrücke")
    for other in ("Universität", "Entlastung", "Marschwegstadion", "Bebauungsplan", "Klävemannstraße", "Cäcilienplatz", "Haushalt", ""):
        assert page(other) is None, other
