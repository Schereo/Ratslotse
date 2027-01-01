"""Kuratierte Themenakten für große Mehrjahres-Vorgänge (Pilot: Stadionneubau).

Standard-Akten (``council/matters.py::akte_von``) kleben Grundakten über ihre
Themen-Entitäten zusammen. Bei großen, über Jahre laufenden Vorhaben stößt das
auf drei Grenzen — gemessen am Bestand ``Stadionneubau Maastrichter Straße``:

1. **Fragmentierung über mehrere Projektbezeichnungen.** Die Beschlüsse laufen
   unter mindestens acht verschiedenen Entitäten (``stadion``,
   ``stadion-maastrichter-strasse``, ``stadionneubau-maastrichter-strasse``,
   ``stadionplanungsgesellschaft``, ``stadionneubau``, ``stadionplanung``,
   ``bebauungsplan-831``, ``fussballstadion``) und teilweise ganz ohne Thema
   (monatliche Sachstandsberichte, Prä-Notifizierung ``25/0625``,
   Bürgerbegehren ``26/0399``). Je nach Einstieg (19127, 20885, 20947) ergab
   ``akte_von`` drei verschiedene, jeweils unvollständige Ausschnitte.
2. **Vermischung über den Ort.** ``maastrichter-strasse`` (n = 51 ≤ 60) klebte
   über 25 sachfremde Vorgänge an das Stadion: Neubau LzO (``07/0095``),
   Straßenumbenennungen (``08/0223``), BBS 3 / B-Plan M-736 A, Freizeitmeile,
   Kunstrasenplatz, Dreifeldhalle, Straßensperrungen und Klärschlammbecken;
   Presse-Erwähnungen auf ``stadion`` zogen Stadionsingen und Marschwegstadion.
3. **Auswahl-Verdrängung bei großen Akten.** Mit über 70 Grundakten füllen
   vier Jahresabschlüsse, Wirtschaftspläne, Ausschuss-Vorberatungen und
   monatliche Sachstandsberichte den 16er-Deckel von ``akte_suche`` — zentrale
   Meilensteine (Grundsatzbeschluss 19127, Notifizierung 19207, B-Plan 831)
   fielen heraus.

Eine kuratierte Themenakte definiert deshalb als schlanke, versionierte
Konfiguration im Code (wie ``council/plans.py``):

- **Regeln über Entitäten und Titelmuster** (aktualisieren sich bei jedem
  ``matters.build`` automatisch mit neuen Vorlagen, Sitzungen und Presse),
- **harte Abgrenzungen** (Ausschlussmuster, Ausschluss-Entitäten und
  Negativ-Frageregeln gegen Namensvettern und Nachbarvorhaben),
- **dauerhafte manuelle Ein- und Ausschlüsse** über stabile Grundakten-Schlüssel
  (``v:26/0399``, ``v:07/0095``, Presse-IDs), die jeden Neuaufbau überleben,
- **Teilthemen** für überprüfbare Gliederung und fragebezogene Auswahl in
  „Frag den Rat“ (hinter Feature-Schalter ``themenakten``).
"""
from __future__ import annotations

import hashlib
import json
import logging
import math
import re
import threading
from collections import defaultdict
from datetime import date, timedelta
from functools import cache
from pathlib import Path
from typing import Any
from urllib.parse import quote

from council import (
    bplan,
    committee_rules,
    minutes_passages,
    themenakten_bahnuebergaenge,
    themenakten_baumschutzsatzung,
    themenakten_caecilienbruecke,
    themenakten_fliegerhorst,
    themenakten_floetenteichbad,
    themenakten_grundlage,
    themenakten_klaevemann,
    themenakten_klinikum,
    themenakten_mobilitaetsplan,
    themenakten_stadion,
)
from council.decision_search import keywords_of_question
from kern import features
from council.themenakten_modell import (  # noqa: F401 — re-exported: callers use themenakten.Chapter etc.
    CITATION_MARKER,
    Chapter,
    ChapterPart,
    ChapterSource,
    Debate,
    DebatePosition,
    DossierImage,
    DossierScope,
    Fact,
    FigurePart,
    KeyFigure,
    MINUTES_MARKER,
    ManualOverride,
    PartyStance,
    Phase,
    Shift,
    ShiftStep,
    Subtopic,
    TextBlock,
    Themenakte,
)

log = logging.getLogger("council.themenakten")

#: Vorlagen-Titel-Muster für Routine-Vorlagen einer Gesellschaft, die in einer
#: großen Akte nicht die Meilensteine verdrängen dürfen, solange nicht nach
#: ihnen gefragt wird.
_ROUTINE_TITEL_RE = re.compile(
    r"(?i)\b(?:jahresabschluss|wirtschaftsplan|entlastung|dienstreise|sachstandsbericht)\b"
)
#: Sammelakten (Haushalt, Stellenplan, Beteiligungsbericht) gehören nie in
#: eine Themenakte.
_SAMMEL_RE = re.compile(
    r"(?i)^\s*(?:haushalt|stellenplan|beteiligungsbericht|gesamtabschluss)\b"
)
#: Querschnitts-Grundakten (Haushalt, Beteiligungs-/Quartalsberichte,
#: Kreditaufnahmen, Zuwendungen), aus denen Wortbeiträge mit explizitem
#: Projektbezug sinnvoll in die Themenakte aufgenommen werden dürfen — im
#: Gegensatz zu sachfremden Einzelvorhaben (z. B. Bäderbetriebe, Fliegerhorst).
_SPEECH_OMNIBUS_RE = re.compile(
    r"(?i)(?:haushalt|teilhaushalt|beteiligungsbericht|städtische[nr]?\s+beteiligung"
    r"|finanz-\s+und\s+leistungsbericht|kreditaufnahme|zuwendung)"
)

_PROCESS_CACHE_LOCK = threading.Lock()
_PROCESS_CACHE: dict[tuple[str, str], tuple[tuple[object, ...], DossierScope]] = {}


def _store_db_key(store: Any) -> str:
    """Stabiler Dateipfad-Schlüssel für den prozessweiten Read-Only-Cache.
    Für In-Memory-Stores leer (dort nur Instanz-Cache, nie instanzübergreifend)."""
    for attr in ("_path", "db_path", "_db_path", "path"):
        val = getattr(store, attr, None)
        if val:
            s = str(val)
            if s and s != ":memory:":
                try:
                    return str(Path(s).resolve())
                except Exception:  # noqa: BLE001
                    return s
    try:
        conn = getattr(store, "_conn", None)
        if conn is not None:
            row = conn.execute("PRAGMA database_list").fetchone()
            if row and row[2]:
                return str(Path(str(row[2])).resolve())
    except Exception:  # noqa: BLE001
        pass
    return ""


def _db_fingerprint(store: Any, db_key: str) -> tuple[object, ...]:
    """Fingerabdruck des DB-Zustands für den Read-Only-Cache: Inode/mtime/Größe
    von Haupt- und WAL-Datei sowie ``built_at`` und höchste Presse-/Reden-ID.

    Erkennt sowohl ``os.replace()`` am selben Dateipfad als auch nachträgliche
    Einfügungen oder Änderungen an Presse/Wortbeiträgen zuverlässig.
    """
    stat_sig: tuple[int, ...] = ()
    if db_key:
        try:
            st = Path(db_key).stat()
            stat_sig = (st.st_dev, st.st_ino, st.st_mtime_ns, st.st_size)
        except OSError:
            stat_sig = ()
        try:
            wst = Path(f"{db_key}-wal").stat()
            stat_sig += (wst.st_mtime_ns, wst.st_size)
        except OSError:
            stat_sig += (0, 0)
    try:
        built_at = store.matters_built_at()
    except Exception:  # noqa: BLE001
        built_at = ""
    max_press = 0
    max_speech = 0
    try:
        conn = getattr(store, "_conn", None)
        if conn is not None:
            row = conn.execute(
                "SELECT COALESCE((SELECT max(id) FROM council_press), 0), "
                "COALESCE((SELECT max(id) FROM council_speeches), 0)"
            ).fetchone()
            if row:
                max_press, max_speech = int(row[0]), int(row[1])
    except Exception:  # noqa: BLE001
        pass
    return (stat_sig, built_at, max_press, max_speech)


#: The pilot's key and dossier, under the names the callers know.
STADION_KEY = themenakten_stadion.KEY
STADION_THEMENAKTE = themenakten_stadion.THEMENAKTE

THEMENAKTEN: dict[str, Themenakte] = {
    STADION_THEMENAKTE.key: STADION_THEMENAKTE,
    themenakten_caecilienbruecke.KEY: themenakten_caecilienbruecke.THEMENAKTE,
    themenakten_mobilitaetsplan.KEY: themenakten_mobilitaetsplan.THEMENAKTE,
    themenakten_klaevemann.KEY: themenakten_klaevemann.THEMENAKTE,
    themenakten_baumschutzsatzung.KEY: themenakten_baumschutzsatzung.THEMENAKTE,
    themenakten_fliegerhorst.KEY: themenakten_fliegerhorst.THEMENAKTE,
    themenakten_klinikum.KEY: themenakten_klinikum.THEMENAKTE,
    themenakten_floetenteichbad.KEY: themenakten_floetenteichbad.THEMENAKTE,
    themenakten_bahnuebergaenge.KEY: themenakten_bahnuebergaenge.THEMENAKTE,
}


def get_dossier(key: str) -> Themenakte | None:
    """Kuratierte Themenakte nach Schlüssel, oder ``None``."""
    return THEMENAKTEN.get(key)


def dossier_page_slug(dossier: Themenakte) -> str:
    """Canonical ``/council/thema?slug=…`` slug for a curated dossier."""
    return dossier.page_slug or dossier.key


def get_dossier_by_page_slug(slug: str) -> Themenakte | None:
    """Look up a curated dossier by its canonical topic-page slug."""
    s = (slug or "").strip()
    if not s:
        return None
    for dossier in THEMENAKTEN.values():
        if dossier_page_slug(dossier) == s:
            return dossier
    return None


def _dossier_link(store: Any, dossier: Themenakte) -> dict[str, str]:
    slug = dossier_page_slug(dossier)
    return {
        "key": dossier.key,
        "title": dossier.title,
        "page_slug": slug,
        # The name the topic page itself offers to follow. Two of the titles
        # say more ("Neubau der Cäcilienbrücke"): whoever follows from a
        # decision must not end up with a second topic beside the one from there.
        "topic_name": store.entity_name(slug) or dossier.title,
    }


def dossier_for_page(store: Any, slug: str) -> Themenakte | None:
    """Return the curated dossier if ``slug`` is its ``page_slug`` AND it is
    materialized in the database, else ``None``.

    Reads only the materialized dossier tables; never recomputes on request.
    Neighbouring entities in ``entity_slugs`` return ``None`` here — they only
    link to the topic page via :func:`dossier_link_for_entity`.
    """
    dossier = get_dossier_by_page_slug(slug)
    if dossier is None:
        return None
    if hasattr(store, "has_curated_dossier") and store.has_curated_dossier(dossier.key):
        return dossier
    return None


def topic_detail(store: Any, slug: str) -> dict[str, Any] | None:
    """What ``/council/thema?slug=…`` is about: the entity of that name, or a
    curated dossier no entity stands for (flag ``themenseiten``)."""
    detail = store.entity_detail(slug)
    if detail or not features.an("themenseiten"):
        return detail
    dossier = dossier_for_page(store, slug)
    if dossier is None:
        return None
    return store.dossier_topic_detail(
        dossier.key, slug=dossier_page_slug(dossier), name=dossier.title,
        description=dossier.public_description or dossier.description)


def pages_without_entity(store: Any, query: str = "") -> list[dict[str, Any]]:
    """Curated pages the list of entities does not know, for the sitemap and
    for the search (then only those whose title or alias has every word of
    ``query``)."""
    if not features.an("themenseiten"):
        return []
    words = [w for w in query.casefold().split() if len(w) >= 2]
    if query.strip() and not words:
        return []
    out = []
    for dossier in THEMENAKTEN.values():
        names = [n.casefold() for n in (dossier.title, *dossier.aliases)]
        if words and not any(all(w in n for w in words) for n in names):
            continue
        slug = dossier_page_slug(dossier)
        if store.entity_exists(slug) or not store.has_curated_dossier(dossier.key):
            continue
        out.append({"slug": slug, "name": dossier.title, "kind": "project",
                    **store.dossier_decision_stats(dossier.key)})
    return out


_UMLAUT = str.maketrans({"ä": "a", "ö": "o", "ü": "u", "ß": "ss"})


def _search_words(text: str) -> tuple[str, ...]:
    """The words of a search or a term without question words, city and
    council, spelled so that "Cäcilienbrücke", "Caecilienbruecke" and
    "caecilienbrucke" are the same."""
    text = keywords_of_question(text).lower().translate(_UMLAUT)
    text = text.replace("ae", "a").replace("oe", "o").replace("ue", "u")
    return tuple(re.findall(r"[0-9a-z]+", text))


@cache
def _search_terms() -> tuple[tuple[tuple[str, ...], str], ...]:
    """``(words, dossier key)`` of every name a curated page goes by, longest first."""
    terms = {(words, d.key) for d in THEMENAKTEN.values()
             for name in (d.title, *d.aliases, *d.search_terms) if (words := _search_words(name))}
    return tuple(sorted(terms, key=lambda t: (-len("".join(t[0])), t)))


def _term_fits(term: tuple[str, ...], typed: tuple[str, ...]) -> bool:
    """Does every word of the term begin a typed word ("stadion" in
    "Stadionneubau")? Numbers and single letters have to be the whole word. A
    single typed word may also stop early, once four fifths of the term stand
    there: the search runs while someone is still typing. Any shorter, and a
    word of its own claims the page ("Universität" the Universitätsklinikum,
    "Entlastung" the Entlastungsstraße, "Nordwest" the Nordweststadion)."""
    if all(any(w == t if t.isdigit() or len(t) < 3 else w.startswith(t) for w in typed) for t in term):
        return True
    return (len(typed) == len(term) == 1 and len(typed[0]) >= 5 and 5 * len(typed[0]) >= 4 * len(term[0])
            and term[0].startswith(typed[0]))


def page_for_search(store: Any, query: str) -> dict[str, Any] | None:
    """The one curated topic page a search means, for the card above the hits:
    title, picture and one sentence.

    The list of entities cannot answer this. It sorts by number of decisions,
    so "Stadion" led to the Marschwegstadion (45) and never to the new stadium
    (18), and it knows neither "Stadionneubau" nor "Bebauungsplan 831".
    """
    if not features.an("themenseiten"):
        return None
    typed = _search_words(query)
    for term, key in _search_terms():
        dossier = THEMENAKTEN[key]
        if (_term_fits(term, typed) and not is_excluded_query(dossier, query)
                and store.has_curated_dossier(key)):
            lead = dossier.public_lead or dossier.public_description
            return {"slug": dossier_page_slug(dossier), "name": dossier.title,
                    "lead": re.split(r"(?<=\w\.)\s", lead, maxsplit=1)[0],
                    "image": preview_image(dossier, width=640)}
    return None


def dossier_link_for_entity(store: Any, canonical_slug: str) -> dict[str, str] | None:
    """Return linking metadata if ``canonical_slug`` belongs to a materialized
    curated dossier (either as its ``page_slug`` or in ``entity_slugs``).

    Reads only the materialized dossier tables; never recomputes on request.
    """
    slug = (canonical_slug or "").strip()
    if not slug:
        return None
    for dossier in THEMENAKTEN.values():
        if slug == dossier_page_slug(dossier) or slug in dossier.entity_slugs:
            if hasattr(store, "has_curated_dossier") and store.has_curated_dossier(dossier.key):
                return _dossier_link(store, dossier)
            return None
    return None


def related_for_page(slug: str, related: list[dict[str, Any]]) -> list[dict[str, Any]]:
    """The neighbours a curated page shows: not the entities the dossier itself
    is made of (they lead back to it), and none its editor took out."""
    dossier = get_dossier_by_page_slug(slug)
    if dossier is None:
        return related
    weg = {*dossier.entity_slugs, *dossier.hide_related_slugs}
    return [r for r in related if r["slug"] not in weg]


def dossier_link_for_decision(store: Any, decision_id: int) -> dict[str, str] | None:
    """Return linking metadata if ``decision_id`` belongs to a materialized
    curated dossier.

    Reads only the materialized dossier tables; never recomputes on request.
    """
    if not hasattr(store, "curated_dossier_for_decision"):
        return None
    dkey = store.curated_dossier_for_decision(int(decision_id))
    if not dkey:
        return None
    dossier = get_dossier(dkey)
    if dossier is None or int(decision_id) in dossier.exclude_decision_ids:
        return None
    return _dossier_link(store, dossier)


def dossier_link_for_title(store: Any, title: str | None) -> dict[str, str] | None:
    """The topic page an agenda item is about, by its title alone — for an item
    that has no decision yet.

    Two conditions: the title names the topic (its title or an alias, as whole
    words) and the dossier's own rules for templates take it. The rules alone
    are too wide for a link under a headline: they also collect a commercial
    estate or a noise wall for the background of a dossier.
    """
    text = " ".join((title or "").split())
    if not text:
        return None
    for dossier in THEMENAKTEN.values():
        namen = tuple(rf"(?<!\w){re.escape(n)}(?!\w)" for n in (dossier.title, *dossier.aliases))
        if (_any_match(namen, text) and _any_match(dossier.matter_title_patterns, text)
                and not _any_match(dossier.exclude_matter_patterns, text)):
            return _dossier_link(store, dossier) if store.has_curated_dossier(dossier.key) else None
    return None


# --------------------------------------------------------------------------- #
# Muster-Helfer und Einordnung
# --------------------------------------------------------------------------- #

@cache
def _compiled_union(patterns: tuple[str, ...]) -> re.Pattern[str] | None:
    """Fasst eine Muster-Liste in einen einzigen kompilierten Regex zusammen."""
    if not patterns:
        return None
    return re.compile("|".join(f"(?:{p})" for p in patterns), re.IGNORECASE)


def _any_match(patterns: tuple[str, ...], text: str) -> str | None:
    """Gibt das erste passende Muster (bzw. den Treffer-Ausschnitt) zurück,
    sonst ``None``. Schneller Pfad über einen vorab kompilierten Sammel-Regex."""
    if not text or not patterns:
        return None
    union = _compiled_union(patterns)
    if union is None:
        return None
    m = union.search(text)
    if not m:
        return None
    return m.group(0)


def _year_of(datum: str | None) -> int | None:
    if not datum or len(str(datum)) < 4:
        return None
    try:
        return int(str(datum)[:4])
    except ValueError:
        return None


def classify_subtopic(dossier: Themenakte, title: str, *,
                      first_date: str | None = None,
                      last_date: str | None = None) -> str:
    """Ordnet einen Titel einem Teilthema der Akte zu."""
    # Frühe Vorläufer (2014–2018) gehören in die Vorgeschichte, sofern das
    # Teilthema existiert.
    if "vorgeschichte" in dossier.subtopic_map():
        end_year = _year_of(last_date) or _year_of(first_date)
        if end_year is not None and end_year <= 2018:
            return "vorgeschichte"
    for st in dossier.subtopics:
        if _any_match(st.matter_patterns, title):
            return st.key
    return dossier.default_subtopic


def is_excluded_query(dossier: Themenakte, question: str) -> bool:
    """Schließt die Frage die Themenakte hart aus (z. B. Marschwegstadion, LzO,
    Straßenumbenennungen, Stadionsingen)?

    Vergleichsfragen, die den Neubau zusätzlich ausdrücklich nennen
    („Warum Stadionneubau statt Sanierung Marschwegstadion?“), bleiben offen.
    """
    q = (question or "").strip()
    if not q:
        return False
    if not _any_match(dossier.query_negative_patterns, q):
        return False
    return _any_match(dossier.query_positive_patterns, q) is None


def match_subtopics(dossier: Themenakte, question: str) -> list[str]:
    """Welche Teilthemen der Akte spricht die Frage an? (Reihenfolge wie konfiguriert.)"""
    q = (question or "").strip()
    if not q:
        return []
    return [st.key for st in dossier.subtopics if _any_match(st.query_patterns, q)]


# --------------------------------------------------------------------------- #
# Berechnung und Materialisierung (läuft mit matters.build)
# --------------------------------------------------------------------------- #

def compute_dossier(store: Any, dossier: Themenakte) -> DossierScope:
    """Berechnet den vollständigen, überprüfbaren Quellenumfang einer
    Themenakte aus den Grundakten, Entitäten, Pressemitteilungen und
    Wortbeiträgen — rein lesend, auch auf einer nicht neu gebauten DB."""
    all_matters = store.all_matters_meta()
    by_id = {int(m["id"]): m for m in all_matters}
    ent_map = store.matter_entity_slugs_all()
    tpl_titles = store.matter_template_titles()

    entity_set = set(dossier.entity_slugs)
    exclude_entity_set = set(dossier.exclude_entity_slugs)

    selected_matters: dict[int, dict[str, Any]] = {}
    excluded_mids: set[int] = set()

    for m in all_matters:
        mid = int(m["id"])
        key = str(m["key"])
        title = str(m.get("title") or "")
        all_titles = " | ".join([title, *tpl_titles.get(mid, ())])

        # 1. Harter manueller Ausschluss gewinnt immer.
        if key in dossier.exclude_matter_keys:
            excluded_mids.add(mid)
            continue

        # 2. Expliziter manueller Einschluss gewinnt vor automatischen Regeln.
        if key in dossier.include_matter_keys:
            ov = dossier.include_matter_keys[key]
            selected_matters[mid] = {
                "matter_id": mid,
                "key": key,
                "kind": m.get("kind"),
                "title": title,
                "first_date": m.get("first_date"),
                "last_date": m.get("last_date"),
                "subtopic": ov.subtopic,
                "source": "manual",
                "reason": ov.reason,
            }
            continue

        # 3. Harte automatische Abgrenzung: Sammelakten, Ausschlussmuster,
        #    Ausschluss-Entitäten und Mindestjahr.
        if _SAMMEL_RE.search(title):
            continue
        if _any_match(dossier.exclude_matter_patterns, all_titles):
            excluded_mids.add(mid)
            continue
        m_slugs = ent_map.get(mid, set())
        if m_slugs & exclude_entity_set:
            excluded_mids.add(mid)
            continue
        if dossier.min_year is not None:
            ref_year = _year_of(m.get("last_date")) or _year_of(m.get("first_date"))
            if ref_year is not None and ref_year < dossier.min_year:
                excluded_mids.add(mid)
                continue

        # 4. Automatische Aufnahme: Entität oder Titelmuster.
        hit_slugs = sorted(m_slugs & entity_set)
        source = ""
        reason = ""
        if hit_slugs:
            source = "entity"
            reason = f"entity:{','.join(hit_slugs)}"
        else:
            pat = _any_match(dossier.matter_title_patterns, all_titles)
            if pat:
                source = "title"
                reason = f"title:{pat}"
        if not source:
            continue

        subtopic = classify_subtopic(
            dossier, title,
            first_date=m.get("first_date"), last_date=m.get("last_date"),
        )
        selected_matters[mid] = {
            "matter_id": mid,
            "key": key,
            "kind": m.get("kind"),
            "title": title,
            "first_date": m.get("first_date"),
            "last_date": m.get("last_date"),
            "subtopic": subtopic,
            "source": source,
            "reason": reason,
        }

    # --- Zusatz-Einträge: Pressemitteilungen, außer-TOP-Erwähnungen, Overrides ---
    extra_items: dict[tuple[str, int], dict[str, Any]] = {}

    # Pressemitteilungen
    press_by_id: dict[int, tuple[str, str]] = {}
    for pid, titel, anfang in store.press_leads(600):
        press_by_id[int(pid)] = (str(titel or ""), str(anfang or ""))
        if int(pid) in dossier.exclude_press_ids:
            continue
        if int(pid) in dossier.include_press_ids:
            ov = dossier.include_press_ids[int(pid)]
            extra_items[("press", int(pid))] = {
                "item_type": "press",
                "item_id": int(pid),
                "subtopic": ov.subtopic,
                "source": "manual",
                "reason": ov.reason,
            }
            continue
        if _any_match(dossier.exclude_press_patterns, str(titel or "")):
            continue
        p_source = ""
        p_reason = ""
        pat = _any_match(dossier.press_title_patterns, str(titel or ""))
        if pat:
            p_source = "title"
            p_reason = f"press_title:{pat}"
        else:
            pat = _any_match(dossier.press_lead_patterns, str(anfang or ""))
            if pat and not _any_match(dossier.exclude_press_patterns, str(anfang or "")[:180]):
                p_source = "mention"
                p_reason = f"press_lead:{pat}"
        if p_source:
            extra_items[("press", int(pid))] = {
                "item_type": "press",
                "item_id": int(pid),
                "subtopic": classify_subtopic(dossier, str(titel or "")),
                "source": p_source,
                "reason": p_reason,
            }

    # Wortbeiträge außerhalb der Akten-Grundakten (z. B. Einwohnerfragen oder
    # Haushaltsdebatten mit explizitem Bezug zum Neubau).
    speech_to_matter = store.speech_matter_map()
    dossier_mids = set(selected_matters)
    if hasattr(store, "speech_texts_filtered") and dossier.speech_sql_hints:
        speech_rows = store.speech_texts_filtered(
            dossier.speech_sql_hints,
            include_ids=set(dossier.include_speech_ids),
            min_year=dossier.min_year,
        )
    else:
        speech_rows = [
            (int(sid), "", "", str(text or ""), "")
            for sid, text in store.speech_texts()
        ]
    for sid, s_date, s_kind, text, answer in speech_rows:
        sid = int(sid)
        if sid in dossier.exclude_speech_ids:
            continue
        smid = speech_to_matter.get(sid)
        if smid in dossier_mids:
            continue  # bereits über die Grundakte in der Akte
        if smid in excluded_mids:
            continue  # hängt direkt an einer ausgeschlossenen Grundakte
        if sid in dossier.include_speech_ids:
            ov = dossier.include_speech_ids[sid]
            extra_items[("speech", sid)] = {
                "item_type": "speech",
                "item_id": sid,
                "subtopic": ov.subtopic,
                "source": "manual",
                "reason": ov.reason,
            }
            continue
        if dossier.min_year is not None and s_date:
            s_year = _year_of(s_date)
            if s_year is not None and s_year < dossier.min_year:
                continue
        # Hängt der Beitrag an einer sachfremden Einzel-Grundakte (z. B.
        # Bäderbetriebe, Bahnhofsvorplatz, Fliegerhorst), sind Seitenbemerkungen
        # zum Stadion nur Vergleiche — wir lassen nur freie TOPs (z. B.
        # Einwohnerfragestunde, allgemeine Aussprache) und Querschnitts-Berichte
        # (Haushalt, Beteiligungsbericht, Kreditaufnahmen) zu.
        if smid is not None:
            fm = by_id.get(smid)
            fm_title = str(fm.get("title") or "") if fm else ""
            if not _SPEECH_OMNIBUS_RE.search(fm_title):
                continue
        combined = f"{text}\n{answer}".strip()
        if not combined:
            continue
        pat = _any_match(dossier.speech_mention_patterns, combined)
        if not pat:
            continue
        if _any_match(dossier.exclude_speech_patterns, combined):
            continue
        # Wenn ein Beitrag ein Negativ-Muster (z. B. Marschwegstadion) nennt,
        # ohne zugleich ein starkes Neubau-Muster zu tragen, bleibt er draußen.
        if (
            _any_match(dossier.query_negative_patterns, combined)
            and not _any_match(dossier.query_positive_patterns, combined)
        ):
            continue
        sub = classify_subtopic(
            dossier,
            f"{text[:240]} {answer[:160]}".strip(),
            first_date=s_date or None,
            last_date=s_date or None,
        )
        if (
            s_kind == "citizen_question"
            and sub == dossier.default_subtopic
            and "beteiligung_buergerbegehren" in dossier.subtopic_map()
        ):
            sub = "beteiligung_buergerbegehren"
        extra_items[("speech", sid)] = {
            "item_type": "speech",
            "item_id": sid,
            "subtopic": sub,
            "source": "mention",
            "reason": f"speech:{pat}",
        }

    # Manuelle Einzel-Beschluss-Einschlüsse (falls gesetzt)
    for did, ov in dossier.include_decision_ids.items():
        if did not in dossier.exclude_decision_ids:
            extra_items[("decision", int(did))] = {
                "item_type": "decision",
                "item_id": int(did),
                "subtopic": ov.subtopic,
                "source": "manual",
                "reason": ov.reason,
            }

    return DossierScope(
        dossier=dossier,
        matters=selected_matters,
        extra_items=extra_items,
        from_materialized=False,
    )


def build(store: Any, stopp: Any = None) -> dict[str, dict[str, int]]:
    """Alle kuratierten Themenakten neu berechnen und in SQLite speichern.

    Wird am Ende von ``council.matters.build(store)`` automatisch mitgeführt.
    Gibt deterministische Zähler je Themenakte zurück (keine Zeitstempel).
    Bricht ``stopp()`` ab, bleibt der bisherige Stand unverändert stehen.
    """
    if stopp and stopp():
        return {}
    matter_rows: list[tuple[str, int, str, str, str]] = []
    item_rows: list[tuple[str, str, int, str, str, str]] = []
    stats: dict[str, dict[str, int]] = {}
    for key, dossier in THEMENAKTEN.items():
        if stopp and stopp():
            return {}
        scope = compute_dossier(store, dossier)
        for m in scope.matters.values():
            matter_rows.append((
                key, int(m["matter_id"]), str(m["subtopic"]),
                str(m["source"]), str(m["reason"]),
            ))
        n_press = 0
        n_speech = 0
        for it in scope.extra_items.values():
            item_rows.append((
                key, str(it["item_type"]), int(it["item_id"]),
                str(it["subtopic"]), str(it["source"]), str(it["reason"]),
            ))
            if it["item_type"] == "press":
                n_press += 1
            elif it["item_type"] == "speech":
                n_speech += 1
        stats[key] = {
            "matters": len(scope.matters),
            "press": n_press,
            "speech_mentions": n_speech,
        }
    if stopp and stopp():
        return {}
    store.replace_curated_dossiers(matter_rows, item_rows)
    if hasattr(store, "_curated_cache"):
        store._curated_cache.clear()
    db_key = _store_db_key(store)
    if db_key:
        with _PROCESS_CACHE_LOCK:
            for ck in [k for k in _PROCESS_CACHE if k[0] == db_key]:
                _PROCESS_CACHE.pop(ck, None)
    log.info("Kuratierte Themenakten: %s", stats)
    return stats


def load_dossier(store: Any, key: str, *, allow_compute: bool = True) -> DossierScope | None:
    """Lädt die materialisierte Themenakte.

    Sind die Tabellen noch leer (z. B. read-only-Snapshot oder vor dem ersten
    ``matters.build``), berechnet ``allow_compute=True`` den Umfang einmalig
    on-the-fly und cacht ihn prozessweit (nach Datenbankpfad + ``built_at``).
    Im heißen Web-Request-Pfad (``allow_compute=False``) erfolgt dagegen KEIN
    Vollaufbau — es gibt ``None`` zurück und der Standard-Rückfall greift.
    """
    dossier = get_dossier(key)
    if dossier is None:
        return None
    try:
        rows = store.curated_dossier_matters(key)
    except Exception:  # noqa: BLE001 — Tabelle fehlt evtl. in read-only-Snapshot
        rows = []
    if rows:
        try:
            item_rows = store.curated_dossier_items(key)
        except Exception:  # noqa: BLE001
            item_rows = []
        return DossierScope(
            dossier=dossier,
            matters={int(r["matter_id"]): r for r in rows},
            extra_items={(str(r["item_type"]), int(r["item_id"])): r for r in item_rows},
            from_materialized=True,
        )
    if not allow_compute:
        return None
    db_key = _store_db_key(store)
    fp = _db_fingerprint(store, db_key)
    if db_key:
        p_key = (db_key, key)
        with _PROCESS_CACHE_LOCK:
            entry = _PROCESS_CACHE.get(p_key)
            if entry is not None and entry[0] == fp:
                return entry[1]
        scope = compute_dossier(store, dossier)
        with _PROCESS_CACHE_LOCK:
            _PROCESS_CACHE[p_key] = (fp, scope)
        return scope
    cache_dict: dict[str, tuple[tuple[object, ...], DossierScope]] | None = getattr(
        store, "_curated_cache", None
    )
    if cache_dict is None:
        try:
            cache_dict = {}
            store._curated_cache = cache_dict
        except Exception:  # noqa: BLE001
            cache_dict = None
    if cache_dict is not None:
        entry = cache_dict.get(key)
        if entry is not None and entry[0] == fp:
            return entry[1]
    scope = compute_dossier(store, dossier)
    if cache_dict is not None:
        cache_dict[key] = (fp, scope)
    return scope


def _has_materialized_dossiers(store: Any) -> bool:
    if hasattr(store, "has_curated_dossiers"):
        return bool(store.has_curated_dossiers())
    try:
        return any(bool(store.curated_dossier_matters(k)) for k in THEMENAKTEN)
    except Exception:  # noqa: BLE001
        return False


def _foreign_dossier_scope(
    store: Any,
    start_matters: set[int],
    question: str = "",
    *,
    akte_matters: set[int] | None = None,
    allow_compute: bool = True,
) -> tuple[set[int], set[tuple[str, int]], set[int]]:
    """Sammelt fremde Grundakten, Akten-Items und Presse-IDs kuratierter
    Themenakten für den Rückfallweg.

    Fast-Path bei materialisierten Tabellen: Wenn keine der Akten-Grundakten
    zu einer kuratierten Themenakte gehört und ``question`` keine Themenakte
    explizit ausschließt, genügt ein einziger indizierter Lookup ohne
    ``load_dossier()``. Bei ``allow_compute=False`` ohne Materialisierung
    passiert nichts (kein Vollaufbau im Request).
    """
    from council import matters

    materialized = _has_materialized_dossiers(store)
    if not materialized and not allow_compute:
        return set(), set(), set()

    if materialized:
        check_mids = list((akte_matters or set()) | set(start_matters))
        hit_map = store.curated_dossiers_of_matters(check_mids) if check_mids else {}
        relevant_keys = [
            key for key, dossier in THEMENAKTEN.items()
            if key in hit_map or (question and is_excluded_query(dossier, question))
        ]
        if not relevant_keys:
            # Keine Überschneidung mit kuratierten Themenakten und keine
            # Negativ-Abgrenzung — eigenständige Titeltreffer (z. B. p=250 bei
            # „Förderung Klärschlammbeckensanierung“) bleiben unberührt.
            return set(), set(), set()
    else:
        relevant_keys = list(THEMENAKTEN)

    foreign_matters: set[int] = set()
    foreign_items: set[tuple[str, int]] = set()
    foreign_press: set[int] = set()
    for key in relevant_keys:
        scope = load_dossier(store, key, allow_compute=allow_compute)
        if scope is None or not scope.matters:
            continue
        explicit_neg = bool(question and is_excluded_query(scope.dossier, question))
        owned = set(scope.matters) if explicit_neg else (set(scope.matters) - set(start_matters))
        if akte_matters is not None and not explicit_neg:
            owned_in_akte = owned & akte_matters
        else:
            owned_in_akte = owned
        if owned_in_akte:
            foreign_matters |= owned_in_akte
            for item_type, item_id in store.items_of_matters(sorted(owned_in_akte)):
                if item_type in matters.ART:
                    foreign_items.add((matters.ART[item_type], int(item_id)))
        # Zusatz-Einträge und Presse nur dann abschirmen, wenn die Frage die
        # Themenakte explizit ausschließt ODER `akte` tatsächlich fremde
        # Grundakten dieser Themenakte (z. B. über einen Straßenslug) zog.
        if explicit_neg or owned_in_akte:
            for (item_type, item_id) in scope.extra_items:
                if item_type in matters.ART:
                    foreign_items.add((matters.ART[item_type], int(item_id)))
                if item_type == "press":
                    foreign_press.add(int(item_id))
    return foreign_matters, foreign_items, foreign_press


def shield_fallback_akte(
    store: Any,
    akte: dict[str, Any],
    start_matters: set[int],
    question: str = "",
    *,
    allow_compute: bool = True,
) -> tuple[dict[str, Any], set[int]]:
    """Schirmt den Standard-Rückfall (``matters.akte_von``) in einem einzigen
    Durchgang gegen fremde kuratierte Themenakten ab und liefert
    ``(bereinigte_akte, abzuschirmende_presse_ids)``."""
    akte_matters: set[int] = {int(m) for m in (akte.get("matters") or ())}
    foreign_matters, foreign_items, foreign_press = _foreign_dossier_scope(
        store, start_matters, question=question,
        akte_matters=akte_matters, allow_compute=allow_compute,
    )
    if not foreign_matters and not foreign_items:
        return akte, foreign_press
    cleaned = {
        **akte,
        "matters": akte_matters - foreign_matters,
        "items": set(akte.get("items") or ()) - foreign_items,
    }
    return cleaned, foreign_press


def exclude_foreign_dossier_items(
    store: Any,
    akte: dict[str, Any],
    start_matters: set[int],
    question: str = "",
    *,
    allow_compute: bool = True,
) -> dict[str, Any]:
    """Schirmt den Standard-Rückfall (``matters.akte_von``) gegen fremde
    kuratierte Themenakten ab."""
    cleaned, _ = shield_fallback_akte(
        store, akte, start_matters, question=question, allow_compute=allow_compute,
    )
    return cleaned


def foreign_dossier_press_ids(
    store: Any,
    start_matters: set[int],
    question: str = "",
    *,
    akte_matters: set[int] | None = None,
    allow_compute: bool = True,
) -> set[int]:
    """Presse-IDs fremder kuratierter Themenakten, die im Rückfallweg nicht
    über generische Titel-Treffer eingespielt werden sollen."""
    _, _, foreign_press = _foreign_dossier_scope(
        store, start_matters, question=question,
        akte_matters=akte_matters, allow_compute=allow_compute,
    )
    return foreign_press


# --------------------------------------------------------------------------- #
# Erkennung: Wann greift eine kuratierte Themenakte?
# --------------------------------------------------------------------------- #

def match_dossier(
    store: Any,
    question: str,
    decision_ids: list[int] | tuple[int, ...] = (),
    *,
    for_kern: bool = False,
    allow_compute: bool = True,
    dossier_key: str | None = None,
) -> tuple[DossierScope, list[str]] | None:
    """Prüft, ob Frage und/oder Suchtreffer eine kuratierte Themenakte treffen.

    Wenn ``dossier_key`` fest vorgegeben ist (z. B. von einer kuratierten
    Themenseite), greift diese Themenakte auch bei neutralen Fragen ohne
    Projektbegriff — außer die Frage trifft ``is_excluded_query``
    (Marschwegstadion, LzO …) oder die Akte ist bei ``allow_compute=False``
    nicht materialisiert.

    Regeln:
    1. Harte Negativ-Abgrenzung der Frage (``is_excluded_query``) blockiert
       immer — z. B. Marschwegstadion, LzO, Straßenumbenennungen, Stadionsingen.
    2. Fast-Path bei materialisierten Tabellen: Zuerst indizierter Lookup
       ``curated_dossiers_of_matters(entry_mids)``; ``load_dossier()`` wird nur
       bei Treffer oder eindeutigem Frage-Muster (``query_positive_patterns``)
       aufgerufen. Bei ``allow_compute=False`` ohne Materialisierung sofort
       ``None`` (kein Vollaufbau im Request).
    3. Enge Aktivierung gegen Themen-Hijacking:
       - ``query_positive_patterns`` (eindeutiger Projektbezug in der Frage),
         bei ``for_kern=True`` nur wenn mindestens ein zitierter Beschluss in
         der Akte liegt und mindestens die Hälfte der zitierten Grundakten
         dazugehört;
       - ODER projektspezifischer Hinweis (``query_hint_patterns``) plus
         Treffer auf Rang 1 bzw. mindestens zwei Treffer (bei ``for_kern=True``:
         strikte Mehrheit der zitierten Grundakten);
       - ODER (ohne Hinweis in der Frage) Rang 1 in der Akte UND mindestens
         zwei Treffer UND Mehrheit der Einstiegs-Grundakten in der Akte.
    """
    if dossier_key:
        dossier = get_dossier(dossier_key)
        if dossier is None or is_excluded_query(dossier, question):
            return None
        scope = load_dossier(store, dossier.key, allow_compute=allow_compute)
        if scope is None or not scope.matters:
            return None
        return scope, match_subtopics(dossier, question)

    materialized = _has_materialized_dossiers(store)
    if not materialized and not allow_compute:
        return None

    ids = [int(i) for i in decision_ids if i]
    entry_mids = store.matters_of_decisions(ids) if ids else set()
    first_mids = store.matters_of_decisions([ids[0]]) if ids else set()
    hit_map = (
        store.curated_dossiers_of_matters(list(entry_mids))
        if materialized and entry_mids
        else {}
    )

    for key, dossier in THEMENAKTEN.items():
        if is_excluded_query(dossier, question):
            continue
        strong_q = _any_match(dossier.query_positive_patterns, question) is not None
        hint_q = _any_match(dossier.query_hint_patterns, question) is not None
        if materialized and not strong_q and key not in hit_map:
            continue
        if materialized:
            hits = hit_map.get(key, set())
            first_hit = bool(first_mids & hits)
        else:
            scope_pre = load_dossier(store, key, allow_compute=allow_compute)
            if scope_pre is None or not scope_pre.matters:
                continue
            dossier_mids = set(scope_pre.matters)
            hits = entry_mids & dossier_mids
            first_hit = bool(first_mids & dossier_mids)

        n_entry = len(entry_mids)
        if for_kern:
            matched = bool(hits) and (
                (strong_q and len(hits) * 2 >= n_entry)
                or (hint_q and len(hits) * 2 > n_entry)
                or (first_hit and len(hits) >= 2 and len(hits) * 2 > n_entry)
            )
        else:
            matched = (
                strong_q
                or (hint_q and (first_hit or len(hits) >= 2))
                or (first_hit and len(hits) >= 2 and n_entry > 0 and len(hits) * 2 >= n_entry)
            )
        if not matched:
            continue
        scope = load_dossier(store, key, allow_compute=allow_compute)
        if scope is None or not scope.matters:
            continue
        return scope, match_subtopics(dossier, question)
    return None


def filter_foreign_context(
    dossier_key: str,
    question: str,
    *,
    press: list[dict[str, Any]] | tuple[dict[str, Any], ...] = (),
    decisions: list[dict[str, Any]] | tuple[dict[str, Any], ...] = (),
    speeches: list[dict[str, Any]] | tuple[dict[str, Any], ...] = (),
    keep_decision_ids: set[int] | frozenset[int] = frozenset(),
    keep_press_ids: set[int] | frozenset[int] = frozenset(),
    keep_speech_ids: set[int] | frozenset[int] = frozenset(),
) -> tuple[list[dict[str, Any]], list[dict[str, Any]], list[dict[str, Any]]]:
    """Bereinigt vorab geladene Suchkanäle (Presse, Beschlüsse, Debatten) gegen
    die harten Ausschlüsse einer aktiven kuratierten Themenakte.

    Verhindert, dass über generische Titel- oder FTS-Treffer (z. B.
    ``qa.press_title_ids``) ausgeschlossene Namensvettern wie Stadionsingen
    oder DFB-Pokalspiele im Marschwegstadion im Prompt und in den Quellen
    verbleiben. Bei Vergleichsfragen (die ein Negativ-Muster ausdrücklich
    mitfragen, z. B. „Neubau statt Marschwegstadion“) werden nur Treffer
    entfernt, deren Ausschlusswort nicht selbst in der Frage vorkommt.
    """
    dossier = get_dossier(dossier_key)
    if dossier is None:
        return list(press), list(decisions), list(speeches)
    q_low = (question or "").lower()

    def _keep_by_pattern(patterns: tuple[str, ...], text: str) -> bool:
        hit = _any_match(patterns, text)
        if not hit:
            return True
        return hit.lower() in q_low

    out_press = [
        p for p in press
        if int(p["id"]) in keep_press_ids
        or (
            int(p["id"]) not in dossier.exclude_press_ids
            and _keep_by_pattern(dossier.exclude_press_patterns, str(p.get("title") or ""))
        )
    ]

    def _is_excluded_dec_key(d: dict[str, Any]) -> bool:
        nr = str(d.get("template_number") or "").strip()
        if nr and f"v:{nr}" in dossier.exclude_matter_keys:
            return True
        t_norm = " ".join(str(d.get("title") or "").lower().split())
        if t_norm and f"t:{t_norm}" in dossier.exclude_matter_keys:
            return True
        return False

    out_dec = [
        d for d in decisions
        if int(d["id"]) in keep_decision_ids
        or (
            int(d["id"]) not in dossier.exclude_decision_ids
            and not _is_excluded_dec_key(d)
            and _keep_by_pattern(dossier.exclude_matter_patterns, str(d.get("title") or ""))
        )
    ]

    out_sp = [
        w for w in speeches
        if int(w["id"]) in keep_speech_ids
        or (
            int(w["id"]) not in dossier.exclude_speech_ids
            and _keep_by_pattern(
                dossier.exclude_speech_patterns,
                f"{w.get('text') or ''} {w.get('answer') or ''}",
            )
        )
    ]

    return out_press, out_dec, out_sp


# --------------------------------------------------------------------------- #
# Gezielte Auswahl für große Akten in „Frag den Rat“
# --------------------------------------------------------------------------- #

def _is_routine_decision(dossier: Themenakte, subtopic: str, decision: dict[str, Any]) -> bool:
    st = dossier.subtopic_map().get(subtopic)
    if st and st.is_routine:
        return True
    return bool(_ROUTINE_TITEL_RE.search(str(decision.get("title") or "")))


def _is_milestone(dossier: Themenakte, matter_meta: dict[str, Any], decision: dict[str, Any]) -> bool:
    if str(matter_meta.get("key") or "") in dossier.key_matter_keys:
        return True
    subtopic = str(matter_meta.get("subtopic") or "")
    if subtopic == "vorgeschichte":
        return False
    if _is_routine_decision(dossier, subtopic, decision):
        return False
    return (
        str(decision.get("committee") or "") == "Rat"
        and str(decision.get("outcome") or "") in ("accepted", "rejected")
    )


def _primary_decision(decs: list[dict[str, Any]]) -> dict[str, Any]:
    """Der führende Beschluss einer Grundakte: Rat vor Ausschuss, echte
    Abstimmung vor Kenntnisnahme, dann jüngstes Datum."""
    return max(
        decs,
        key=lambda d: (
            str(d.get("committee") or "") == "Rat",
            str(d.get("outcome") or "") in ("accepted", "rejected"),
            str(d.get("session_date") or "")[:10],
            int(d["id"]),
        ),
    )


def _collect_scope_ids(
    store: Any,
    scope: DossierScope,
) -> tuple[dict[int, int], set[int], dict[int, str], set[int], dict[int, int], set[int]]:
    """Sammelt alle IDs aus den Grundakten + Zusatz-Einträgen der Akte.

    Rückgabe:
    ``(dec_to_mid, extra_dec_ids, speech_subtopic, press_ids, delib_to_mid, matters_with_dec)``
    """
    mids = sorted(scope.matters)
    dec_to_mid: dict[int, int] = {}
    speech_subtopic: dict[int, str] = {}
    delib_to_mid: dict[int, int] = {}
    matters_with_dec: set[int] = set()

    for mid, item_type, item_id in store.items_of_matters_with_mid(mids):
        mid = int(mid)
        item_id = int(item_id)
        sub = str(scope.matters[mid]["subtopic"])
        if item_type == "decision":
            if item_id not in scope.dossier.exclude_decision_ids:
                dec_to_mid[item_id] = mid
                matters_with_dec.add(mid)
        elif item_type == "speech":
            if item_id not in scope.dossier.exclude_speech_ids:
                speech_subtopic[item_id] = sub
        elif item_type == "deliberation":
            delib_to_mid[item_id] = mid

    extra_dec_ids: set[int] = set()
    press_ids: set[int] = set()
    for (item_type, item_id), meta in scope.extra_items.items():
        if item_type == "press":
            if item_id not in scope.dossier.exclude_press_ids:
                press_ids.add(item_id)
        elif item_type == "speech":
            if item_id not in scope.dossier.exclude_speech_ids:
                speech_subtopic.setdefault(item_id, str(meta["subtopic"]))
        elif item_type == "decision":
            if item_id not in scope.dossier.exclude_decision_ids:
                extra_dec_ids.add(item_id)

    return dec_to_mid, extra_dec_ids, speech_subtopic, press_ids, delib_to_mid, matters_with_dec


def _select_decisions_budgeted(
    dossier: Themenakte,
    scope: DossierScope,
    all_decisions: list[dict[str, Any]],
    dec_to_mid: dict[int, int],
    matched_subtopics: list[str],
    entry_ids: set[int],
    max_decisions: int,
) -> list[dict[str, Any]]:
    """Wählt aus einer großen Akte gezielt die wichtigsten Beschlüsse aus:

    1. Je Grundakte zunächst nur die führende Station (Rat vor Ausschuss),
       damit Vorberatungen und Doppelungen keine Plätze verdrängen.
    2. Teilthemen-Treffer der Frage zuerst (bei engem Teilthema auch Routine).
    3. Strukturelle Meilensteine (``key_matter_keys`` + nicht-routine
       Ratsbeschlüsse) — sichert Grundsatzbeschluss, B-Plan 831, Vergabe,
       Bürgschaft, Notifizierung usw.
    4. Jüngste nicht-routine Beschlüsse.
    5. Routine-Beschlüsse (Sachstandsberichte, Jahresabschlüsse,
       Wirtschaftspläne) hart gedeckelt (max. 2), sofern nicht gefragt.
    """
    if not all_decisions:
        return []

    by_matter: dict[int, list[dict[str, Any]]] = defaultdict(list)
    singles: list[dict[str, Any]] = []
    for d in all_decisions:
        mid = dec_to_mid.get(int(d["id"]))
        if mid is not None and mid in scope.matters:
            by_matter[mid].append(d)
        else:
            singles.append(d)

    # Je Grundakte die führende Station bestimmen.
    primaries: list[tuple[dict[str, Any], dict[str, Any]]] = []
    for mid, decs in by_matter.items():
        primaries.append((scope.matters[mid], _primary_decision(decs)))
    for d in singles:
        sub = classify_subtopic(dossier, str(d.get("title") or ""))
        primaries.append(({"matter_id": None, "key": f"d:{d['id']}", "subtopic": sub}, d))

    matched_set = set(matched_subtopics)
    routine_requested = (
        "sachstandsberichte" in matched_set
        or "gesellschaft_haushalt" in matched_set
        or bool(_ROUTINE_TITEL_RE.search(" ".join(matched_subtopics)))
    )
    vorgeschichte_requested = "vorgeschichte" in matched_set

    chosen: list[dict[str, Any]] = []
    seen: set[int] = set()

    def add(d: dict[str, Any]) -> bool:
        did = int(d["id"])
        if did in seen or len(chosen) >= max_decisions:
            return False
        seen.add(did)
        chosen.append(d)
        return True

    def rank_key(pair: tuple[dict[str, Any], dict[str, Any]]) -> tuple:
        meta, d = pair
        sub = str(meta["subtopic"])
        routine = _is_routine_decision(dossier, sub, d)
        milestone = _is_milestone(dossier, meta, d)
        return (
            not routine,
            milestone,
            str(d.get("session_date") or "")[:10],
            int(d["id"]),
        )

    # Tier 1: Gefragte Teilthemen (spezifische Teilthemen bis zu 8 Plätze, das
    # breite Standard-Teilthema bis zu 6, damit zentrale Meilensteine aus
    # anderen Teilthemen wie B-Plan 831, Notifizierung und Bürgschaft immer
    # Platz behalten).
    if matched_set:
        only_default = matched_set == {dossier.default_subtopic}
        sub_cap = min(max_decisions, 6 if only_default else (8 if len(matched_set) == 1 else 7))
        sub_pool = [p for p in primaries if p[0]["subtopic"] in matched_set]
        sub_pool.sort(key=rank_key, reverse=True)
        for meta, d in sub_pool:
            if len(chosen) >= sub_cap:
                break
            if not routine_requested and _is_routine_decision(dossier, str(meta["subtopic"]), d):
                continue
            add(d)

    # Tier 2: Zentrale Meilensteine (sichert Kernbeschlüsse über die Jahre).
    milestones = [
        p for p in primaries
        if _is_milestone(dossier, p[0], p[1])
        and (vorgeschichte_requested or p[0]["subtopic"] != "vorgeschichte")
    ]
    milestones.sort(
        key=lambda p: (
            str(p[0].get("key") or "") in dossier.key_matter_keys,
            str(p[1].get("session_date") or "")[:10],
            int(p[1]["id"]),
        ),
        reverse=True,
    )
    for _meta, d in milestones:
        add(d)

    # Tier 3: Einstiegs-Treffer aus der Suche, sofern in der Akte (nicht Routine).
    if entry_ids:
        entry_pool = [
            p for p in primaries
            if int(p[1]["id"]) in entry_ids
            and not _is_routine_decision(dossier, str(p[0]["subtopic"]), p[1])
        ]
        entry_pool.sort(key=rank_key, reverse=True)
        for _meta, d in entry_pool:
            add(d)

    # Tier 4: Übrige nicht-routine Beschlüsse, neueste zuerst (Vorgeschichte nur
    # wenn gefragt oder danach noch Platz).
    rest_non_routine = [
        p for p in primaries
        if not _is_routine_decision(dossier, str(p[0]["subtopic"]), p[1])
        and (vorgeschichte_requested or p[0]["subtopic"] != "vorgeschichte")
    ]
    rest_non_routine.sort(key=rank_key, reverse=True)
    for _meta, d in rest_non_routine:
        add(d)

    # Tier 5: Routine-Beschlüsse streng gedeckelt (max. 2 ohne explizite Nachfrage).
    routine_pool = [
        p for p in primaries
        if _is_routine_decision(dossier, str(p[0]["subtopic"]), p[1])
    ]
    routine_pool.sort(
        key=lambda p: (str(p[1].get("session_date") or "")[:10], int(p[1]["id"])),
        reverse=True,
    )
    routine_limit = max_decisions if routine_requested else 2
    added_routine = 0
    for _meta, d in routine_pool:
        if added_routine >= routine_limit:
            break
        if add(d):
            added_routine += 1

    # Innerhalb der ausgewählten Menge neueste zuerst (wie akte_suche.material).
    chosen.sort(key=lambda d: (str(d.get("session_date") or ""), int(d["id"])), reverse=True)
    return chosen


def _select_press_budgeted(
    scope: DossierScope,
    press_rows: list[dict[str, Any]],
    matched_subtopics: list[str],
    max_press: int,
) -> list[dict[str, Any]]:
    """Wählt Pressemitteilungen aus der kuratierten Akte: Teilthema zuerst,
    dann neueste zuerst."""
    if not press_rows:
        return []
    press_rows = sorted(
        press_rows,
        key=lambda p: (str(p.get("date") or ""), int(p["id"])),
        reverse=True,
    )
    matched_set = set(matched_subtopics)
    chosen: list[dict[str, Any]] = []
    seen: set[int] = set()
    if matched_set:
        sub_cap = min(max_press, 4)
        for p in press_rows:
            if len(chosen) >= sub_cap:
                break
            meta = scope.extra_items.get(("press", int(p["id"])))
            if meta and meta["subtopic"] in matched_set:
                seen.add(int(p["id"]))
                chosen.append(p)
    for p in press_rows:
        if len(chosen) >= max_press:
            break
        if int(p["id"]) not in seen:
            seen.add(int(p["id"]))
            chosen.append(p)
    chosen.sort(key=lambda p: (str(p.get("date") or ""), int(p["id"])), reverse=True)
    return chosen


_FALTEN = str.maketrans({"ä": "ae", "ö": "oe", "ü": "ue", "ß": "ss"})
# Satzgrenze ohne deutsche Abkürzungen/Ordnungszahlen („68 Mio. Euro“, „Nr. 831“, „1. Juni“).
_SENTENCE_SPLIT_RE = re.compile(
    r"(?<!\bMio)(?<!\bMrd)(?<!\bNr)(?<!\bDr)(?<!\bSt)(?<!\brd)(?<!\bca)"
    r"(?<!\bz)(?<!\bB)(?<!\bAbs)(?<!\bArt)(?<!\bS)(?<!\d)"
    r"(?<=[.!?])\s+(?=[A-ZÄÖÜ0-9„\"(])"
)
_EINWOHNER_FRAGE_RE = re.compile(r"(?i)einwohnerfrage|fragestunde|einwohner|anfrage")
_FRAGE_KOPF_RE = re.compile(
    r"(?i)^(?:(?:antwort\s+(?:zu\s+)?)?frage\s+\d+\s*[:.]|zu\s+\d+\s*[:.)]|\d+\.\s+[A-ZÄÖÜ])"
)
_INLINE_FRAGE_SPLIT_RE = re.compile(
    r"(?i)(?<!\bzu)\s+(?=(?:antwort\s+zu\s+)?frage\s+\d+\s*[:.])"
)
_GELD_FRAGE_RE = re.compile(
    r"(?i)kosten|haushalt|finanz|beihilfe|b(?:ü|ue)rgschaft|zuschuss|betrag|budget|geld|euro|mio|fehlbetrag|miete"
)
_GELD_BETRAG_RE = re.compile(r"(?i)\b\d[\d.,]*\s*(?:mio\.?|millionen|mrd\.?|euro|€|prozent|%)\b")
_ALLGEMEIN_QUERY_WOERTER = frozenset("""
    stadion stadionneubau stadionbau oldenburg oldenburger stadt maastrichter
    strasse straße neues neue neuen neuer projekt vorhaben beschluss beschluesse
    aktuell aktuelle aktuellen stand gibt wurde wurden waren habe haben sind wird
    werden welche welcher welches wann warum wieso wieviel hoch hoehe
""".split())


def _query_terms(question: str) -> list[tuple[str, str, float]]:
    """Extrahiert gewichtete Suchstämme ``(stamm, umlaut_mehrzahl, gewicht)``
    aus einer Frage für deterministische Text- und Beitragsauswahl."""
    from council import qa

    raw_words = qa.extract_keywords(question or "")
    out: list[tuple[str, str, float]] = []
    seen: set[str] = set()
    for w in raw_words:
        wl = w.lower().strip()
        if len(wl) < 4 and not re.fullmatch(r"\d{3,4}|ovg|vfb|fnp|eu", wl):
            continue
        f = wl.translate(_FALTEN)
        if f in seen:
            continue
        seen.add(f)
        stamm = f[:-1] if len(f) > 5 and f.endswith("n") else f
        uml = qa._umlaut_mehrzahl(stamm) if len(stamm) >= 4 else ""
        # Spezifische Fragewörter zählen deutlich stärker als das generische
        # Dossier-Wort (z. B. „Normenkontrolle“, „Fehlbetrag“, „Mietgarantie“).
        weight = 0.35 if f in _ALLGEMEIN_QUERY_WOERTER else 1.5
        out.append((stamm, uml, weight))
    return out


def _cut_clean(text: str, limit: int) -> str:
    if len(text) <= limit:
        return text
    cut = text[:limit]
    # Bevorzugt an Satzende im letzten Viertel trennen, sonst an Wortgrenze.
    for sep in (". ", "! ", "? "):
        pos = cut.rfind(sep)
        if pos >= int(limit * 0.65):
            return cut[: pos + 1].rstrip()
    pos = cut.rfind(" ")
    if pos >= int(limit * 0.7):
        return cut[:pos].rstrip()
    return cut.rstrip()


def _split_chunks(text: str) -> list[str]:
    """Zerlegt einen Text absatzbewusst in handliche, satzsaubere Blöcke
    (ohne deutsche Abkürzungen wie „68 Mio. Euro“ zu zerschneiden).

    Kurze alleinstehende Abschnitts-Köpfe („Antwort zu Frage 5:“) werden direkt
    mit dem nachfolgenden Antwort-Absatz verbunden, damit Überschrift und Inhalt
    zusammenbleiben.
    """
    normalized = _INLINE_FRAGE_SPLIT_RE.sub("\n", text)
    raw_paras = [" ".join(p.split()) for p in re.split(r"\n+", normalized)]
    raw_paras = [p for p in raw_paras if p]
    merged_paras: list[str] = []
    i = 0
    while i < len(raw_paras):
        p = raw_paras[i]
        if len(p) <= 45 and _FRAGE_KOPF_RE.search(p) and i + 1 < len(raw_paras):
            merged_paras.append(f"{p} {raw_paras[i + 1]}")
            i += 2
        else:
            merged_paras.append(p)
            i += 1

    chunks: list[str] = []
    for para in merged_paras:
        if len(para) < 12:
            continue
        if len(para) <= 520:
            chunks.append(para)
            continue
        buf = ""
        for sent in _SENTENCE_SPLIT_RE.split(para):
            sent = sent.strip()
            if not sent:
                continue
            if buf and len(buf) + 1 + len(sent) > 460:
                chunks.append(buf)
                buf = sent
            else:
                buf = f"{buf} {sent}".strip() if buf else sent
        if buf:
            if len(buf) <= 560:
                chunks.append(buf)
            else:
                for start in range(0, len(buf), 440):
                    part = buf[start : start + 460].strip()
                    if len(part) >= 20:
                        chunks.append(part)
    return chunks


def focused_excerpt(
    text: str,
    question: str,
    *,
    lead_chars: int = 650,
    match_chars: int = 650,
    max_chunks: int = 6,
) -> str:
    """Kombiniert den Textanfang (``lead_chars``) mit den fragerelevantesten
    Passagen aus dem abgeschnittenen Rest (``match_chars``).

    Allgemeine Lösung gegen Informationsverlust bei langen Vorlagen (z. B.
    mehrseitige Fragen-/Antwort-Berichte) und langen Pressemitteilungen:
    - Kurze Texte bleiben unverändert.
    - Absatzgrenzen bleiben für die Segmentierung erhalten; deutsche
      Abkürzungen („68 Mio. Euro“, „Nr. 831“) werden nicht zerschnitten.
    - Bei breiten Übersichts-/Standfragen ohne spezifische Treffer im Resttext
      wird das verbleibende Budget mit dem Einstieg strukturierter Abschnitte
      (z. B. „Frage 2: …“, „Frage 3: …“) oder der Fortsetzung des Textanfangs
      gefüllt, statt das Budget ungenutzt abzuschneiden.
    """
    lines = [" ".join(ln.split()) for ln in (text or "").splitlines()]
    clean_para = "\n".join(ln for ln in lines if ln)
    clean_flat = " ".join(clean_para.split())
    if not clean_flat:
        return ""
    if len(clean_flat) <= lead_chars:
        return clean_flat
    lead = _cut_clean(clean_flat, lead_chars)
    if match_chars <= 0:
        return lead

    # Resttext absatzbewusst ab dem Ende von `lead` ermitteln.
    # Suche die Position des letzten Lead-Wortes in `clean_para`.
    pos = 0
    seen_chars = 0
    for idx_ch, ch in enumerate(clean_para):
        if ch == "\n":
            seen_chars += 1
        else:
            seen_chars += 1
        if seen_chars >= len(lead):
            pos = idx_ch + 1
            break
    tail_para = clean_para[pos:].strip()
    if not tail_para:
        return lead

    chunks = _split_chunks(tail_para)
    if not chunks:
        return lead

    terms = _query_terms(question)
    money_query = bool(_GELD_FRAGE_RE.search(question or ""))
    _q_block_re = re.compile(r"(?i)^frage\s+\d+\s*[:.]")
    _ans_block_re = re.compile(r"(?i)^antwort\s+(?:zu\s+)?frage\s+\d+\s*[:.]")

    scored: list[tuple[float, int]] = []
    if terms or money_query:
        for idx, ch in enumerate(chunks):
            f = ch.lower().translate(_FALTEN)
            score = 0.0
            specific_hits = 0
            for stamm, uml, weight in terms:
                if stamm in f or (uml and uml in f):
                    score += weight
                    if weight >= 1.0:
                        specific_hits += 1
            if money_query and _GELD_BETRAG_RE.search(ch):
                # Bei Kosten-/Haushaltsfragen bezifferte Passagen des Resttexts
                # (z. B. Fehlbetrag, Mittelabfluss, Zahlungsplan) einbeziehen.
                score += 1.05
                specific_hits += 1
            if score > 0 and (specific_hits > 0 or score >= 0.7):
                if re.search(r"\d", ch):
                    score += 0.35
                # Antwort-Abschnitte klar vor bloßen Frage-Wiederholungen der
                # Antragsteller priorisieren.
                if _q_block_re.match(ch):
                    score *= 0.35
                elif _ans_block_re.match(ch):
                    score += 0.45
                scored.append((score, idx))

    # Strukturierte Antwort-Abschnitte („Antwort zu Frage N:“) im Resttext
    # bestimmen, damit keine späte Antwort komplett verdrängt wird.
    ans_starts = [i for i, ch in enumerate(chunks) if _ans_block_re.match(ch)]

    # 1. Nach Relevanz (Score) innerhalb des Budgets auswählen — NICHT zuerst in
    #    Dokumentreihenfolge kürzen, sonst schneiden frühe Abschnitte späte
    #    hochgewichtete Antworten weg.
    selected: dict[int, str] = {}
    used = 0
    if ans_starts:
        # Für strukturierte Berichte mindestens eine kompakte Schicht pro
        # Antwort-Abschnitt reservieren, wenn Budget vorhanden ist.
        score_budget = int(match_chars * 0.70) if scored else 0
    else:
        score_budget = match_chars

    if scored:
        scored.sort(key=lambda t: (-t[0], t[1]))
        for _sc, idx in scored:
            if len(selected) >= max_chunks:
                break
            if idx in selected:
                continue
            ch = chunks[idx]
            add_len = len(ch) + (3 if selected else 0)
            if used + add_len > score_budget:
                continue
            selected[idx] = ch
            used += add_len

    # 2. Verbleibendes Budget gleichmäßig auf noch nicht vertretene Antwort-
    #    Abschnitte verteilen (inkl. der zugehörigen Fortsetzungs-Chunks),
    #    danach ggf. weitere hoch bewertete Treffer nachziehen.
    if ans_starts and used < match_chars - 140:
        # Welche Antwort-Abschnitte haben bereits mindestens einen Chunk in `selected`?
        covered_secs: set[int] = set()
        for idx_pos, si in enumerate(ans_starts):
            next_si = ans_starts[idx_pos + 1] if idx_pos + 1 < len(ans_starts) else len(chunks)
            if any(si <= k < next_si for k in selected):
                covered_secs.add(si)
        unpicked_secs = [si for si in ans_starts if si not in covered_secs]
        if unpicked_secs:
            rem_budget = match_chars - used
            per_sec = max(220, rem_budget // len(unpicked_secs))
            for si in unpicked_secs:
                pos_s = ans_starts.index(si)
                next_si = ans_starts[pos_s + 1] if pos_s + 1 < len(ans_starts) else len(chunks)
                # Nur Antwort-Chunks dieses Abschnitts (ohne nachfolgenden Frage-Kopf).
                sec_chunks = [
                    chunks[k] for k in range(si, min(next_si, si + 4))
                    if not _q_block_re.match(chunks[k])
                ]
                if not sec_chunks:
                    continue
                snip = _cut_clean(" ".join(sec_chunks), per_sec)
                add_len = len(snip) + (3 if selected else 0)
                if used + add_len <= match_chars:
                    selected[si] = snip
                    used += add_len

    # 3. Noch übriges Budget mit den nächsten hoch bewerteten Chunks füllen
    #    (erst Antwort-/Fließtext-Chunks, dann ggf. Frage-Chunks).
    if scored and used < match_chars - 140:
        for _sc, idx in scored:
            if idx in selected or len(selected) >= max_chunks + 4:
                continue
            ch = chunks[idx]
            add_len = len(ch) + (3 if selected else 0)
            if used + add_len <= match_chars:
                selected[idx] = ch
                used += add_len
            elif match_chars - used - (3 if selected else 0) >= 160 and not _q_block_re.match(ch):
                rem = match_chars - used - (3 if selected else 0)
                selected[idx] = _cut_clean(ch, rem) + "…"
                used = match_chars
                break

    if not selected:
        if not ans_starts:
            return _cut_clean(clean_flat, lead_chars + match_chars)
        return lead

    # Erst zum Schluss in Dokumentreihenfolge ausgeben.
    parts = [selected[i] for i in sorted(selected)]
    return f"{lead} […] " + " … ".join(parts)


def _select_speeches_budgeted(
    store: Any,
    question: str,
    beitraege: list[dict[str, Any]],
    speech_subtopic: dict[int, str],
    matched_subtopics: list[str],
    selected_decisions: list[dict[str, Any]],
    max_speeches: int,
    max_admin_speeches: int,
    *,
    newest_decision_date: str = "",
) -> list[dict[str, Any]]:
    """Wählt Wortbeiträge aus einer großen Akte aus:

    1. **Nach-Beschluss-Beiträge** (Sitzungen nach dem letzten protokollierten
       Beschluss der Akte, z. B. aktuelle Einwohnerfragen und
       Verwaltungsantworten) erhalten ein festes Kontingent, damit späte
       Entwicklungen nicht von älteren Großdebatten verdrängt werden.
    2. **Fragebezogene Beiträge** — mit Embeddings über Vektor-Nähe + Frische
       + Teilthema- und Stichwort-Bonus; ohne Embeddings über lexikalische
       Relevanz + Teilthema + Frische mit Deckel je TOP (max. 8), damit eine
       einzelne 200-Beiträge-Debatte nicht alle Plätze belegt.
    3. **Jüngste Aussagen der Verwaltung** (inkl. beantworteter
       Einwohnerfragen) werden immer zusätzlich gesichert.
    """
    from council import akte_suche

    if not beitraege:
        return []
    matched_set = set(matched_subtopics)
    vorgeschichte_requested = "vorgeschichte" in matched_set
    citizen_requested = bool(_EINWOHNER_FRAGE_RE.search(question or ""))
    terms = _query_terms(question)

    def lex_score(w: dict[str, Any]) -> float:
        blob = f"{w.get('top') or ''} {w.get('text') or ''} {w.get('answer') or ''}".lower().translate(_FALTEN)
        sc = 0.0
        for stamm, uml, weight in terms:
            if stamm in blob or (uml and uml in blob):
                sc += weight
        if citizen_requested and w.get("kind") in ("citizen_question", "inquiry"):
            sc += 1.5
        return sc

    # Ohne Nachfrage nach Vorgeschichte ältere 2014–2018-Debatten nachrangig.
    pool = [
        w for w in beitraege
        if vorgeschichte_requested or speech_subtopic.get(int(w["id"])) != "vorgeschichte"
    ]
    if not pool:
        pool = list(beitraege)
    pool.sort(key=lambda w: (str(w.get("session_date") or ""), int(w["id"])), reverse=True)

    gewaehlt: list[dict[str, Any]] = []
    seen: set[int] = set()

    if len(pool) <= max_speeches:
        gewaehlt = list(pool)
        seen = {int(w["id"]) for w in gewaehlt}
    else:
        # Tier S1: Beiträge nach dem jüngsten protokollierten Beschluss (bis zu 12 Plätze).
        if newest_decision_date:
            post_dec = [
                w for w in pool
                if str(w.get("session_date") or "")[:10] > newest_decision_date
            ]
            post_dec.sort(
                key=lambda w: (
                    lex_score(w),
                    str(w.get("session_date") or "")[:10],
                    int(w["id"]),
                ),
                reverse=True,
            )
            for w in post_dec[: min(12, max_speeches)]:
                gewaehlt.append(w)
                seen.add(int(w["id"]))

        rest_budget = max_speeches - len(gewaehlt)
        rest_pool = [w for w in pool if int(w["id"]) not in seen]

        if rest_budget > 0 and rest_pool:
            vec_picked: list[dict[str, Any]] = []
            try:
                from council import embeddings as emb

                ids, mat = emb._wb_matrix(store)
                zeile = {wid: i for i, wid in enumerate(ids)}
                mit = [w for w in rest_pool if w["id"] in zeile]
                if mit:
                    qv = emb.embed([question])[0]
                    werte = mat[[zeile[w["id"]] for w in mit]] @ qv
                    heute = date.today()
                    scores = [
                        float(werte[i])
                        + akte_suche.frische(mit[i], heute)
                        + (0.08 if speech_subtopic.get(int(mit[i]["id"])) in matched_set else 0.0)
                        + min(0.15, 0.04 * lex_score(mit[i]))
                        for i in range(len(mit))
                    ]
                    rang = sorted(range(len(mit)), key=lambda i: -scores[i])[:rest_budget]
                    vec_picked = [mit[i] for i in rang]
            except Exception:  # noqa: BLE001 — ohne Vektoren deterministischer Rückfall
                vec_picked = []

            if vec_picked:
                for w in vec_picked:
                    gewaehlt.append(w)
                    seen.add(int(w["id"]))
            else:
                heute = date.today()
                sel_sitz_top = {
                    (int(d["ksinr"]), str(d.get("item_number") or ""))
                    for d in selected_decisions
                    if d.get("ksinr") is not None
                }

                def fallback_key(w: dict[str, Any]) -> tuple:
                    ls = lex_score(w)
                    sub_hit = 1.0 if speech_subtopic.get(int(w["id"])) in matched_set else 0.0
                    top_hit = 0.4 if (int(w.get("ksinr") or 0), str(w.get("top") or "")) in sel_sitz_top else 0.0
                    fr = akte_suche.frische(w, heute) * 3.0
                    return (
                        ls + sub_hit + top_hit + fr,
                        str(w.get("session_date") or "")[:10],
                        int(w["id"]),
                    )

                ranked = sorted(rest_pool, key=fallback_key, reverse=True)
                per_top: dict[tuple[int, str], int] = defaultdict(int)
                per_top_cap = 8
                overflow: list[dict[str, Any]] = []
                for w in ranked:
                    if len(gewaehlt) >= max_speeches:
                        break
                    top_key = (int(w.get("ksinr") or 0), str(w.get("top") or ""))
                    if per_top[top_key] >= per_top_cap:
                        overflow.append(w)
                        continue
                    per_top[top_key] += 1
                    gewaehlt.append(w)
                    seen.add(int(w["id"]))
                for w in overflow:
                    if len(gewaehlt) >= max_speeches:
                        break
                    gewaehlt.append(w)
                    seen.add(int(w["id"]))

    # Tier S3: Jüngste Aussagen der Verwaltung (inkl. beantworteter Einwohnerfragen).
    admin_pool = [
        w for w in pool
        if akte_suche._ist_verwaltung(w) or (w.get("answer") or "").strip()
    ]
    admin_pool.sort(
        key=lambda w: (
            str(w.get("session_date") or "")[:10] > newest_decision_date if newest_decision_date else False,
            speech_subtopic.get(int(w["id"])) in matched_set,
            str(w.get("session_date") or "")[:10],
            int(w["id"]),
        ),
        reverse=True,
    )
    verwaltung = admin_pool[:max_admin_speeches]
    return gewaehlt + [w for w in verwaltung if int(w["id"]) not in seen]


def _select_announced(
    store: Any,
    scope: DossierScope,
    delib_to_mid: dict[int, int],
    matters_with_dec: set[int],
    newest_decision_date: str,
    matched_subtopics: list[str],
    max_announced: int,
    *,
    question: str = "",
    attach_excerpts: bool = False,
) -> list[dict[str, Any]]:
    """Angekündigte oder noch unprotokollierte Stationen der Themenakte:
    1. Alle Stationen NACH dem jüngsten protokollierten Beschluss der Akte.
    2. Zusätzlich unprotokollierte Vorlagen ohne Beschluss aus den letzten
       zwölf Monaten (z. B. ``26/0360`` Nutzungsvertrag/Mietgarantie), sofern
       keine Routine-Vorlage oder gezielt gefragt.

    Mit ``attach_excerpts=True`` erhalten offene Vorlagen einen fragebezogenen
    Textauszug (``excerpt``) aus ``council_templates.raw_text``, damit späte
    Antwort-Passagen langer Berichte (z. B. Fragen 2–7 in ``26/0944``) nicht
    durch reine 1-Zeilen-Titel oder Anfangskürzungen verloren gehen."""
    if not delib_to_mid:
        return []
    matched_set = set(matched_subtopics)
    routine_requested = "sachstandsberichte" in matched_set or "gesellschaft_haushalt" in matched_set
    cutoff = (
        date.fromisoformat(newest_decision_date) - timedelta(days=365)
        if len(newest_decision_date) == 10
        else date.today() - timedelta(days=365)
    ).isoformat()

    stationen: list[tuple[bool, dict[str, Any]]] = []
    routine_fallback: list[tuple[bool, dict[str, Any]]] = []
    for st in store.deliberations_by_ids(sorted(delib_to_mid)):
        d_str = str(st.get("date") or "")[:10]
        if not d_str:
            continue
        mid = delib_to_mid.get(int(st["id"]))
        meta = scope.matters.get(mid) if mid is not None else None
        sub = str(meta["subtopic"]) if meta else scope.dossier.default_subtopic
        is_routine = (
            bool(scope.dossier.subtopic_map().get(sub) and scope.dossier.subtopic_map()[sub].is_routine)
            or bool(_ROUTINE_TITEL_RE.search(str(st.get("title") or "")))
        )
        if d_str > newest_decision_date:
            if not is_routine or routine_requested:
                stationen.append((is_routine, st))
            else:
                routine_fallback.append((is_routine, st))
        elif (
            mid is not None
            and mid not in matters_with_dec
            and d_str >= cutoff
            and (not is_routine or routine_requested)
        ):
            st["past_unprotocolled"] = True
            stationen.append((is_routine, st))

    if not stationen and routine_fallback:
        stationen = routine_fallback

    stationen.sort(key=lambda pair: (str(pair[1].get("date") or "")[:10], 1 if pair[0] else 0, int(pair[1]["id"])))
    chosen = [st for _, st in stationen[:max_announced]]

    if attach_excerpts and chosen:
        nrs = [str(st.get("template_number") or "").strip() for st in chosen if st.get("template_number")]
        if nrs and hasattr(store, "vorlage_texts_for"):
            try:
                from council import vorlagen as vorlagen_mod

                texts = store.vorlage_texts_for(nrs)
                for st in chosen:
                    nr = str(st.get("template_number") or "").strip()
                    raw = texts.get(nr) if nr else None
                    if raw:
                        sauber = vorlagen_mod.excerpt(raw, None)
                        st["excerpt"] = focused_excerpt(
                            sauber, question, lead_chars=2200, match_chars=4400, max_chunks=16,
                        )
            except Exception:  # noqa: BLE001 — Auszug ist Zusatz, nie Blocker
                pass

    return chosen


def select_material(
    store: Any,
    scope: DossierScope,
    question: str,
    matched_subtopics: list[str],
    entry_ids: list[int] | tuple[int, ...] = (),
    *,
    max_decisions: int = 16,
    max_speeches: int = 50,
    max_admin_speeches: int = 4,
    max_press: int = 8,
    max_announced: int = 6,
) -> dict[str, Any]:
    """Stellt das Material für „Frag den Rat“ aus einer kuratierten Themenakte
    zusammen — im selben Format wie ``akte_suche.material``."""
    dec_to_mid, extra_dec_ids, speech_subtopic, press_ids, delib_to_mid, matters_with_dec = (
        _collect_scope_ids(store, scope)
    )
    all_dec_ids = sorted(set(dec_to_mid) | extra_dec_ids)
    haupt_ids = store.hauptbeschluesse(all_dec_ids)
    all_decisions = store.get_decisions_by_ids(sorted(haupt_ids))

    decisions = _select_decisions_budgeted(
        scope.dossier,
        scope,
        all_decisions,
        dec_to_mid,
        matched_subtopics,
        {int(i) for i in entry_ids if i},
        max_decisions,
    )

    neuester = max((str(d.get("session_date") or "")[:10] for d in all_decisions), default="")

    beitraege = store.wortbeitraege_by_ids(sorted(speech_subtopic))
    speeches = _select_speeches_budgeted(
        store,
        question,
        beitraege,
        speech_subtopic,
        matched_subtopics,
        decisions,
        max_speeches,
        max_admin_speeches,
        newest_decision_date=neuester,
    )

    if hasattr(store, "presse_full_by_ids"):
        presse_alle = store.presse_full_by_ids(sorted(press_ids))
    else:
        presse_alle = store.presse_by_ids(sorted(press_ids))
    presse = _select_press_budgeted(scope, presse_alle, matched_subtopics, max_press)
    for p in presse:
        volltext = p.pop("text", None) or p.get("auszug") or ""
        if volltext:
            p["auszug_kuratiert"] = focused_excerpt(
                str(volltext), question, lead_chars=650, match_chars=650, max_chunks=4,
            )

    announced = _select_announced(
        store, scope, delib_to_mid, matters_with_dec, neuester, matched_subtopics, max_announced,
        question=question, attach_excerpts=True,
    )

    return {
        "decisions": decisions,
        "speeches": speeches,
        "press": presse,
        "announced": announced,
        "curated": True,
        "all_decision_ids": sorted(all_dec_ids),
        "akte": {
            "matters": len(scope.matters),
            "entities": [scope.dossier.title],
            "curated_dossier": scope.dossier.key,
            "subtopics": list(matched_subtopics),
            "decisions": len(decisions),
            "decisions_total": len(all_decisions),
            "speeches": len(beitraege),
            "press": len(presse_alle),
        },
    }


def select_kern(
    store: Any,
    scope: DossierScope,
    cited_ids: list[int],
    question: str,
    matched_subtopics: list[str],
    *,
    max_press: int = 8,
    max_announced: int = 6,
) -> dict[str, Any]:
    """Kuratiertes Gegenstück zu ``akte_suche.kern`` (für „Zuletzt:“,
    Zeitleiste unter der Antwort und Eckdaten): sauber abgegrenzt ohne
    Namensvettern und ohne Lärm durch monatliche Routine-Berichte."""
    dec_to_mid, extra_dec_ids, _speech_sub, press_ids, delib_to_mid, matters_with_dec = (
        _collect_scope_ids(store, scope)
    )
    all_dec_ids = sorted(set(dec_to_mid) | extra_dec_ids)
    all_decisions = store.get_decisions_by_ids(sorted(store.hauptbeschluesse(all_dec_ids)))
    cited_set = {int(i) for i in cited_ids}
    matched_set = set(matched_subtopics)
    routine_requested = "sachstandsberichte" in matched_set or "gesellschaft_haushalt" in matched_set

    by_matter: dict[int, list[dict[str, Any]]] = defaultdict(list)
    singles: list[dict[str, Any]] = []
    for d in all_decisions:
        mid = dec_to_mid.get(int(d["id"]))
        if mid is not None and mid in scope.matters:
            by_matter[mid].append(d)
        else:
            singles.append(d)

    decisions: list[dict[str, Any]] = []
    seen: set[int] = set()
    for mid, decs in by_matter.items():
        sub = str(scope.matters[mid]["subtopic"])
        lead = _primary_decision(decs)
        if not routine_requested and _is_routine_decision(scope.dossier, sub, lead):
            if not any(int(d["id"]) in cited_set for d in decs):
                continue
        if int(lead["id"]) not in seen:
            seen.add(int(lead["id"]))
            decisions.append({**lead, "_curated": True})
        for d in decs:
            if int(d["id"]) in cited_set and int(d["id"]) not in seen:
                seen.add(int(d["id"]))
                decisions.append({**d, "_curated": True})
    for d in singles:
        if int(d["id"]) not in seen:
            seen.add(int(d["id"]))
            decisions.append({**d, "_curated": True})
    decisions.sort(key=lambda d: (str(d.get("session_date") or ""), int(d["id"])), reverse=True)

    presse_alle = store.presse_by_ids(sorted(press_ids))
    presse = [{**p, "_curated": True} for p in _select_press_budgeted(scope, presse_alle, matched_subtopics, max_press)]
    neuester = max((str(d.get("session_date") or "")[:10] for d in all_decisions), default="")
    announced = [
        {**st, "_curated": True}
        for st in _select_announced(
            store, scope, delib_to_mid, matters_with_dec, neuester, matched_subtopics, max_announced,
        )
    ]
    return {"decisions": decisions, "press": presse, "announced": announced}


# --------------------------------------------------------------------------- #
# Prüf- und Evaluations-Schnittstelle
# --------------------------------------------------------------------------- #

def audit_dossier(store: Any, key: str) -> dict[str, Any]:
    """Vollständiger, deterministischer Prüfbericht über Umfang, Teilthemen,
    Quellen, manuelle Ein-/Ausschlüsse und fehlende Schlüssel einer Themenakte.

    Schnittstelle für Evaluation und Abgleich gegen Referenzfälle.
    """
    scope = load_dossier(store, key)
    if scope is None:
        raise KeyError(f"Unbekannte Themenakte: {key!r}")
    dossier = scope.dossier
    all_keys = {str(m["key"]) for m in store.all_matters_meta()}
    dec_to_mid, extra_dec_ids, speech_subtopic, press_ids, delib_to_mid, _ = (
        _collect_scope_ids(store, scope)
    )
    haupt_ids = sorted(store.hauptbeschluesse(sorted(set(dec_to_mid) | extra_dec_ids)))
    decs_by_mid: dict[int, list[int]] = defaultdict(list)
    for did in haupt_ids:
        mid = dec_to_mid.get(did)
        if mid is not None:
            decs_by_mid[mid].append(did)

    subtopic_counts: dict[str, int] = defaultdict(int)
    matters_list: list[dict[str, Any]] = []
    for m in sorted(scope.matters.values(), key=lambda r: (str(r.get("first_date") or ""), int(r["matter_id"]))):
        subtopic_counts[str(m["subtopic"])] += 1
        mid = int(m["matter_id"])
        matters_list.append({
            "matter_id": mid,
            "key": m["key"],
            "title": m["title"],
            "first_date": m["first_date"],
            "last_date": m["last_date"],
            "subtopic": m["subtopic"],
            "source": m["source"],
            "reason": m["reason"],
            "is_milestone_key": str(m["key"]) in dossier.key_matter_keys,
            "decision_ids": decs_by_mid.get(mid, []),
        })

    present_keys = {str(m["key"]) for m in scope.matters.values()}
    return {
        "key": dossier.key,
        "title": dossier.title,
        "aliases": list(dossier.aliases),
        "from_materialized": scope.from_materialized,
        "counts": {
            "matters": len(scope.matters),
            "decisions": len(haupt_ids),
            "press": len(press_ids),
            "speeches": len(speech_subtopic),
            "deliberations": len(delib_to_mid),
        },
        "subtopics": {
            st.key: {"label": st.label, "matters": subtopic_counts.get(st.key, 0),
                     "is_routine": st.is_routine}
            for st in dossier.subtopics
        },
        "matters": matters_list,
        "decision_ids": haupt_ids,
        "press_ids": sorted(press_ids),
        "speech_ids": sorted(speech_subtopic),
        "deliberation_ids": sorted(delib_to_mid),
        "manual_includes_applied": sorted(k for k in dossier.include_matter_keys if k in present_keys),
        "manual_includes_missing": sorted(k for k in dossier.include_matter_keys if k not in all_keys),
        "manual_excludes_applied": sorted(k for k in dossier.exclude_matter_keys if k in all_keys),
        "key_matters_missing": sorted(k for k in dossier.key_matter_keys if k not in present_keys),
    }


# --------------------------------------------------------------------------- #
# Public topic-page view (GET /api/council/themenakte/{key})
# --------------------------------------------------------------------------- #

def _clean_text(text: str | None) -> str:
    return " ".join(str(text or "").split())


def _punkt_href(ksinr: int | None, item_number: str | None) -> str | None:
    if ksinr is None or not item_number or not str(item_number).strip():
        return None
    return f"/council/punkt?ksinr={int(ksinr)}&top={quote(str(item_number).strip(), safe='')}"


_WOCHENTAGE = ("Montag", "Dienstag", "Mittwoch", "Donnerstag", "Freitag", "Samstag", "Sonntag")

#: "… - Bericht": what the committee is asked to do, behind a dash at the end.
_PUNKT_ART_RE = re.compile(
    r"\s+[-–]\s+(Bericht|Beschluss|Kenntnisnahme|Information|Mitteilung|Vorberatung|"
    r"Empfehlung|Anhörung|Sachstand|Sachstandsbericht|Vorstellung|Beratung)\s*$"
)
#: "… (Gruppe Zukunft Oldenburg vom 07.12.2026)": who moved it, and when.
_PUNKT_ANTRAG_RE = re.compile(r"\s*\(([^()]*\bvom\s+\d{1,2}\.\d{1,2}\.\d{4})\)\s*$")


def _split_agenda_title(title: str) -> tuple[str, str | None, str | None]:
    """``(subject, mover, kind)`` of an agenda title. The Ratsinfo writes all
    three into one line; on the page the subject is the headline and the rest
    a small line below it."""
    text = _clean_text(title)
    kind = mover = None
    m = _PUNKT_ART_RE.search(text)
    if m:
        kind, text = m.group(1), text[:m.start()].rstrip()
    m = _PUNKT_ANTRAG_RE.search(text)
    if m and m.start() > 0:
        mover, text = m.group(1).strip(), text[:m.start()].rstrip()
    return text, mover, kind


def _upcoming_days(store: Any, scope: DossierScope, today: date) -> list[dict[str, Any]]:
    """Days from today on with a point of this dossier on a public agenda,
    soonest first — the first thing the topic page shows.

    One entry per day and each matter once: a motion that goes through a
    committee at 16:00 and the council at 18:00 is one point with two stops,
    not the same title twice."""
    if not hasattr(store, "upcoming_matter_agenda"):
        return []
    from council import ergebnisse

    days: dict[str, dict[str, Any]] = {}
    for r in store.upcoming_matter_agenda(sorted(scope.matters), today.isoformat()):
        try:
            tag = date.fromisoformat(r["date"])
        except (TypeError, ValueError):
            continue
        n = (tag - today).days
        if n < 0:
            continue
        day = days.setdefault(r["date"], {
            "date": r["date"],
            "date_label": f"{_WOCHENTAGE[tag.weekday()]}, {ergebnisse.datum_lang(r['date'])}",
            "days": n,
            "when_label": "heute" if n == 0 else "morgen" if n == 1 else f"in {n} Tagen",
            "punkte": {},
        })
        mid = int(r["matter_id"])
        punkt = day["punkte"].get(mid)
        if punkt is None:
            subject, mover, kind = _split_agenda_title(r.get("title") or "")
            punkt = day["punkte"][mid] = {
                "matter_key": str((scope.matters.get(mid) or {}).get("key") or ""),
                "title": subject,
                "antragsteller": mover,
                "art": kind,
                "template_number": r.get("template_number"),
                "stationen": [],
            }
        punkt["stationen"].append({
            "ksinr": int(r["ksinr"]),
            "committee": r.get("committee"),
            "time": r.get("time"),
            # "Ö 13.1" → "13.1": every point here is public, the page says "TOP".
            "top": re.sub(r"^Ö\s*", "", str(r["item_number"])),
            "href": _punkt_href(r["ksinr"], r["item_number"]),
        })
    out = []
    for day in sorted(days.values(), key=lambda d: d["date"]):
        punkte = list(day["punkte"].values())
        for p in punkte:
            p["stationen"].sort(key=lambda s: (s["time"] or "99:99", s["ksinr"]))
        # The day in the order things happen: by the first stop of each point.
        punkte.sort(key=lambda p: (p["stationen"][0]["time"] or "99:99", p["stationen"][0]["ksinr"]))
        out.append({**day, "punkte": punkte})
    return out


def pictures(dossier: Themenakte) -> tuple[DossierImage, ...]:
    """Every curated picture of a dossier in the order ``…/bild/{nr}`` counts
    them: the pictures of the head, then those of the chapters. A picture
    that stands in both places counts once."""
    return tuple(dict.fromkeys(
        dossier.images + tuple(ch.image for ch in dossier.chapters if ch.image is not None)))


def picture_mark(img: DossierImage) -> str:
    """Eight characters that change with the picture behind a number. The
    address carries them (``?v=``): the browser keeps ``…/bild/{nr}`` for a
    month, and a new order of the pictures would show the old one."""
    was = f"{img.file}|{img.document_id}|{img.page}|{img.clip}"
    return hashlib.sha256(was.encode()).hexdigest()[:8]


def preview_image(dossier: Themenakte, *, width: int = 1280) -> dict[str, str] | None:
    """The title picture for the card a messenger shows for a shared link."""
    if not dossier.images:
        return None
    img = dossier.images[dossier.title_image]
    nr = pictures(dossier).index(img) + 1
    return {"url": f"/api/council/themenakte/{dossier.key}/bild/{nr}?w={width}&v={picture_mark(img)}", "alt": img.alt}


def topic_pages(store: Any) -> list[dict[str, Any]]:
    """Every curated page with its title picture, in the order of
    ``THEMENAKTEN`` — the search shows them before anyone types. Until 4.0.0
    you had to know a page's name to find it."""
    if not features.an("themenseiten"):
        return []
    return [{"slug": dossier_page_slug(d), "name": d.title, "image": _credited(d)}
            for d in THEMENAKTEN.values() if store.has_curated_dossier(d.key)]


def _credited(dossier: Themenakte) -> dict[str, str] | None:
    """The title picture in the two sizes of a tile, with who made it. The licences of the photos ask for
    name and link; a picture from the templates links to no licence."""
    picture = preview_image(dossier, width=640)
    if picture is None:
        return None
    img = dossier.images[dossier.title_image]
    extra = {"small": (preview_image(dossier, width=400) or {}).get("url"),
             "credit": img.credit or dossier.image_credit, "credit_url": img.credit_url}
    return {**picture, **{k: v for k, v in extra.items() if v}}


def _timeline(phasen: list[dict[str, Any]], stationen: list[dict[str, Any]],
              today: date) -> list[dict[str, Any]]:
    """The years of the topic, oldest first, each with what happened outside
    the council (``projekt``) and in it (``rat``). A planned step stands in
    the year its plan names; one without a year comes last, under ``None``.
    Years without an entry are left out."""
    jahre: dict[str | None, dict[str, Any]] = {}

    def spalte(jahr: str | None) -> dict[str, Any]:
        return jahre.setdefault(jahr, {
            "jahr": jahr, "aktuell": jahr == str(today.year),
            "geplant": jahr is None or int(jahr) > today.year, "projekt": [], "rat": []})

    for ph in phasen:
        wann = str(ph["date_label"] or "")
        if ph["erreicht"]:
            jahr = str(ph["date"])[:4] if ph["date"] else None
            # The year stands on the axis: "April 2020" → "April".
            kurz = re.sub(r"\s*\b\d{4}$", "", wann).strip() or wann
        else:
            treffer = re.search(r"\b(20\d\d)\b", wann)
            jahr, kurz = (treffer.group(1) if treffer else None), wann
        spalte(jahr)["projekt"].append({
            "title": ph["label"], "wann": kurz or None, "zusatz": ph["detail"],
            "href": ph["href"], "geplant": not ph["erreicht"], "_iso": ph["date"] or "9999"})
    for st in stationen:
        if st["date"]:
            spalte(st["date"][:4])["rat"].append({
                "title": st["title"], "wann": f"{st['committee'] or 'Rat'}, {st['date'][8:10]}.{st['date'][5:7]}.",
                "zusatz": ", ".join(x for x in (st["outcome_label"], st["vote_label"]) if x) or None,
                "href": st["href"], "geplant": st["date"] > today.isoformat(), "_iso": st["date"]})
    out = sorted(jahre.values(), key=lambda s: s["jahr"] or "9999")
    for s in out:
        for seite in ("projekt", "rat"):
            s[seite].sort(key=lambda e: e["_iso"])
            for e in s[seite]:
                del e["_iso"]
    return out


def _party_key(party: str | None) -> str:
    """A group name for comparing: the minutes write "Bündnis 90/ Die Grünen"
    with and without the blank."""
    return re.sub(r"\s+", "", str(party or "")).lower()


def debate_speeches(store: Any, debate: Debate) -> list[dict[str, Any]]:
    """The speeches of the curated debate in the order of the minutes, each
    with the speaker's full name and group **of that day** (attendance list
    of the session — the register of persons only knows today's group), the
    office for members of the administration, and the passage of the minutes
    (``wortlaut``, ``None`` where it cannot be assigned). The stored minutes
    name staff of the administration only as "Die Verwaltung": such a speech
    stands under "Verwaltung" without a name. Any other speech without a named
    speaker ("Mehrere Mitglieder …") is nobody's voice and stays out."""
    if not hasattr(store, "wortbeitraege_am_punkt"):
        return []
    reden = []
    for r in store.wortbeitraege_am_punkt(debate.ksinr, debate.top):
        text = _clean_text(r.get("text"))
        if not text:
            continue
        if str(r.get("speaker") or "").strip():
            reden.append((r, str(r["speaker"])))
        elif text.startswith(minutes_passages.ADMINISTRATION + " "):
            reden.append((r, minutes_passages.ADMINISTRATION))
    if not reden:
        return []
    anwesend: dict[str, list[dict[str, Any]]] = {}
    for a in store.get_attendance(debate.ksinr):
        anwesend.setdefault(minutes_passages.surname(a.get("name")), []).append(a)
    raw = store.protocol_raw_text(debate.ksinr) or ""
    wortlaute = minutes_passages.assign(
        [sprecher for _, sprecher in reden],
        minutes_passages.passages(minutes_passages.point_section(raw, debate.top)))
    out: list[dict[str, Any]] = []
    for nr, ((r, sprecher), wortlaut) in enumerate(zip(reden, wortlaute), start=1):
        ohne_namen = sprecher == minutes_passages.ADMINISTRATION
        treffer = [] if ohne_namen else anwesend.get(minutes_passages.surname(sprecher), [])
        person = treffer[0] if len(treffer) == 1 else None
        verwaltung = ohne_namen or bool(person and person.get("role") == "administration")
        out.append({
            "nr": nr,
            "name": "Verwaltung" if ohne_namen else str(person["name"]) if person else sprecher,
            "party": "Verwaltung" if verwaltung else str((person or {}).get("party") or r.get("party") or ""),
            "amt": minutes_passages.office(wortlaut, sprecher) if verwaltung and not ohne_namen else "",
            "text": _clean_text(r["text"]),
            "seite": int(r["page"]) if r.get("page") else minutes_passages.page_of(raw, wortlaut),
            "wortlaut": wortlaut,
            "committee": r.get("committee"),
            "session_date": r.get("session_date"),
        })
    return out


def debate_silent_groups(store: Any, debate: Debate) -> list[str]:
    """Council groups that sat in the session, in the order of the attendance
    list — the caller drops those that spoke."""
    gruppen: list[str] = []
    for a in store.get_attendance(debate.ksinr):
        party = str(a.get("party") or "").strip()
        if a.get("role") in ("member", "chair") and party and party not in gruppen:
            gruppen.append(party)
    return gruppen


def debate_passages(store: Any, dossier: Themenakte) -> list[dict[str, Any]]:
    """The wording of the minutes for the speeches of the curated debate:
    ``[{nr, wortlaut}]``, numbered like ``debatte.gruppen[].beitraege[].nr``."""
    if dossier.debate is None:
        return []
    return [{"nr": r["nr"], "wortlaut": r["wortlaut"]}
            for r in debate_speeches(store, dossier.debate) if r["wortlaut"]]


def _ordered_subtopics(dossier: Themenakte) -> list[Subtopic]:
    """Display order for topic-page subtopics: default subtopic first, then
    other non-routine subtopics in configured order, then routine subtopics."""
    default_st = [s for s in dossier.subtopics if s.key == dossier.default_subtopic and not s.is_routine]
    other_non_routine = [s for s in dossier.subtopics if s.key != dossier.default_subtopic and not s.is_routine]
    routine = [s for s in dossier.subtopics if s.is_routine]
    return default_st + other_non_routine + routine


def _place(store: Any, dossier: Themenakte) -> dict[str, Any] | None:
    """The place of a topic page for its map: the outline drawn by hand, or
    the one of its development plan from the city's geodata."""
    if dossier.site:
        ring = [list(p) for p in (*dossier.site, dossier.site[0])]
        return {"lat": sum(lat for _, lat in dossier.site) / len(dossier.site),
                "lon": sum(lon for lon, _ in dossier.site) / len(dossier.site),
                "geojson": {"type": "Polygon", "coordinates": [ring]}, "legende": None}
    if not dossier.site_plan:
        return None
    key = bplan.schluessel(dossier.site_plan)
    plan = store.bplan_outlines_by_keys([key]).get(key)
    umriss = json.loads(plan["geojson"]) if plan else {}
    if umriss.get("type") != "Polygon":
        return None
    return {"lat": plan["lat"], "lon": plan["lon"], "geojson": umriss,
            "legende": f"Umrandet: Bebauungsplan {dossier.site_plan}"}


_UNIT_GAP = re.compile(r"(?<=\d) (?=€|Mio\.|Mrd\.|m[²³])|(?<=Mio\.|Mrd\.) (?=€)")


def _keep_units(text: str) -> str:
    """A number stays on one line with its unit ("5 Mio. €")."""
    return _UNIT_GAP.sub("\u00a0", text)


def public_dossier_view(store: Any, scope: DossierScope) -> dict[str, Any]:
    """Build the complete, public, ready-to-render topic-page payload for a
    materialized curated dossier.

    Visibility matches ``GET /api/council/entity/{slug}``:
    - Decisions are restricted to main decisions (``kind = 'decision'``) and
      filtered against non-public agenda items / locked titles.
    - Open templates (matters without a protocolled decision) appear only when
      backed by at least one public deliberation (``is_public = 1``) or public
      agenda item (``is_public = 1``).
    - Press releases are official city publications; speeches are reported as
      counts per subtopic only.
    - No LLM calls, no generated summaries, no cost sums.
    """
    from collections import Counter

    from council import akte_suche, ergebnisse, ris

    dossier = scope.dossier
    dec_to_mid, extra_dec_ids, speech_subtopic, press_ids, _delib_to_mid, _matters_with_dec = (
        _collect_scope_ids(store, scope)
    )

    all_dec_ids = sorted(set(dec_to_mid) | extra_dec_ids)
    haupt_ids = sorted(store.hauptbeschluesse(all_dec_ids))
    non_public = (
        store.non_public_decision_ids(haupt_ids)
        if hasattr(store, "non_public_decision_ids")
        else set()
    )
    public_dec_ids = [did for did in haupt_ids if did not in non_public]
    all_decisions = store.get_decisions_by_ids(public_dec_ids)

    decs_by_mid: dict[int, list[dict[str, Any]]] = defaultdict(list)
    for d in all_decisions:
        mid = dec_to_mid.get(int(d["id"]))
        if mid is not None and mid in scope.matters:
            decs_by_mid[mid].append(d)

    no_dec_mids = sorted(mid for mid in scope.matters if mid not in decs_by_mid)
    open_entries = (
        store.public_open_matter_entries(no_dec_mids)
        if hasattr(store, "public_open_matter_entries")
        else {}
    )
    press_rows = store.presse_by_ids(sorted(press_ids)) if press_ids else []

    def _outcome_label(outcome: str | None) -> str | None:
        return ergebnisse.ERGEBNIS_WORT.get(str(outcome)) if outcome else None

    # Milestones from key_matter_keys, authoritative decision per matter via
    # _primary_decision: the council's side of the timeline, and the context
    # of a question asked on the page (`milestone_lines`).
    key_to_mid = {str(m["key"]): mid for mid, m in scope.matters.items()}
    meilensteine: list[dict[str, Any]] = []
    for mkey in dossier.key_matter_keys:
        mid = key_to_mid.get(mkey)
        if mid is None:
            continue
        if decs_by_mid.get(mid):
            lead = _primary_decision(decs_by_mid[mid])
            iso = str(lead.get("session_date") or "")[:10] or None
            did = int(lead["id"])
            meilensteine.append({
                "matter_key": mkey,
                "date": iso,
                "date_label": ergebnisse.datum_lang(iso) if iso else None,
                "committee": lead.get("committee") or None,
                "title": _clean_text(lead.get("title")),
                "outcome_label": _outcome_label(str(lead["outcome"]) if lead.get("outcome") else None),
                "vote_label": akte_suche._stimmen_text(lead),
                "decision_id": did,
                "template_number": lead.get("template_number") or None,
                "href": f"/council/decision?id={did}",
            })
        elif mid in open_entries:
            op = open_entries[mid]
            iso = op.get("date") or None
            meilensteine.append({
                "matter_key": mkey,
                "date": iso,
                "date_label": ergebnisse.datum_lang(iso) if iso else None,
                "committee": op.get("committee") or None,
                "title": _clean_text(op.get("title")),
                "outcome_label": "noch ohne Protokoll",
                "vote_label": None,
                "decision_id": None,
                "template_number": op.get("template_number") or None,
                "href": _punkt_href(op.get("ksinr"), op.get("item_number")),
            })
    # Newest first; on the same day the curated order of ``key_matter_keys``
    # decides (the main decision before what follows from it).
    rang = {k: i for i, k in enumerate(dossier.key_matter_keys)}
    meilensteine.sort(key=lambda ms: rang.get(ms["matter_key"], len(rang)))
    meilensteine.sort(key=lambda ms: ms["date"] or "", reverse=True)

    # Full uncapped entries per subtopic (decisions, public open templates, press releases).
    entries_by_sub: dict[str, list[dict[str, Any]]] = defaultdict(list)
    for d in all_decisions:
        did = int(d["id"])
        mid = dec_to_mid.get(did)
        if mid is not None and mid in scope.matters:
            sub = str(scope.matters[mid]["subtopic"])
        elif ("decision", did) in scope.extra_items:
            sub = str(scope.extra_items[("decision", did)]["subtopic"])
        else:
            sub = classify_subtopic(dossier, str(d.get("title") or ""))
        iso = str(d.get("session_date") or "")[:10] or None
        outcome = str(d["outcome"]) if d.get("outcome") else None
        entries_by_sub[sub].append({
            "art": "decision",
            "id": did,
            "title": _clean_text(d.get("title")),
            "date": iso,
            "date_label": ergebnisse.datum_lang(iso) if iso else None,
            "committee": d.get("committee") or None,
            "outcome": outcome,
            "outcome_label": _outcome_label(outcome),
            "template_number": d.get("template_number") or None,
            "href": f"/council/decision?id={did}",
        })

    for mid, op in open_entries.items():
        sub = str(scope.matters[mid]["subtopic"])
        iso = op.get("date") or None
        entries_by_sub[sub].append({
            "art": "template",
            "id": int(op["kvonr"]),
            "title": _clean_text(op.get("title")),
            "date": iso,
            "date_label": ergebnisse.datum_lang(iso) if iso else None,
            "committee": op.get("committee") or None,
            "outcome": None,
            "outcome_label": "noch ohne Protokoll",
            "template_number": op.get("template_number") or None,
            "href": _punkt_href(op.get("ksinr"), op.get("item_number")),
        })

    for p in press_rows:
        pid = int(p["id"])
        meta = scope.extra_items.get(("press", pid))
        sub = str(meta["subtopic"]) if meta else classify_subtopic(dossier, str(p.get("title") or ""))
        iso = str(p.get("date") or "")[:10] or None
        entries_by_sub[sub].append({
            "art": "press",
            "id": pid,
            "title": _clean_text(p.get("title")),
            "date": iso,
            "date_label": ergebnisse.datum_lang(iso) if iso else None,
            "committee": None,
            "outcome": None,
            "outcome_label": "Pressemitteilung",
            "template_number": None,
            "href": p.get("url") or None,
        })

    speech_counts = Counter(speech_subtopic.values())
    teilthemen: list[dict[str, Any]] = []
    for st in _ordered_subtopics(dossier):
        items = entries_by_sub.get(st.key, [])
        items.sort(key=lambda e: (e["date"] or "", e["id"]), reverse=True)
        teilthemen.append({
            "key": st.key,
            "label": st.short_label or st.label,
            "is_routine": st.is_routine,
            "wortbeitraege_anzahl": int(speech_counts.get(st.key, 0)),
            "eintraege": items,
        })

    all_dates = [e["date"] for st in teilthemen for e in st["eintraege"] if e.get("date")]
    today_d = date.today()
    anstehend = _upcoming_days(store, scope, today_d)

    def _standing(mid: int, on: str) -> dict[str, Any]:
        """The decision of a base file that is meant: the one of the day
        ``on``, else the one that stands for the whole file."""
        of_day = [d for d in decs_by_mid[mid] if on and str(d.get("session_date") or "")[:10] == on]
        return _primary_decision(of_day or decs_by_mid[mid])

    def _lead_of(matter_key: str, on: str = "") -> dict[str, Any] | None:
        """The public decision that stands for a base file, or ``None``."""
        mid = key_to_mid.get(matter_key)
        if mid is None or not decs_by_mid.get(mid):
            return None
        return _standing(mid, on)

    def _kurz(iso: str) -> str:
        return f"{iso[8:10]}.{iso[5:7]}.{iso[:4]}" if len(iso) == 10 else ""

    def _source(lead: dict[str, Any], note: str = "") -> dict[str, str]:
        iso = str(lead.get("session_date") or "")[:10]
        return {
            "label": note or " · ".join(x for x in (lead.get("committee") or "", _kurz(iso)) if x),
            "href": f"/council/decision?id={int(lead['id'])}",
        }

    # Curated figures: only with a public decision behind them, and each part
    # that names its own decision only with that one.
    # A chapter may also cite a base file outside the dossier (the city's
    # budget): it resolves to its point on a public agenda.
    aussen = store.matter_ids_by_key(sorted(
        {src.matter_key for ch in dossier.chapters for src in ch.sources if src.matter_key} - set(key_to_mid)))
    aussen_entries = store.public_open_matter_entries(sorted(aussen.values()))

    def _matter_source(matter_key: str, on: str = "") -> dict[str, str] | None:
        """Label, title and page of ours for a base file: its public
        decision, or its point on a public agenda. ``None`` when neither is
        public here."""
        mid = key_to_mid.get(matter_key, aussen.get(matter_key))
        if mid is None:
            return None
        if decs_by_mid.get(mid):
            lead = _standing(mid, on)
            iso = str(lead.get("session_date") or "")[:10]
            teile = (lead.get("template_number") or "", lead.get("committee") or "", _kurz(iso))
            return {"label": " · ".join(x for x in teile if x),
                    "title": _clean_text(lead.get("title")),
                    "href": f"/council/decision?id={int(lead['id'])}"}
        op = open_entries.get(mid) or aussen_entries.get(mid)
        href = _punkt_href(op.get("ksinr"), op.get("item_number")) if op else None
        if not op or not href:
            return None
        teile = (op.get("template_number") or "", op.get("committee") or "", _kurz(str(op.get("date") or "")[:10]))
        return {"label": " · ".join(x for x in teile if x),
                "title": _clean_text(op.get("title")), "href": href}

    def _document_href(document_id: int, page: int = 0) -> str:
        return ris.file_url(document_id) + (f"#page={page}" if page else "")

    # Minutes as a source: what was said in a session and stands in no
    # decision (an oral report). Public minutes only; the link opens the page.
    _minutes_ksinrs = sorted(
        {fig.ksinr for fig in dossier.key_figures if fig.ksinr}
        | {fact.ksinr for fact in dossier.facts if fact.ksinr}
        | {src.ksinr for ch in dossier.chapters for src in ch.sources if src.ksinr}
        | {a.ksinr for q in dossier.party_questions for a in q.answers}
        | {st.ksinr for sh in dossier.shifts for st in sh.steps if st.ksinr}
        | {k for stance in dossier.stances for k, _ in stance.sources})
    _minutes_urls = store.protokoll_urls_fuer(list(_minutes_ksinrs)) if _minutes_ksinrs else {}

    def _minutes_source(ksinr: int, page: int = 0) -> dict[str, str] | None:
        url = _minutes_urls.get(ksinr)
        sitzung = store.get_session(ksinr) if url else None
        if not url or not sitzung:
            return None
        iso = str(sitzung.get("session_date") or "")[:10]
        teile = ("Protokoll", sitzung.get("committee") or "", _kurz(iso))
        return {"label": " · ".join(x for x in teile if x),
                "href": url + (f"#page={page}" if page else ""), "basis": url}

    kennzahlen: list[dict[str, Any]] = []
    for fig in dossier.key_figures:
        lead = _lead_of(fig.matter_key, fig.decided_on) if fig.matter_key else None
        # A figure from an attachment (a business plan) stands as soon as its
        # template is on a public agenda — it need not be decided yet. The same
        # holds for a report of the administration (``from_report``).
        offen = (_matter_source(fig.matter_key)
                 if lead is None and fig.matter_key and (fig.document_id or fig.from_report) else None)
        protokoll_q = _minutes_source(fig.ksinr, fig.page) if fig.ksinr and not fig.matter_key else None
        seite_q = ({"label": fig.source_note or "Quelle", "href": fig.source_url}
                   if fig.source_url and not fig.matter_key and not fig.ksinr else None)
        if lead is None and offen is None and protokoll_q is None and seite_q is None:
            continue
        if lead is not None:
            quelle0 = _source(lead, fig.source_note)
        elif offen is not None:
            quelle0 = {"label": fig.source_note or offen["label"], "href": offen["href"]}
        elif protokoll_q is not None:
            quelle0 = {"label": fig.source_note or protokoll_q["label"], "href": protokoll_q["href"]}
        else:
            assert seite_q is not None
            quelle0 = seite_q
        if fig.document_id and (lead is not None or offen is not None):
            quelle0["href"] = _document_href(fig.document_id, fig.page)
        quellen = [quelle0]
        teile: list[dict[str, Any]] = []
        for part in fig.parts:
            eigen = _lead_of(part.matter_key) if part.matter_key else None
            if part.matter_key and eigen is None:
                continue
            if eigen is not None:
                quelle = _source(eigen)
                if part.document_id:
                    quelle["href"] = _document_href(part.document_id, part.page)
                # Two decisions of one evening read the same ("Rat · 01.06.2026"):
                # the line names the session once, each part links its own.
                if all(q["label"] != quelle["label"] for q in quellen):
                    quellen.append(quelle)
            teile.append({
                "label": part.label, "value": part.value, "value_label": part.value_label,
                "href": quelle["href"] if eigen is not None else None,
                "gruppe": part.group or None,
            })
        kennzahlen.append({
            "value": fig.value, "unit": fig.unit, "label": fig.label,
            "art": fig.kind, "teile": teile, "quellen": quellen,
            "hinweis": fig.note or None,
        })

    # Where the project stands: a phase is reached once its decision is
    # public and accepted. The state line names the last reached and the
    # first open phase that carry a wording.
    phasen: list[dict[str, Any]] = []
    for ph in dossier.phases:
        lead = _lead_of(ph.matter_key) if ph.matter_key else None
        beschlossen = lead is not None and lead.get("outcome") == "accepted"
        # A step outside the council is reached on its curated date.
        extern = not ph.matter_key and bool(ph.date) and ph.date <= today_d.isoformat()
        erreicht = beschlossen or extern
        iso = (str(lead.get("session_date") or "")[:10] if beschlossen and lead
               else ph.date if extern else "")
        phasen.append({
            "label": ph.label,
            "erreicht": erreicht,
            "aktuell": False,
            "date": iso or None,
            # An open step says when it is expected, if anyone has said so.
            "date_label": ((ph.date_label if extern and ph.date_label else _kurz(iso))
                           or (ph.plan if not erreicht else "") or None),
            "detail": (akte_suche._stimmen_text(lead) if beschlossen and lead else None) or ph.note or None,
            "href": (f"/council/decision?id={int(lead['id'])}" if beschlossen and lead
                     else ph.source_url if extern and ph.source_url else None),
            "_status": ph.status, "_matter": ph.matter_key,
        })
    letzte = max((i for i, ph in enumerate(phasen) if ph["erreicht"]), default=None)
    if letzte is not None:
        phasen[letzte]["aktuell"] = True
    status_teile = [
        next((ph["_status"] for ph in reversed(phasen) if ph["erreicht"] and ph["_status"]), ""),
        next((ph["_status"] for ph in phasen if not ph["erreicht"] and ph["_status"]), ""),
    ]
    # A phase that is a council decision stands on the council's side of the
    # timeline, under the short title of its station. Within a year the order
    # of ``stations`` decides on one and the same day.
    nach_akte = {ms["matter_key"]: ms for ms in meilensteine}
    zeitstrahl = _timeline(
        [ph for ph in phasen if not ph["_matter"]],
        [{**nach_akte[k], "title": titel or nach_akte[k]["title"]}
         for k, titel in dossier.stations or [(k, "") for k in dossier.key_matter_keys] if k in nach_akte],
        today_d)
    for ph in phasen:
        del ph["_status"], ph["_matter"]

    # The fact sheet: a row stands only with its source — the public decision
    # of its base file (or its point on a public agenda, for a report nobody
    # votes on), or the official page it names.
    steckbrief: list[dict[str, Any]] = []
    for fact in dossier.facts:
        if fact.matter_key:
            lead = _lead_of(fact.matter_key)
            offen = _matter_source(fact.matter_key) if lead is None else None
            if lead is not None:
                quelle = _source(lead)
            elif offen is not None:
                # "26/0360 · Ausschuss … · 06.05.2026" → without the number,
                # like the rows around it.
                quelle = {"label": offen["label"].partition(" · ")[2] or offen["label"], "href": offen["href"]}
            else:
                continue
            if fact.document_id:
                # The attachment prints it, not the template: open that page.
                quelle = {"label": fact.source_label or quelle["label"],
                          "href": _document_href(fact.document_id, fact.page)}
        elif fact.source_url:
            quelle = {"label": fact.source_label or "Quelle", "href": fact.source_url}
        elif fact.ksinr and (pq := _minutes_source(fact.ksinr, fact.page)) is not None:
            quelle = {"label": pq["label"].partition(" · ")[2], "href": pq["href"]}
        else:
            continue
        ort = None
        if fact.place:
            # Numbered in the order of the rows that are shown.
            lon, lat = fact.place
            ort = {"nr": sum(1 for f in steckbrief if f["ort"]) + 1, "lat": lat, "lon": lon}
        steckbrief.append({"label": fact.label, "value": fact.value, "quelle": quelle, "ort": ort})

    # Reading chapters: text as curated, each statement with the numbers of
    # its sources. A source stands only while it is public here — the decision
    # of a base file or its point on a public agenda, an attachment of such a
    # file, or an official page; a marker to anything else is dropped.
    def _chapter_source(src: ChapterSource) -> dict[str, Any] | None:
        if src.matter_key:
            q = _matter_source(src.matter_key, src.decided_on)
            if q is None:
                return None
            if src.document_id:
                return {"label": "Anlage zu " + q["label"], "title": src.title or q["title"],
                        "href": _document_href(src.document_id), "seiten": _document_href(src.document_id)}
            return {"label": q["label"], "title": src.title or q["title"], "href": q["href"], "seiten": ""}
        if src.url:
            return {"label": src.label or "Quelle", "title": src.title, "href": src.url, "seiten": ""}
        if src.ksinr:
            pq = _minutes_source(src.ksinr)
            if pq is None:
                return None
            return {"label": pq["label"], "title": src.title, "href": pq["href"], "seiten": pq["basis"]}
        return None

    # A picture with the number of its address. A page of an attachment only
    # while the decision that carries the head's pictures is public; a free
    # photo from the repo always. The credit of an attachment page leads to
    # that page of the document.
    bild_lead = _lead_of(dossier.image_matter_key) if dossier.image_matter_key else None
    _bilder_frei = not dossier.image_matter_key or bild_lead is not None
    _bild_nr = {img: nr for nr, img in enumerate(pictures(dossier), start=1)}

    def _bild(img: DossierImage | None) -> dict[str, Any] | None:
        if img is None or not (img.file or _bilder_frei):
            return None
        href = img.credit_url or (_document_href(img.document_id, img.page) if img.document_id else None)
        return {"nr": _bild_nr[img], "v": picture_mark(img), "alt": img.alt, "hell": img.light,
                "kurz": img.caption or None,
                "nachweis": {"text": img.credit, "href": href} if img.credit else None}

    kapitel: list[dict[str, Any]] = []
    for ch in dossier.chapters:
        offene = {src.ref: q for src in ch.sources if (q := _chapter_source(src)) is not None}
        nummern: dict[str, int] = {}

        def _zitate(marke: str, offene: dict[str, dict[str, Any]] = offene,
                    nummern: dict[str, int] = nummern) -> list[dict[str, Any]]:
            """``"plan:3, vertrag"`` → the numbered citations, in the order of
            first use within the chapter."""
            out: list[dict[str, Any]] = []
            for roh in marke.split(","):
                ref, _, seite = roh.strip().partition(":")
                q = offene.get(ref)
                if q is None:
                    continue
                nr = nummern.setdefault(ref, len(nummern) + 1)
                # A page only where the source is a document that has pages.
                page = int(seite) if seite.isdigit() and q["seiten"] else 0
                out.append({"nr": nr, "seite": page or None,
                            "href": f"{q['seiten']}#page={page}" if page else q["href"]})
            return out

        teile_out: list[dict[str, Any]] = []
        for part in ch.parts:
            stuecke: list[dict[str, Any]] = []
            pos = 0
            for m in CITATION_MARKER.finditer(part.text):
                stuecke.append({"text": _keep_units(part.text[pos:m.start()].strip()), "quellen": _zitate(m.group(1))})
                pos = m.end()
            rest = part.text[pos:].strip()
            if rest:
                stuecke.append({"text": _keep_units(rest), "quellen": []})
            teile_out.append({
                "title": part.title or None,
                "text": " ".join(x["text"] for x in stuecke) or None,
                "stuecke": stuecke,
                "zeilen": [{"label": a, "value": b, "quellen": _zitate(c)} for a, b, c in part.rows],
            })
        # Sources nobody cites keep their place at the end of the list.
        for ref in offene:
            nummern.setdefault(ref, len(nummern) + 1)
        kapitel.append({
            "key": ch.key, "title": ch.title, "frage": ch.question,
            "bild": _bild(ch.image),
            "fakt": {"value": ch.fact[0], "label": ch.fact[1]} if ch.fact[0] else None,
            "teile": teile_out,
            "quellen": [{"nr": nr, "label": offene[ref]["label"], "title": offene[ref]["title"] or None,
                         "href": offene[ref]["href"]}
                        for ref, nr in sorted(nummern.items(), key=lambda x: x[1])],
        })
    kapitel_titel = {ch.key: ch.title for ch in dossier.chapters}

    # Who said what across all sessions: per party and group the lines of
    # the reading register (generated), and above them the position written
    # by hand, where the dossier has one — with the pages of the minutes it
    # rests on. A hand-written position stands only while all its minutes are
    # public. The page carries the newest lines; the rest is fetched.
    haltungen: dict[str, dict[str, Any]] = {}
    for stance in dossier.stances:
        nummern: dict[int, int] = {}
        belege: list[dict[str, Any]] = []
        for ksinr, _ in stance.sources:
            if ksinr in nummern:
                continue
            q = _minutes_source(ksinr)
            if q is None:
                break
            nummern[ksinr] = len(nummern) + 1
            belege.append({"nr": nummern[ksinr], "label": q["label"], "title": None, "href": q["basis"]})
        else:
            stuecke: list[dict[str, Any]] = []
            pos = 0
            for m in MINUTES_MARKER.finditer(stance.text):
                seiten = [x.strip().partition(":") for x in m.group(1).split(",")]
                stuecke.append({"text": _keep_units(stance.text[pos:m.start()].strip()), "quellen": [
                    {"nr": nummern[int(k)], "seite": int(seite), "href": f"{_minutes_urls[int(k)]}#page={seite}"}
                    for k, _, seite in seiten]})
                pos = m.end()
            haltungen[stance.party] = {"stuecke": stuecke, "quellen": belege}

    # The council's questions as the columns of the table, and per party its
    # answer to each — none where the minutes give none, or are not public.
    antworten: dict[str, list[dict[str, Any] | None]] = defaultdict(lambda: [None] * len(dossier.party_questions))
    for i, frage in enumerate(dossier.party_questions):
        for a in frage.answers:
            q = _minutes_source(a.ksinr, a.page)
            if q is not None:
                antworten[a.party][i] = {"art": a.kind, "text": a.text}
    gruppen_alle = themenakten_grundlage.party_lines(store, dossier.key, _public_templates(teilthemen))
    fraktionen: dict[str, Any] | None = None
    if gruppen_alle:
        zeilen_alle = [z for g in gruppen_alle for z in g["zeilen"]]
        fraktionen = {
            "debatten": (themenakten_grundlage.counts(store, dossier.key, _public_templates(teilthemen)) or {}).get("debatten", 0),
            "von": min(z["date"] for z in zeilen_alle)[:4],
            "bis": max(z["date"] for z in zeilen_alle)[:4],
            # Factions change with an election: until the new council has
            # debated the topic, the page says whose positions these are.
            "vor_neuem_rat": max(z["date"] for z in zeilen_alle) < committee_rules.TERM_START,
            "fragen": [{"jahr": f.year, "frage": f.question, "ausgang": f.outcome} for f in dossier.party_questions],
            "gruppen": [{
                "key": g["key"], "party": g["party"], "anzahl": g["anzahl"], "von": g["von"], "bis": g["bis"],
                "haltung": haltungen.get(g["key"]),
                "antworten": antworten[g["key"]],
                "zeilen": g["zeilen"][:themenakten_grundlage.ZEILEN_VORAB],
                "weitere": max(len(g["zeilen"]) - themenakten_grundlage.ZEILEN_VORAB, 0),
                # Under questions, a party without a single answer comes last.
            } for g in sorted(gruppen_alle, key=lambda g: bool(dossier.party_questions) and not any(antworten[g["key"]]))],
        }

    # What moved: every announcement of a date or figure as a stroke on the
    # scale of its series; lengths start at zero. The page shows one series at
    # a time, so each has a time axis of its own that fits it closely. A step
    # stands only with a public source, a series only with two steps.
    def _jahr(iso: str) -> float:
        return int(iso[:4]) + (int(iso[5:7]) - 1) / 12 + (int(iso[8:10]) - 1) / 365

    def _shift_href(st: ShiftStep) -> str | None:
        if st.ksinr:
            q = _minutes_source(st.ksinr, st.page)
            return q["href"] if q else None
        if st.matter_key:
            quelle = _matter_source(st.matter_key)
            return quelle["href"] if quelle else None
        return st.source_url or None

    offene_schritte = [(sh, [(st, href) for st in sh.steps if (href := _shift_href(st)) is not None])
                       for sh in dossier.shifts]
    offene_schritte = [(sh, steps) for sh, steps in offene_schritte if len(steps) >= 2]
    verschiebungen: list[dict[str, Any]] = []
    for sh, steps in offene_schritte:
        von, bis = 0.0, max(st.value for st, _ in steps)
        achse: list[dict[str, Any]] = []
        heute = None
        if sh.kind == "dates":
            werte = [x for st, _ in steps for x in (_jahr(st.said), st.value)]
            von, bis = float(math.floor(min(werte))), float(math.ceil(max(werte)))
            schritt = 2 if bis - von <= 14 else 5
            achse = [{"label": str(j), "pos": round((j - von) / (bis - von) * 100, 1)}
                     for j in range(int(von) + 1, int(bis)) if j % schritt == 0]
            jetzt = _jahr(today_d.isoformat())
            heute = round((jetzt - von) / (bis - von) * 100, 1) if von < jetzt < bis else None
        legende = (sh.note or None) if sh.kind == "dates" else " ".join(
            x for x in (f"Balken: {sh.bar_label}.", sh.note) if x)
        verschiebungen.append({
            "title": sh.title, "art": sh.kind, "hinweis": legende, "achse": achse, "heute": heute,
            "schritte": [{
                "gesagt": st.said_label, "wert": st.value_label, "href": href,
                "von": round(((_jahr(st.said) if sh.kind == "dates" else 0.0) - von) / (bis - von) * 100, 1),
                "bis": round((st.value - von) / (bis - von) * 100, 1),
                "aktuell": i == len(steps) - 1,
            } for i, (st, href) in enumerate(steps)],
        })

    # The debate: every speech at the curated point, bundled by group. The
    # short text is the automatic summary of the minutes — a paraphrase, never
    # set in quotation marks; the wording of the minutes is fetched on demand
    # (``debate_passages``).
    debatte: dict[str, Any] | None = None
    reden = debate_speeches(store, dossier.debate) if dossier.debate else []
    if dossier.debate and reden:
        deb = dossier.debate
        lead = _lead_of(deb.matter_key) if deb.matter_key else None
        iso = str(reden[0].get("session_date") or "")[:10]
        protokoll = (store.protokoll_urls_fuer([deb.ksinr]).get(deb.ksinr)
                     if hasattr(store, "protokoll_urls_fuer") else None)
        kuratiert = {_party_key(p.party): p for p in deb.positions}
        gruppen: dict[str, dict[str, Any]] = {}
        for r in reden:
            pos = kuratiert.get(_party_key(r["party"]))
            g = gruppen.setdefault(_party_key(r["party"]), {
                "party": r["party"] or "Ohne Fraktion",
                "stance": pos.stance if pos else "",
                "position": pos.text if pos else "",
                "beitraege": [],
            })
            g["beitraege"].append({
                "nr": r["nr"], "name": r["name"], "amt": r["amt"], "text": r["text"],
                "seite": r["seite"],
                "href": f"{protokoll}#page={r['seite']}" if protokoll and r["seite"] else protokoll,
                "wortlaut": bool(r["wortlaut"]),
            })
        rang = {_party_key(p.party): i for i, p in enumerate(deb.positions)}
        debatte = {
            "source_label": " · ".join(x for x in (reden[0].get("committee") or "", _kurz(iso)) if x),
            "href": f"/council/decision?id={int(lead['id'])}" if lead else f"/council/sitzung?ksinr={deb.ksinr}",
            "protokoll_href": protokoll,
            "anzahl": len(reden),
            "gruppen": sorted(gruppen.values(),
                              key=lambda g: rang.get(_party_key(g["party"]), len(rang))),
            "ohne_beitrag": [p for p in debate_silent_groups(store, deb)
                             if _party_key(p) not in gruppen],
        }

    bilder = [b for img in dossier.images if (b := _bild(img)) is not None]
    titelbild = _bild(dossier.images[dossier.title_image]) if dossier.images else None
    bildnachweis = None
    if bilder and dossier.image_credit:
        vorlage = (bild_lead or {}).get("template_number")
        bildnachweis = {
            "text": dossier.image_credit + (f", Anlage zur Vorlage {vorlage}" if vorlage else ""),
            "href": f"/council/decision?id={int(bild_lead['id'])}" if bild_lead else None,
        }

    # "Stand" is the latest thing that has happened. A template on the agenda
    # of a coming session carries that session's date — without the cut-off
    # the page said "Stand 21. Dezember" two days before the meeting.
    today = today_d.isoformat()
    stand = max((d for d in all_dates if d[:10] <= today), default=None)
    public_matter_ids = set(decs_by_mid) | set(open_entries)

    return {
        "grundlage": themenakten_grundlage.counts(store, dossier.key, _public_templates(teilthemen)),
        "key": dossier.key,
        "page_slug": dossier_page_slug(dossier),
        "title": dossier.title,
        "description": dossier.public_description or dossier.description,
        "stand": stand,
        "stand_label": ergebnisse.datum_lang(stand) if stand else None,
        "leitsatz": dossier.public_lead or None,
        "status_label": " · ".join(x for x in status_teile if x) or None,
        "stand_aktuell": status_teile[0] or next((ph["label"] for ph in phasen if ph["aktuell"]), None),
        "bilder": bilder,
        "titelbild": titelbild["nr"] if titelbild else None,
        "bildnachweis": bildnachweis,
        "lage": _place(store, dossier),
        "kurzfassung": list(dossier.public_summary),
        "abschnitte": [{"title": b.title, "text": _keep_units(b.text),
                        "kapitel": ({"key": b.chapter, "title": kapitel_titel[b.chapter]}
                                    if b.chapter in kapitel_titel else None)}
                       for b in dossier.public_blocks],
        "steckbrief": steckbrief,
        "kapitel": kapitel,
        "kapitel_stand_label": _kurz(dossier.chapters_checked) or None,
        "anstehend": anstehend,
        "phasen": phasen,
        "kennzahlen": kennzahlen,
        "debatte": debatte,
        "fraktionen": fraktionen,
        "zeitstrahl": zeitstrahl,
        # For the prompt context only; the response shape does not carry it.
        "meilensteine": meilensteine,
        "projekt_label": dossier.track_label,
        "verschiebungen": verschiebungen,
        "zaehler": {
            "grundakten": len(public_matter_ids),
            "beschluesse": len(all_decisions),
            "pressemitteilungen": len(press_rows),
            "wortbeitraege": len(speech_subtopic),
        },
        "teilthemen": teilthemen,
        "beispielfragen": list(dossier.beispielfragen),
        "beispielfragen_kurz": list(dossier.beispielfragen_kurz or dossier.beispielfragen),
        "frage_zu": dossier.frage_zu or None,
    }


def _public_templates(teilthemen: list[dict[str, Any]]) -> set[str]:
    """The template numbers that stand publicly on the page."""
    return {str(e["template_number"]) for t in teilthemen for e in t["eintraege"] if e.get("template_number")}


def party_lines(store: Any, scope: DossierScope) -> list[dict[str, Any]]:
    """Every line of every party and group on the topic (the reading
    register), for the page to unfold a party — the same public debates the
    page counts."""
    view = public_dossier_view(store, scope)
    return [{"key": g["key"], "zeilen": g["zeilen"]}
            for g in themenakten_grundlage.party_lines(store, scope.dossier.key, _public_templates(view["teilthemen"]))]


def grundlage_lists(store: Any, scope: DossierScope) -> dict[str, list[dict[str, Any]]]:
    """Every debate and every attachment the page was written from (the
    reading register, ``council/themenakten_grundlage.py``) — the same public
    entries the page counts at its foot."""
    view = public_dossier_view(store, scope)
    return themenakten_grundlage.lists(store, scope.dossier.key, _public_templates(view["teilthemen"]))


def milestone_lines(store: Any, scope: DossierScope) -> list[str]:
    """Formatted German milestone lines for page-context prompt blocks."""
    view = public_dossier_view(store, scope)
    out: list[str] = []
    for ms in view["meilensteine"]:
        kopf = ms["date_label"] or "ohne Datum"
        if ms["committee"]:
            kopf += f", {ms['committee']}"
        line = f"{kopf}: „{ms['title']}“"
        if ms["outcome_label"]:
            line += f" — {ms['outcome_label']}"
        if ms["decision_id"]:
            line += f" (Nr. {ms['decision_id']})"
        elif ms["template_number"]:
            line += f" (Vorlage {ms['template_number']})"
        out.append(line)
    return out


def page_lines(view: dict[str, Any]) -> list[str]:
    """What the topic page says, one statement per line with its source, for a
    question asked on the page. The answer saw only the milestones until
    22.12.2026: to the page's own suggested questions it "found nothing" about
    the number of flats that stands in the page's figures, and it said "ja"
    where the page says "offen"."""

    def woher(sources: list[dict[str, Any]], labels: dict[int, str] | None = None) -> str:
        names = []
        for q in sources:
            href = q.get("href") or ""
            nr = re.search(r"/council/decision\?id=(\d+)", href)
            page = q.get("seite") or (href.partition("#page=")[2] or None)
            name = f"Nr. {nr[1]}" if nr else (q.get("label") or (labels or {}).get(q.get("nr") or 0) or "")
            names.append(name + (f", S. {page}" if page and not nr and "Seite" not in name else ""))
        return f" ({'; '.join(dict.fromkeys(n for n in names if n))})" if any(names) else ""

    out = [f"Stand: {view['status_label']}"] if view.get("status_label") else []
    for ph in view["phasen"]:
        out.append(f"{'Erreicht' if ph['erreicht'] else 'Noch offen'}: {ph['label']}"
                   + "".join(f", {x}" for x in (ph["date_label"], ph["detail"]) if x))
    out += [f"{b['title']}: {b['text']}" for b in view["abschnitte"]]
    out += [f"{f['label']}: {f['value']}" + woher([f["quelle"]] if f.get("quelle") else [])
            for f in view["steckbrief"]]
    for k in view["kennzahlen"]:
        teile = "; ".join(f"{t['label']}: {t['value_label']}" for t in k["teile"])
        out.append(f"{k['value']} {k['unit']} {k['label']} ({teile})"
                   + (f" — {k['hinweis']}" if k.get("hinweis") else "") + woher(k["quellen"]))
    for v in view["verschiebungen"]:
        out.append(f"{v['title']}: " + "; ".join(f"{s['gesagt']}: {s['wert']}" for s in v["schritte"]))
    for kap in view["kapitel"]:
        labels = {q["nr"]: q["label"] for q in kap["quellen"]}
        for teil in kap["teile"]:
            kopf = f"{kap['title']} / {teil['title']}" if teil["title"] else kap["title"]
            text = " ".join(st["text"] + woher(st["quellen"], labels) for st in teil["stuecke"])
            zeilen = "; ".join(f"{z['label']}: {z['value']}" for z in teil["zeilen"])
            out.append(f"{kopf}: " + " ".join(x for x in (text, zeilen) if x))
    return out


def screen_summary(store: Any, scope: DossierScope) -> dict[str, Any]:
    """Compact dossier summary attached to ``screen['themenakte']`` for Lotti's
    page-context prompt block."""
    return {
        "key": scope.dossier.key,
        "title": scope.dossier.title,
        "description": scope.dossier.description,
        "meilensteine": milestone_lines(store, scope),
        "page_lines": page_lines(public_dossier_view(store, scope)),
        "checked": scope.dossier.chapters_checked,
        # What belongs to the topic, for the judgement whether a question asked
        # on the page means it at all (``qa.analyse_topic_question``).
        "teile": list(dict.fromkeys([ch.title for ch in scope.dossier.chapters]
                                    + [st.label for st in scope.dossier.subtopics])),
    }
