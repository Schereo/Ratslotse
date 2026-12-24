#!/usr/bin/env python3
"""Pick up newly published council protocols.

Protocols appear weeks after a session, some only after months. This re-scans
the last year (``SEARCH_DAYS``) and parses any session whose public protocol is
now available but not yet stored. Result mails go out for sessions of the last
90 days only (``LOOKBACK_DAYS``). Idempotent — already-parsed sessions are
skipped.

Run daily via cron, e.g. ``0 9 * * *``.
"""
from __future__ import annotations

import sys
from datetime import date, timedelta
from pathlib import Path

from dotenv import load_dotenv

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))
load_dotenv(ROOT / ".env")

from scripts.backfill_protocols import process_range  # noqa: E402
from scripts.backfill_anlagen import process_missing as fetch_anlagen_missing  # noqa: E402
from scripts.backfill_anlagen import rescan_recent as rescan_recent_anlagen  # noqa: E402
from scripts.backfill_beratungen import process_missing as fetch_beratungen_missing  # noqa: E402
from scripts.backfill_beratungen import rescan_recent as rescan_beratungen  # noqa: E402
from scripts.backfill_vorlagen import aus_punkt_nachziehen  # noqa: E402
from scripts.backfill_vorlagen import process_missing as fetch_vorlagen  # noqa: E402
from scripts.classify_decisions import process as classify_decisions  # noqa: E402
from scripts.extract_amounts import process as extract_amounts  # noqa: E402
from scripts.extract_decision_locations import process as extract_locations  # noqa: E402
from scripts.generate_simple_summaries import process as generate_simple  # noqa: E402
from scripts.geocode_decision_locations import process as geocode_locations  # noqa: E402
from scripts.rate_impact import process as rate_impact  # noqa: E402
from scripts.rate_interest import process as rate_interest  # noqa: E402
from scripts.track_goals import process as track_goals  # noqa: E402
from kern import notify  # noqa: E402

COUNCIL_DB = ROOT / "data" / "council.sqlite"
RATSLOTSE_DB = ROOT / "data" / "ratslotse.sqlite"
#: How far back the run looks for protocols. Until 22.12.2026 it was
#: ``LOOKBACK_DAYS``: a protocol published later than 90 days after its session
#: was never fetched. Six were missing on prod by then, the oldest from May.
#: A session costs one request until its protocol is there.
SEARCH_DAYS = 365
#: How old a session may be for its results to go out by mail. The same window
#: as ``topic_intel.MELDEFENSTER_TAGE`` — older protocols are filled in quietly.
LOOKBACK_DAYS = 90

#: Kennzahl-Schlüssel: wie viele Schritte dieses Laufs gescheitert sind.
TEILFEHLER_SCHLUESSEL = "Schritte gescheitert"


class _Leer(dict):
    """Ergebnis eines gescheiterten Schritts: jede Kennzahl ist 0.

    Die Folgeschritte und das Rückgabe-dict lesen die Ergebnisse mit
    ``stats["parsed"]``; ein leeres dict würde dort einen ``KeyError`` werfen
    und den Lauf doch noch abbrechen."""

    def __missing__(self, key):
        return 0


def _schritt(fehler: list[str], name: str, fn, leer=None):
    """Einen Schritt ausführen — scheitert er, laufen die übrigen trotzdem.

    **Der Befund (Review 05.10.2026).** Bis 10/2026 standen die Schritte
    nackt hintereinander. Ein ``AttributeError`` in der Kurzfassung (das
    Modell antwortete mit einem Array statt eines Objekts) brach den Lauf
    dort ab — und mit ihm Tragweite, Wortbeiträge, Vorlagen, Anlagen,
    Beratungsfolge, Orte, Akten und die Ergebnis-Meldungen, die mit der
    Kurzfassung nichts zu tun haben. Jetzt fällt der eine Schritt aus, sein
    Name landet in ``fehler``, und ``_guarded_main`` meldet den Lauf am Ende
    als Teilfehler (``JobFehler`` → Alarm-Mail, Kennzahlen bleiben).
    """
    try:
        return fn()
    except Exception as exc:  # noqa: BLE001 — ein Schritt, nicht der Lauf
        import traceback
        print(f"!! {name} fehlgeschlagen ({type(exc).__name__}: {exc}) — weiter mit dem Rest.",
              flush=True)
        traceback.print_exc()
        fehler.append(name)
        return _Leer() if leer is None else leer


def _refresh_sessions(fresh: list[int]) -> dict:
    from council import session_refresh
    from council.scraper import CouncilScraper
    from council.store import CouncilStore
    from kern.stopp import Stopp
    store = CouncilStore(COUNCIL_DB)
    try:
        added = sum(session_refresh.fill_decisions(store, k) for k in fresh)
        out = session_refresh.refresh(store, CouncilScraper(delay=1.0), stopp=Stopp(COUNCIL_DB.parent))
        out["decisions"] += added
        return out
    finally:
        store.close()


def ksinrs_to_report(store, ksinrs: list[int], bookmarked: set[int],
                     today: date | None = None) -> list[int]:
    """The freshly parsed sessions whose results may go out by mail: those of
    the last ``LOOKBACK_DAYS``, and any session with a bookmarked agenda item —
    whoever asked for a result gets it however late it comes."""
    since = ((today or date.today()) - timedelta(days=LOOKBACK_DAYS)).isoformat()
    return [k for k in ksinrs
            if k in bookmarked or ((store.get_session(k) or {}).get("session_date") or "") >= since]


def complete_applicants(db: Path) -> int:
    from council.store import CouncilStore

    store = CouncilStore(db)
    try:
        return store.complete_applicants()
    finally:
        store.close()


def complete_vote_counts(db: Path) -> int:
    from council.store import CouncilStore

    store = CouncilStore(db)
    try:
        return store.complete_vote_counts()
    finally:
        store.close()


def _rebuild_derived(store, fehler: list[str]) -> tuple[int, dict]:
    """Wichtig-Score, Volltextindex und Grundakten nur bei Änderung neu bauen.

    Scheitert eine Fingerabdruck-Prüfung (z. B. fehlende Meta-Tabelle), fällt
    der Schritt sicherheitshalber auf den regulären Neuaufbau zurück.
    """
    from council import matters
    from council import protocol_rebuild_state as prs

    conn = store._conn

    # 1. Wichtig-Wert (reine Heuristik, kein LLM) — damit die 50/50-Mischung
    # mit der frischen Tragweite sofort greift und neue Beschlüsse nicht bis
    # zum Sonntags-Lauf ohne Score bleiben.
    imp_need = True
    try:
        imp_fp = prs.importance_fingerprint(conn)
        imp_need = prs.needs_rebuild(
            conn,
            "importance",
            imp_fp,
            extra_ok=(prs.count_missing_importance(conn) == 0),
        )
    except Exception as exc:  # noqa: BLE001 — Prüfung darf Neuaufbau nie blockieren
        print(f"Wichtig-Score-Prüfung fehlgeschlagen ({exc}) — baue neu.")
        imp_need = True

    if imp_need:
        raw_wichtig = _schritt(fehler, "Wichtig-Score", store.backfill_importance, 0)
        wichtig = raw_wichtig if isinstance(raw_wichtig, int) else 0
        print(f"Wichtig-Score: {wichtig} Beschlüsse berechnet.")
        if "Wichtig-Score" not in fehler:
            try:
                prs.mark_rebuilt(conn, "importance", prs.importance_fingerprint(conn))
            except Exception as exc:  # noqa: BLE001 — Marker-Fehler bricht Lauf nicht ab
                print(f"Wichtig-Score-Marker nicht gespeichert: {exc}")
    else:
        wichtig = prs.count_decisions(conn)
        print("Wichtig-Score: unverändert — übersprungen")

    # 2. Volltextindex (pure SQLite, FTS5).
    fts_need = True
    try:
        fts_fp = prs.fts_fingerprint(conn)
        main_decisions = prs.count_main_decisions(conn)
        fts_rows = prs.count_fts_rows(conn)
        fts_need = prs.needs_rebuild(
            conn,
            "fts",
            fts_fp,
            extra_ok=(fts_rows == main_decisions),
        )
    except Exception as exc:  # noqa: BLE001 — Prüfung darf Neuaufbau nie blockieren
        print(f"FTS-Prüfung fehlgeschlagen ({exc}) — baue neu.")
        fts_need = True

    if fts_need:
        fts_indexed = _schritt(fehler, "Volltextindex", store.rebuild_fts, 0)
        print(f"FTS rebuilt: {fts_indexed} decisions indexed.")
        if "Volltextindex" not in fehler:
            try:
                prs.mark_rebuilt(conn, "fts", prs.fts_fingerprint(conn))
            except Exception as exc:  # noqa: BLE001 — Marker-Fehler bricht Lauf nicht ab
                print(f"FTS-Marker nicht gespeichert: {exc}")
    else:
        print("FTS: unverändert — übersprungen")

    # 3. Grundakten (docs/plan-akte.md): vollständig neu aus den Rohdaten, ohne
    # LLM, samt Entitäten und Erwähnungen rund 20 Sekunden — NACH Vorlagen,
    # Beratungsfolge und Wortbeiträgen, damit die frischen Stationen am selben
    # Tag in ihrer Akte stehen.
    mat_need = True
    existing_matters = 0
    try:
        mat_fp = prs.matters_fingerprint(conn)
        existing_matters = prs.count_matters(conn)
        main_decisions = prs.count_main_decisions(conn)
        mat_need = prs.needs_rebuild(
            conn,
            "matters",
            mat_fp,
            extra_ok=(existing_matters > 0 or main_decisions == 0),
        )
    except Exception as exc:  # noqa: BLE001 — Prüfung darf Neuaufbau nie blockieren
        print(f"Grundakten-Prüfung fehlgeschlagen ({exc}) — baue neu.")
        mat_need = True

    if mat_need:
        try:
            akten = matters.build(store)
            if akten.get("abgebrochen"):
                print("Grundakten abgebrochen.")
                akten = {"akten": prs.count_matters(conn)}
            else:
                print(f"Grundakten: {akten['akten']} Akten, {akten['eintraege']} Einträge "
                      f"in {akten['sekunden']} s.")
                try:
                    prs.mark_rebuilt(conn, "matters", prs.matters_fingerprint(conn))
                except Exception as exc:  # noqa: BLE001 — Marker-Fehler bricht Lauf nicht ab
                    print(f"Grundakten-Marker nicht gespeichert: {exc}")
        except Exception as exc:  # noqa: BLE001 — abgeleitete Daten, nie Blocker des Nachtlaufs
            akten = {"akten": 0}
            print(f"Grundakten übersprungen: {exc}")
    else:
        akten = {"akten": existing_matters}
        print("Grundakten: unverändert — übersprungen")

    return wichtig, akten


def main(fehler: list[str] | None = None) -> dict:
    """Gibt die Kennzahlen des Laufs für die Cron-Übersicht zurück.

    ``fehler`` sammelt die Namen gescheiterter Schritte (s. ``_schritt``).
    """
    fehler = [] if fehler is None else fehler
    since = (date.today() - timedelta(days=SEARCH_DAYS)).isoformat()
    # Ein ausdrücklich abonnierter TOP bleibt offen, auch wenn ein Ausschuss
    # sein Protokoll später als nach einem Jahr veröffentlicht: Offene Merker
    # ziehen das Suchfenster bis zu ihrer ältesten Sitzung auf.
    bookmarked: set[int] = set()
    try:
        from kern.store import Store as _BookmarkStore
        from council.store import CouncilStore as _BookmarkCouncilStore

        _bookmarks = _BookmarkStore(RATSLOTSE_DB)
        _pending = _bookmarks.pending_bookmark_ksinrs()
        _bookmarks.close()
        bookmarked = set(_pending)
        if _pending:
            _council_for_bookmarks = _BookmarkCouncilStore(COUNCIL_DB)
            _dates = [s["session_date"] for k in _pending
                      if (s := _council_for_bookmarks.get_session(k))]
            _council_for_bookmarks.close()
            if _dates:
                since = min(since, min(_dates))
    except Exception as exc:  # noqa: BLE001 — Merkliste darf den Grundlauf nie stoppen
        print(f"Merkliste für Protokoll-Zeitraum übersprungen: {exc}")
    print(f"Checking for new protocols since {since}…")
    stats = _schritt(fehler, "Protokolle", lambda: process_range(COUNCIL_DB, since=since))
    print(f"Done — {stats['parsed']} newly parsed, {stats['no_protocol']} still without "
          f"protocol, {stats['failed']} failed.")
    # What the minutes left out but the Ratsinfo prints, and the sessions read
    # longest ago once more — BEFORE the enrichment, so that added decisions
    # are classified on the same day (council/session_refresh.py).
    nachlese = _schritt(fehler, "Sitzungen neu lesen", lambda: _refresh_sessions(stats.get("ksinrs") or []))
    print(f"Sitzungen neu gelesen: {nachlese['sessions']} ({nachlese['failed']} Fehler, "
          f"{nachlese['kept']} unverändert gelassen), {nachlese['documents']} neue Unterlagen, "
          f"{nachlese['decisions']} Beschlüsse ergänzt.")
    # Movers the titles name but the model left out — before anything reads them,
    # and after the decisions the agenda added.
    movers_added = _schritt(fehler, "Antragsteller", lambda: complete_applicants(COUNCIL_DB), 0)
    print(f"Antragsteller: {movers_added} Beschlüsse ergänzt.")
    counts_added = _schritt(fehler, "Stimmenzahlen", lambda: complete_vote_counts(COUNCIL_DB), 0)
    print(f"Stimmenzahlen: {counts_added} Abstimmungen ergänzt.")
    # Ingest Vorlagen texts for new agenda items (network + pypdf only, no LLM).
    # Newest first + capped, so a normal day fetches a handful; the historic bulk
    # is scripts/backfill_vorlagen.py without limit. Run before classification
    # so reports have a source beyond the bare acknowledgement in the minutes.
    vstats = _schritt(fehler, "Vorlagen", lambda: fetch_vorlagen(COUNCIL_DB, limit=300))
    print(f"Vorlagen: {vstats['fetched']} ingested, {vstats['no_pdf']} without PDF/text, "
          f"{vstats['failed']} failed.")
    # Ohne PDF oder ausgetauscht: über die Punkt-Anlage „Vorlage" nachlesen.
    pstats = _schritt(fehler, "Vorlagen (aus dem Punkt)", lambda: aus_punkt_nachziehen(COUNCIL_DB))
    print(f"Vorlagen aus dem Punkt: {pstats['gelesen']} von {pstats['kandidaten']} gelesen.")
    # Classify any decisions still without a policy field — including the ones just
    # parsed above. Idempotent, so it doubles as the daily classification catch-up.
    cstats = _schritt(fehler, "Klassifikation", lambda: classify_decisions(COUNCIL_DB))
    print(f"Classified {cstats['classified']} decision(s), {cstats['failed']} failed "
          f"→ ${cstats['cost']:.4f}.")
    # Assess newly classified decisions against the city goals (incremental — only
    # decisions not yet linked to each goal, so this is cheap to run daily).
    gstats = _schritt(fehler, "Ziele", lambda: track_goals(COUNCIL_DB, incremental=True))
    print(f"Goal links added: {gstats['links']} → ${gstats['cost']:.4f}.")
    # Extract € amounts from any decisions still missing one (regex, no cost).
    astats = _schritt(fehler, "Beträge", lambda: extract_amounts(COUNCIL_DB, only_missing=True))
    print(f"€ amounts: {astats['with_amount']}/{astats['decisions']} newly scanned.")
    # „Einfach erklärt"-Kurzfassungen für frisch geparste Beschlüsse (RL-904).
    # Klein limitiert — der Tageszuwachs ist eine Handvoll; den Alt-Bestand
    # arbeitet weekly_enrich in Wochen-Tranchen ab.
    sstats = _schritt(fehler, "Einfach erklärt", lambda: generate_simple(COUNCIL_DB, limit=60))
    print(f"Einfach erklärt: {sstats['written']} neu, {sstats['failed']} ohne Ergebnis.")
    # Gesprächswert + Tragweite für frisch geparste Beschlüsse (RL-U11/U16):
    # beide Queries liefern „neueste zuerst", das kleine Limit trifft also den
    # Tageszuwachs; den Alt-Bestand arbeiten die weekly-Tranchen ab. An Tagen
    # ohne neue Protokolle ist das ein No-op (0 LLM-Aufrufe).
    itotal, irated = _schritt(fehler, "Interessantheit",
                              lambda: rate_interest(COUNCIL_DB, limit=200, workers=2), (0, 0))
    print(f"Interessantheit: {irated}/{itotal} bewertet.")
    ptotal, prated = _schritt(fehler, "Tragweite",
                              lambda: rate_impact(COUNCIL_DB, limit=200, workers=2), (0, 0))
    print(f"Tragweite: {prated}/{ptotal} bewertet.")
    # Wortbeiträge (Task 16): Reden, Anfragen, Einwohnerfragen aus den frisch
    # geparsten Protokollen für den Debatten-Kanal der KI-Frage. Klein
    # limitiert (Tageszuwachs); den Bestand füllt extract_wortbeitraege.py.
    try:
        from scripts.extract_wortbeitraege import process as extract_wb
        wstats = extract_wb(COUNCIL_DB, limit=20, workers=2)
        print(f"Wortbeiträge: {wstats['contributions']} aus {wstats['protokolle']} "
              f"Protokollen, {wstats['fehler']} Fehler.")
    except Exception as exc:  # noqa: BLE001 — Zusatzkanal, nie Blocker des Nachtlaufs
        wstats = {"contributions": 0, "protokolle": 0, "kosten_usd": 0}
        print(f"Wortbeiträge übersprungen: {exc}")
    # Frisch geladene Vorlagen direkt einbetten (best-effort wie check_presse:
    # ohne fastembed übernimmt der Wochenlauf embed_decisions.py).
    if vstats["fetched"] or pstats["gelesen"]:
        try:
            from council import embeddings as _emb
            from council.store import CouncilStore as _EmbStore
            _es = _EmbStore(COUNCIL_DB)
            try:
                vchunks = _emb.embed_vorlagen_missing(_es)
            finally:
                _es.close()
            if vchunks:
                from council import vector_mmap as _vmmap
                _vmmap.refresh_if_configured(COUNCIL_DB, channels=("vorlagen",))
                print(f"Vorlagen-Embeddings: {vchunks} Chunks neu.")
        except Exception:  # noqa: BLE001 — fastembed fehlt → Wochenlauf holt nach
            pass
    # Anlagen: catch-up for never-scanned Vorlagen + re-scan of recent agendas —
    # Änderungsanträge landen oft erst Tage nach der Vorlage auf der Seite.
    astats2 = _schritt(fehler, "Anlagen", lambda: fetch_anlagen_missing(COUNCIL_DB, limit=300))
    rstats = _schritt(fehler, "Anlagen (neu prüfen)", lambda: rescan_recent_anlagen(COUNCIL_DB))
    print(f"Anlagen: {astats2['anlagen'] + rstats['anlagen']} neu "
          f"({astats2['antraege'] + rstats['antraege']} Anträge), "
          f"{astats2['failed'] + rstats['failed']} Fehler.")
    # Beratungsfolge: neue Vorlagen nachziehen + bewegliche aktualisieren
    # (nachgetragene Ergebnisse, neu angesetzte künftige Stationen).
    bstats = _schritt(fehler, "Beratungsfolge",
                      lambda: fetch_beratungen_missing(COUNCIL_DB, limit=300))
    b2stats = _schritt(fehler, "Beratungsfolge (neu prüfen)", lambda: rescan_beratungen(COUNCIL_DB))
    print(f"Beratungsfolge: {bstats['stationen'] + b2stats['stationen']} Stationen "
          f"({bstats['geplant'] + b2stats['geplant']} geplant), "
          f"{bstats['failed'] + b2stats['failed']} Fehler.")
    # Orte erst NACH den Vorlagen laden: Der Source-Hash umfasst deren Volltext.
    # Neue oder später vervollständigte Beschlüsse werden dadurch automatisch
    # erneut verarbeitet; der historische Bestand kommt per einmaligem --full.
    # Harte Tagesgrenze: Beim ersten Deploy darf der Cron nicht versehentlich
    # den gesamten historischen Bestand per LLM abarbeiten. Der bewusste
    # Einmal-Lauf bleibt `extract_decision_locations.py --full`.
    lstats = _schritt(fehler, "Ortszuordnung", lambda: extract_locations(COUNCIL_DB, limit=120))
    print(f"Ortszuordnung: {lstats['assigned']}/{lstats['candidates']} Beschlüsse, "
          f"{lstats['links']} Verknüpfungen, {lstats['failed_batches']} LLM-Fehler.")
    geostats = _schritt(fehler, "Orts-Geocoding", lambda: geocode_locations(COUNCIL_DB, limit=60))
    print(f"Orts-Geocoding: {geostats['located']} neu, {geostats['reused']} übernommen, "
          f"{geostats['missed']} ohne Treffer, {geostats['failed']} Fehler.")
    # Keep derived indexes and files in sync (only rebuilt when inputs changed).
    from council.store import CouncilStore
    _store = CouncilStore(COUNCIL_DB)
    wichtig, akten = _rebuild_derived(_store, fehler)
    # Pläne der Stadt (docs/plan-ziele-plaene.md): Berichte, Planbeschlüsse und
    # Verweise je Plan, ohne Modell, unter einer Sekunde — ebenfalls nach
    # Vorlagen und Beratungsfolge, damit ein frischer Bericht am selben Tag
    # auf seiner Planseite steht.
    from council import plan_tracking
    plaene = _schritt(fehler, "Pläne", lambda: plan_tracking.build(_store), {"plan_reports": 0})
    print(f"Pläne: {plaene.get('plan_items', 0)} Tagesordnungspunkte, "
          f"{plaene['plan_reports']} Berichte, {plaene.get('plan_mentions', 0)} Verweise.")

    # N3 „Es ist entschieden" (Design 30a): Erst hier — beim Protokoll-Import —
    # steht das Ergebnis überhaupt fest. Die Sitzung selbst liegt dann meist
    # Wochen zurück (gemessen: Ausschüsse 6+ Wochen), deshalb nennt die Meldung
    # das Sitzungsdatum. Zugestellt wird direkt danach, unter den Grenzen aus
    # kern/notify.py.
    from kern.store import Store as NwzStore
    from council import item_matches
    from council.ergebnisse import melde_ergebnisse

    ratslotse = NwzStore(RATSLOTSE_DB)
    # The result belongs to the item a topic matched, not to its old number.
    _schritt(fehler, "Themen-Treffer nachziehen", lambda: item_matches.follow_items(ratslotse, _store), {})
    to_report = ksinrs_to_report(_store, stats.get("ksinrs") or [], bookmarked)
    ergebnisse = _schritt(fehler, "Ergebnis-Meldungen",
                          lambda: melde_ergebnisse(_store, ratslotse, to_report), 0)
    zugestellt = _schritt(fehler, "Zustellung", lambda: notify.zustellen(ratslotse), 0)
    ratslotse.close()
    print(f"Ergebnis-Meldungen: {ergebnisse} eingereiht, {zugestellt} zugestellt.")
    # Lottis Satz zur Sitzung neu, jetzt mit dem, was herauskam
    # (council/session_summary.py) — nur für Sitzungen mit frischem Protokoll.
    from council import session_summary
    saetze = _schritt(fehler, "Sitzungssätze",
                      lambda: session_summary.nachziehen(_store, stats.get("ksinrs") or [], max_usd=0.5),
                      {"geschrieben": 0})
    print(f"Sitzungssätze: {saetze}")
    # Tell the search engines which pages are new (council/indexnow.py) —
    # last, so the pages already show everything written above.
    from council import indexnow
    gemeldet = _schritt(fehler, "IndexNow", lambda: indexnow.report(_store), {})
    _store.close()
    return {
        "Protokolle geparst": stats["parsed"],
        # Vom Modell erfundene Punkte, die der Beleg-Wächter nicht gespeichert
        # hat (council/protocols.py::split_unsupported). Dauerhaft 0 ist gut;
        # eine Zahl hier heißt: das Protokoll einmal ansehen.
        "Beschlüsse ohne Beleg verworfen": stats.get("unsupported", 0),
        "Sitzungen neu gelesen": nachlese["sessions"],
        "Unterlagen nachgetragen": nachlese["documents"],
        "Beschlüsse aus der Tagesordnung": nachlese["decisions"],
        "Antragsteller ergänzt": movers_added,
        "Beschlüsse klassifiziert": cstats["classified"],
        "Einfach erklärt": sstats["written"],
        "Interessantheit bewertet": irated,
        "Tragweite bewertet": prated,
        "Wortbeiträge": wstats["contributions"],
        "Grundakten": akten["akten"],
        "Plan-Berichte": plaene["plan_reports"],
        # Pflege der Pläne: > 0 heißt „scripts/pruefe_plaene.py ansehen“.
        "Pläne: Stand veraltet": plaene.get("plan_status_stale", 0),
        "Pläne: Frist fällig": plaene.get("plans_due", 0),
        "Vorlagen geladen": vstats["fetched"],
        "Vorlagen aus dem Punkt": pstats["gelesen"],
        "Beschlüsse mit Ortszuordnung": lstats["assigned"],
        "Orte geokodiert": geostats["located"],
        # Die Straßen-Kennzahlen gehören hier hinein, sonst gibt es sie nicht.
        # `geocode_decision_locations.process` rechnet sie aus und beschreibt
        # sie als „gehört in die Kennzahlen" — nur nahm sie hier niemand
        # entgegen, und damit standen sie in KEINEM job_runs-Eintrag (am
        # 04.09.2026 auf Prod nachgesehen: elf Wochen lang keine einzige).
        # Genau deshalb musste der Ausfall vom 03.09. als Mail auffallen statt
        # als Ausschlag im Admin-Panel — und genau deshalb war die Mail so
        # schreckhaft eingestellt.
        "Straßen aus Schnappschuss": geostats["strassen_aus_schnappschuss"],
        "Overpass-Ausfälle": (geostats["overpass_fehler"]
                              + geostats["overpass_nicht_erreichbar"]),
        # Getrennt von den Ausfällen: Das ist kein Vorfall, sondern ein Name,
        # den OSM nicht führt („91er-Straße", „Die Straße"). Zusammengezählt
        # sähe der Normalzustand wie ein Dauerausfall aus.
        "Straßennamen ohne OSM-Treffer": geostats["overpass_ohne_treffer"],
        "Straßen ohne Vollgeometrie": geostats["strassen_ohne_vollgeometrie"],
        "Wichtig-Score neu": wichtig,
        "Ergebnis-Meldungen": ergebnisse,
        "Sitzungssätze geschrieben": saetze.get("geschrieben", 0),
        "LLM-Kosten $": round(cstats["cost"] + gstats["cost"], 4),
        **gemeldet,
        TEILFEHLER_SCHLUESSEL: len(fehler),
    }


def _guarded_main() -> dict:
    """``main`` — und ein Teilfehler wird zum Alarm, mit den Kennzahlen.

    Dasselbe Muster wie ``weekly_enrich._guarded_main``: Die Schritte laufen
    alle, aber ein gescheiterter darf nicht still in einer Zahl verschwinden.
    """
    fehler: list[str] = []
    kennzahlen = main(fehler)
    if fehler:
        from kern.alerts import JobFehler
        raise JobFehler("Teil-Schritte fehlgeschlagen (Details im Log): " + ", ".join(fehler),
                        kennzahlen)
    return kennzahlen


if __name__ == "__main__":
    from kern.alerts import run_guarded

    run_guarded("check_protocols", _guarded_main)
