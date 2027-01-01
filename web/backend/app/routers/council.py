"""Ratsinformationssystem: browse and search sessions, agenda items, committees."""
from __future__ import annotations

import hmac
import json
import logging
import math
import re
import threading
import time
import unicodedata
from collections import Counter, defaultdict
from datetime import date, timedelta
from collections.abc import Callable
from typing import Annotated, Literal, cast

from fastapi import APIRouter, BackgroundTasks, Depends, HTTPException, Query, Request, Response, status
from fastapi.responses import FileResponse, JSONResponse, StreamingResponse
from pydantic import (AliasChoices, BaseModel, Field, field_validator)

from council.cities.model import display_title
from council.cities.store import CitiesStore
from pathlib import Path

from council import (
    answer_blocks, indexnow, item_documents, item_stations, live_agenda, page_images, report_table, ris, week_number,
)
from council import decision_groups
from council.decision_search import keywords_of_question, title_hits_first, with_umlauts
from council.store import CouncilStore
from council.store_outlook import without_known_stops
from council.topics import POLICY_FIELDS
from council.goals import GOALS
from council.example_questions import TOP_QUESTIONS
from council.impact import reader_reason
from council import gesellschaft_abschluss, holding_quarterly
from council import shareholding_handbook
from council.parties import faction_label, order_key
from council import budget_draft, budget_words
from council import expense_series as ausgabenreihe_mod
from council import indicators as kennzahlen_mod
from council import supplementary_approvals as nachbewilligungen_mod
from council import donations as spenden_mod
from council import dissent, follow_topic, spielplaetze, steuertabellen
from council import trade_tax_statistics as gewst
from council import assistant as lotti
from council import self_check
from council import qa_agent
from starlette.background import BackgroundTask
from council import akte_suche, beteiligungsbericht, qa
from council import rules_of_procedure
from council import session_highlight, session_report
from council import search_trail as trail
from council import ernte
from council import landing as landing_content
from kern import features, knowledge, person_lock, seitenaufrufe
from kern import roles as rollen
from council import committee_rules, importance
from council import live as live_mod
from council import sitzungspause as pause_mod
from council import vorlagen as vorlagen_mod
from council import places
from council import topic_page
from council.trends import Word, parse_word

from kern.store import Store
from kern.traffic import is_automated

from .. import deepresearch, response_cache
from ..config import get_settings
from ..antworten import (CommitteeProfile, PersonContacts, PersonGone, PersonStatementAnswer, SitemapPeople, DecisionFeed, FeedDecision, MemberDirectory, DirectoryPerson, DirectoryOfficial, ArchiveIndex, ArchiveSessions, LandingContent, PublicSearch, PublicSearchDecision, PublicSearchTopic, SearchTopicPage, DecisionStation, INDEXNOW_KEY_FILE, KeyFileResponse, AnalysisData, FactionOverview, PreviousMotions, PageQuestions, SessionItemDetail, ElectedCouncil, ElectedMember, Roster, RosterTopic, AssistantStarters, BudgetAmendmentLists, BudgetAuditReports,
                         BudgetBalanceSheet, BudgetComparison, BudgetDataState, BudgetDebt, BudgetLiquidity, BudgetLoans,
                         BudgetDispute, BudgetDocuments, BudgetExecution, BudgetGrants, GrantRow, GrantTotal, BudgetGrantsReceived, BudgetFederalComparison, BudgetDebtComparison, CityDebt, CityDebtYear, FederalCity, FederalGroup, FederalIndicator, FederalStats, FederalYear, GrantReceivedList, GrantReceivedRow, GrantReceivedTotal, GrantTemplate, BudgetSourceStats, Provenance,
                         BudgetNote, BudgetNotes, BudgetPrefaceFigures, PrefaceFigure, PrefacePlan, BudgetMeasure, BudgetMeasureReport, BudgetMeasures,
                         BudgetFixedAssets, BudgetGroup,
                         BudgetHoldings, BudgetInvestmentProgram, BudgetInvestments,
                         BudgetDraft, BudgetOverview, BudgetPath,
                         BudgetProducts, BudgetProductSearch, BudgetStaffPlan, Committees,
                         ConversationDetail, ConversationList, ConversationSetting,
                         ConversationsDeleted, CouncilMembers, CouncilRecess, CouncilWeekPreview,
                         DecisionDetail, DecisionList, DiscoveryOfTheDay, Districts, Entities,
                         ElsewhereItem, ElsewhereResponse, EntitiesMap, EntityDetail,
                         FeedbackAck,
                         Idea, IdeaBlockedCity, IdeaDataStatus, IdeaEvidence, IdeaFields,
                         IdeaFieldSummary,
                         IdeaLaggingCity, IdeaProtocol,
                         IdeaSibling, Movement, MovementCity, MovementDetail,
                         MovementDocument, MovementSimilar, MovementsResponse,
                         OldenburgVerdict, TimeAxis, TimelinePoint,
                         IdeaSearchResponse, IdeasResponse,
                         EventStreamResponse, Finances, GoalDetail,
                         Goals, JpegResponse,
                         NumberOfTheWeek, Ok,
                         PartyFilter, PartyOpinions, DebatesMore, PeopleDirectory, PersonDetail, PlaceCatalog,
                         PlaceDetail, PLANZEICHNUNG_JPEG, SEITENBILD_JPEG, THEMENBILD_JPEG, DocumentPages, PolicyFieldRecaps, PolicyFields,
                         PublicNumbers, QaExampleSession, QaExamples,
                         QaShare, QaShareToken, ResearchCurrent, ResearchSnapshot, ResearchStarted,
                         PreviewImage, ResearchStopped, SessionDetail, SessionList, SessionReport, SharePreview, SitemapIndex, SitemapTopics,
                         SitemapYearPages, Speeches,
                         SSE_ERKLAERUNG, SSE_FRAGE, SSE_PARTEIEN, SSE_RECHERCHE,
                         FollowStationPage, TemplateFollow, TemplateFollowed, TemplateFollows, TemplateUnfollowed, ThemenakteDetail,
                         ThemenakteGrundlageListen, ThemenakteStimmen, ThemenakteWortlaut, ThemenakteWortlaute,
                         ThisWeek, TodayBriefing, TopicPageCard, TopicPages, TrendData, TrendsOverview, TrendWord, TrendWordItems,
                         TrendWordStart)
from ..clients import client_kind
from ..election import answer_context as election_answer
from ..election import elected as elected_mod
from .. import committee_page, faction_overview, fehlersammler, person_gate, person_preview, roster_page, trends_page
from ..deps import (get_cities_store, get_council_store, get_store, kein_fremder_aufruf,
                    optional_user, require_active)
from ..ratelimit import (
    person_contact_limiter,
    public_search_limiter,
    page_image_limiter,
    assistant_event_limiter,
    cities_feedback_limiter,
    assistant_limiter,
    partei_meinungen_limiter,
    debatten_limiter,
    trend_word_guest_limiter,
    trend_word_limiter,
    qa_feedback_limiter,
    page_questions_limiter,
    qa_limiter,
    qa_share_limiter,
    qa_share_report_limiter,
)

router = APIRouter(prefix="/api/council", tags=["council"])

#: So viele fremde Vorlagen zeigt „In anderen Städten" höchstens. Mehr als
#: eine Handvoll liest niemand, und die Nähe fällt danach spürbar ab.
ELSEWHERE_LIMIT = 6

#: Unter dieser Nähe wird nichts mehr gezeigt. Die Zahl ist nicht geraten: Der
#: Median der Ähnlichkeit ZWEIER BELIEBIGER deutscher Verwaltungstexte liegt
#: bei 0,70 (`council/cities/index.py`). Ein Treffer darunter ist damit nicht
#: besser als Zufall — er sieht nur so aus, weil er auf einer Liste steht.
#:
#: Der Index schreibt seine Kanten weiterhin ab 0,55; die Schwelle hier gilt
#: nur fürs Anzeigen, damit eine spätere Auswertung den vollen Bestand behält.
#:
#: Gemessen am Bestand: Beim Klimakonzept (9286) stand sonst
#: „Verschwiegenheitspflicht kommunaler Aufsichtsräte" bei 0,570 in der Liste,
#: und „Sozial gerechte Bodennutzung" (9253) bekam sechs Münsteraner Vorlagen
#: zwischen 0,63 und 0,66, von denen keine mit der Sache zu tun hat. Der Preis
#: ist ein gelegentlich verlorener guter Treffer knapp darunter — ein leerer
#: Block ist ehrlicher als ein voller aus Zufallstreffern.
ELSEWHERE_MIN_SCORE = 0.70

#: Ist der Oldenburger Beschluss selbst ortsgebunden (`transfer=local`: eine
#: Straße, eine Schule, ein Bebauungsplan), gilt eine höhere Schwelle, und
#: es zählen nur Anträge und Vorlagen. Die Nähe misst dort fast nur die
#: Gattung — „Widmung der Straße Im Technologiepark" fand „Land & Lions:
#: Park- und Verkehrskonzept" (eine Antwort, 0,80), die Grundschule Wechloy
#: „Schulwechsel zum Schuljahr 24/25" (0,71). Gute Treffer ortsgebundener
#: Beschlüsse liegen darüber („Parksituation Wittingsbrok" → „Parksituation in
#: der Händelstraße", Antrag, 0,84). Gemessen im Review zu 3.0.0.
ELSEWHERE_LOKAL_MIN_SCORE = 0.80
ELSEWHERE_LOKAL_ARTEN = ("motion", "proposal", "amendment")

#: Formale Oldenburger Beschlüsse bekommen gar keinen Block: Widmungen und
#: Einziehungen von Straßen, über- und außerplanmäßige Bewilligungen,
#: Aufwandsspaltungen, Entgelte, die Pflasterung eines Platzes, Bebauungs-
#: und Flächennutzungspläne samt Veränderungssperren, Jahresabschlüsse. Ihr
#: Text ist Verwaltungsformel, und die Formel findet Formeln — „überplanmäßige
#: Bewilligung" fand die Deckelungsquote in Magdeburg und den Bürgerhaushalt
#: in Potsdam, die Pflasterung am Rathausmarkt die Entgeltordnung eines
#: Gemeindehofs, jede Änderung eines Oldenburger Bebauungsplans einen
#: Hannoverschen für eine andere Straße (0,82 bis 0,88). Was dort anderswo
#: „dieselbe Sache" wäre, gibt es nicht.
ELSEWHERE_FORMAL = re.compile(
    r"\b(?:Widmung|Entwidmung|Einziehung|Teileinziehung|[üÜ]berplanm[äa](?:ß|ss)ig"
    r"|[aA]u(?:ß|ss)erplanm[äa](?:ß|ss)ig|Aufwandsspaltung|Pflasterung|Entgelt"
    r"|Bebauungspl[aä]n|Fl[äa]chennutzungspl[aä]n|Ver[äa]nderungssperre|Jahresabschl[uü]ss)",
    re.IGNORECASE)

#: Vorgabe der Ideen-Seite: was Oldenburg fehlt oder halb hat. „Vorhanden“ ist
#: über den Filter erreichbar — es gehört zur Antwort, nur nicht in die erste
#: Ansicht.
IDEEN_STATUS_VORGABE = ("missing", "partial")
IDEEN_PRO_SEITE = 30

#: Ab wie vielen ANDEREN Städten eine Idee eine Bewegung ist (Tims
#: Entscheidung vom 22.09.2026, Plan §7 Frage 1). Die Tafel oben zeigt die
#: großen ab fünf; das entscheidet die Oberfläche, nicht der Endpunkt.
BEWEGUNG_AB_STAEDTEN = 2
BEWEGUNGEN_PRO_SEITE = 30
BEWEGUNGEN_HOECHSTENS = 50

#: Das Modell, unter dem die Nachbarschaften liegen. `council.cities.index`
#: lädt numpy erst in den Funktionen, der Import hier ist also leicht — und
#: die Suche braucht den Namen, um die richtigen Kanten zu finden.
from council.cities.index import EMBED_MODEL as EMBED_MODEL_FUER_SUCHE  # noqa: E402

#: Der Haushalts-Bereich (die Routen unter ``/budget…``) ist seit 12/2026
#: öffentlich, auch ohne Konto — wie Beschlüsse und Sitzungen (Tims
#: Entscheidung 04.12.2026). Bis dahin hing er am Recht ``budget``. Wer dort
#: eine neue Route anlegt, liefert nur, was für alle gleich ist; der Wächter
#: ``tests/test_endpunkt_schutz.py`` verlangt sie in seiner Liste.

_log = logging.getLogger(__name__)

BASE_URL = ris.BASE  # die Adresse steht in council/ris.py


def _ratsinfo_url(ksinr: int) -> str:
    return ris.session_url(ksinr)


def _vorlage_url(kvonr: int) -> str:
    return ris.template_url(kvonr)


@router.get("/committees")
def committees(_user: dict = Depends(require_active), store: CouncilStore = Depends(get_council_store)) -> Committees:
    """Gremienliste — plus ``details`` für die Ausschuss-Abos.

    ``committees`` bleibt die reine Namensliste: Themen-Seite und
    Einrichtungs-Assistent lesen sie als String-Liste, ein Umbau auf Objekte
    bräche beide. Die Zusatzangaben stehen deshalb daneben in ``details``, in
    derselben Reihenfolge.

    Genau zwei zusätzliche Abfragen für die ganze Liste (nicht eine je
    Gremium) — die Seite lädt das bei jedem Aufruf.
    """
    names = store.get_all_committee_names()
    naechste = store.naechste_sitzung_je_gremium()
    seit_jahresbeginn = date(date.today().year, 1, 1).isoformat()
    beschluesse = store.beschlusszahl_je_gremium(seit_jahresbeginn)
    # Zwölf Monate zurück, nicht seit Jahresbeginn: Im Januar wäre die Zahl
    # sonst null und die Auskunft „kostet dich nichts" schlicht falsch.
    vor_zwoelf = (date.today() - timedelta(days=365)).isoformat()
    sitzungen = store.sitzungszahl_je_gremium(vor_zwoelf)
    details = [
        {
            "name": name,
            "next_date": naechste.get(name, {}).get("session_date"),
            "next_time": naechste.get(name, {}).get("session_time"),
            "decisions_year": beschluesse.get(name, 0),
            "sessions_year": sitzungen.get(name, 0),
            "subscribable": committee_rules.subscribable(name),
        }
        for name in names
    ]
    return {"committees": names, "details": details}


@router.get("/fields")
def fields(_user: dict = Depends(require_active), store: CouncilStore = Depends(get_council_store)) -> PolicyFields:
    """Policy fields that have at least one classified decision, with label + count."""
    counts = {r["field"]: r["count"] for r in store.policy_field_stats()}
    out = [
        {"key": key, "label": POLICY_FIELDS[key][0], "count": counts[key]}
        for key in POLICY_FIELDS if counts.get(key)
    ]
    out.sort(key=lambda f: f["count"], reverse=True)
    return {"fields": out}


@router.get("/parties")
def parties(
    _user: dict = Depends(require_active),
    store: CouncilStore = Depends(get_council_store),
) -> PartyFilter:
    """Kanonische Antragsteller-Parteien für den Beschlussfilter.

    Die Werte kommen aus derselben normalisierten Auswertung wie der
    Parteienvergleich. So filtern Web und native App mit exakt den Labels, die
    ``decision_ids_for_party`` versteht, statt Schreibvarianten zu erfinden.
    """
    stats = _party_analysis(store)["success_rates"]
    return {
        "parties": [
            {"key": row["party"], "label": row["party"], "count": row["motions"]}
            for row in sorted(stats, key=lambda row: order_key(row["party"]))
        ]
    }


@router.get("/districts", response_model=Districts)
def districts(
    _user: dict = Depends(require_active),
    store: CouncilStore = Depends(get_council_store),
) -> Response:
    """Belegte Ratslotse-Ortsbereiche für den Beschlussfilter."""
    # Für alle Konten gleich und nur vom Bestand abhängig — deshalb einmal je
    # Datenstand gerechnet und vorserialisiert (app/response_cache.py). Die Seite
    # lädt das beim Öffnen der Suche sofort mit; ungepuffert war es ihre letzte Anfrage.
    return response_cache.cached_json("council.districts", [store], Districts,
                                      lambda: _districts(store))


def _districts(store: CouncilStore) -> Districts:
    rows = []
    for row in store.decision_location_place_stats():
        place = store.resolve_place(row["place_id"])
        if not place:
            continue
        rows.append({
            **row,
            "name": place.name,
            "place_id": place.id,
            "kind": place.kind,
            "kind_label": places.kind_label(place.kind),
            "aliases": list(place.aliases),
            "parent_ids": list(place.parent_ids),
            "description": place.description,
        })
    catalog = store.public_place_catalog()
    return {
        "catalog": {key: catalog[key] for key in (
            "schema_version", "id", "label", "singular", "plural",
            "definition", "kinds", "sources",
        )},
        "districts": rows,
    }


@router.get("/places")
def place_catalog(_user: dict = Depends(require_active),
                  store: CouncilStore = Depends(get_council_store)) -> PlaceCatalog:
    """Gemeinsamer Ortskatalog für Suche, Karten, Quiz und KI-Funktionen."""
    return store.public_place_catalog()


@router.get("/place/{place_id}")
def place_detail(
    place_id: str,
    store: CouncilStore = Depends(get_council_store),
) -> PlaceDetail:
    """Öffentliches Ortsprofil aus Katalogstammdaten und belegten Beschlüssen."""
    place = store.resolve_place(place_id)
    if not place:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "Ort nicht gefunden.")
    total = store.count_decisions(district=place.id)
    decisions = store.search_decisions(district=place.id, limit=50)
    matches = store.location_matches_for_decisions(
        [row["id"] for row in decisions], district=place.id)
    for row in decisions:
        row["location_matches"] = matches.get(row["id"], [])
    children = [store.public_place(child) for child in store.all_places()
                if place.id in child.parent_ids]
    return {
        "place": store.public_place(place),
        "children": children,
        "decision_count": total,
        "decisions": decisions,
    }


def _stamp_live_windows(rows: list[dict], store: CouncilStore) -> list[dict]:
    """Setzt ``live_until`` auf allen Zeilen von HEUTE (``council.live``).

    Nur heutige Sitzungen können laufen, also rechnet das auch nur für heute.
    Die Entscheidung selbst trifft der Client, weil nur er die Uhr der
    Nutzerin kennt — hier steht, WANN das Fenster zugeht, nicht ob es gerade
    offen ist. ``None`` bleibt es nur bei Terminen ohne Uhrzeit.
    """
    today = date.today().isoformat()
    heutige = [r for r in rows if str(r.get("session_date") or "")[:10] == today]
    if not heutige:
        return rows
    windows = store.live_windows(today)
    for r in heutige:
        start = r.get("session_time") or ""
        r["live_until"] = live_mod.window_end(r.get("committee"), start, windows.get(start))
    # Der Live-Stand aus der Übertragung (council/livetracker.py) — nur die
    # Ratssitzung hat einen, und nur solange der Mitschnitt-Job ihn schreibt.
    states = store.live_states([r["ksinr"] for r in heutige if r.get("ksinr")])
    for r in heutige:
        if r.get("ksinr") in states:
            r["live_state"] = states[r["ksinr"]]
    return rows


@router.get("/sessions")
def sessions(
    q: str = "",
    committee: str = "",
    date_from: str = "",
    date_to: str = "",
    scope: str = Query("all", pattern="^(all|upcoming|recent)$"),
    limit: int = Query(50, ge=1, le=200),
    offset: int = Query(0, ge=0),
    user: dict = Depends(require_active),
    store: CouncilStore = Depends(get_council_store),
    ratslotse: Store = Depends(get_store),
) -> SessionList:
    # `total` ist die GESAMTZAHL der passenden Sitzungen, `count` nur die dieser
    # Seite. Vorher gab es nur count — die Liste endete deshalb still bei der
    # Obergrenze, ohne dass irgendwo stand, dass es weitergeht (der Bestand
    # reicht bis 2018 zurück).
    if scope == "upcoming":
        rows = store.upcoming_sessions(limit=limit, offset=offset)
        total = store.count_upcoming_sessions()
    elif scope == "recent":
        rows = store.recent_sessions(limit=limit, offset=offset)
        total = store.count_recent_sessions()
    else:
        rows = store.search_sessions(q, committee, date_from, date_to, limit=limit, offset=offset)
        total = store.count_sessions(q, committee, date_from, date_to)

    # RL-902: „n TOPs zu deinen Themen" — Treffer der Tagesordnungs-
    # Klassifikation für die eingeloggte Nutzer*in (eine Batch-Abfrage).
    ksinrs = [r["ksinr"] for r in rows if r.get("ksinr")]
    mine = ratslotse.agenda_matches_for_owner(user["id"], ksinrs)
    # Die wichtigsten Punkte je Sitzung, mit derselben Bewertung wie „Diese
    # Woche im Rat" — damit die Liste nicht nur „13 TOPs" sagt, sondern was
    # davon zählt. Fehlt an Sitzungen ohne Punkt über der Schwelle.
    highlights = store.sitzungs_highlights(ksinrs, meine=mine)
    for r in rows:
        matches = mine.get(r.get("ksinr") or 0)
        if matches:
            r["my_topic_items"] = matches
        punkte = highlights.get(r.get("ksinr") or 0)
        if punkte:
            r["highlights"] = punkte

    return {"count": len(rows), "total": total, "sessions": _stamp_live_windows(rows, store)}


@router.get("/session-break")
def sitzungspause(
    _user: dict = Depends(require_active),
    store: CouncilStore = Depends(get_council_store),
) -> CouncilRecess:
    """Läuft gerade eine Sitzungspause (Schulferien / Wahl-Übergang)?

    Der Rat pausiert laut Stadt in den Schulferien; die Übersicht zeigt dann
    ein Banner, damit sich niemand über ausbleibende neue Sitzungen wundert.
    """
    upcoming = store.upcoming_sessions(limit=1)
    next_date: date | None = None
    if upcoming:
        try:
            next_date = date.fromisoformat(str(upcoming[0]["session_date"])[:10])
        except ValueError:
            next_date = None
    return pause_mod.sitzungspause(date.today(), next_date)


# 15-Minuten-Cache für die öffentliche Heute-Leiste (RL-901) — ein Dict statt
# Infrastruktur: der Endpoint ist public und würde sonst je Landing-Aufruf
# Agenda-Zeilen lesen.
_HEUTE_CACHE: dict = {"at": 0.0, "data": None}


@router.get("/heute")
def heute(store: CouncilStore = Depends(get_council_store)) -> TodayBriefing:
    """RL-901: „Heute im Rat" für die Landing — public (wie public-stats).
    Drei Zustände: Sitzung heute (``sessions``: alle des Tages, je mit 2
    Top-TOPs, Restzähler und ``live_until``) · nächste Sitzung ·
    Sitzungspause. Cache 15 min — die Uhr liest der Client selbst."""
    import time
    now = time.time()
    if _HEUTE_CACHE["data"] is not None and now - _HEUTE_CACHE["at"] < 900:
        return _HEUTE_CACHE["data"]

    today = date.today().isoformat()
    upcoming = store.upcoming_sessions(limit=10)
    sessions_today = [s for s in upcoming if str(s["session_date"])[:10] == today]
    if sessions_today:
        windows = store.live_windows(today)

        def eintrag(s: dict) -> dict:
            # Terminierte Sitzungen (aus dem Kalender) haben noch keinen ksinr.
            items = [i for i in store.agenda_items(s["ksinr"]) if i.get("is_public")] if s.get("ksinr") else []
            zeit = s.get("session_time") or ""
            return {
                "committee": s["committee"],
                "session_time": zeit,
                "live_until": live_mod.window_end(s["committee"], zeit, windows.get(zeit)),
                "tops": [str(i.get("title") or "")[:90] for i in items[:2]],
                "remaining": max(len(items) - 2, 0),
            }

        # An Ratstagen sind es drei nacheinander (Ausschuss für Allgemeine
        # Angelegenheiten → Verwaltungsausschuss → Rat). Die Leiste schaltet
        # clientseitig auf die, die gerade läuft — deshalb kommt der ganze Tag
        # mit. Die Felder oben bleiben bei der ersten Sitzung, damit ältere
        # App-Installationen weiterlesen wie bisher.
        eintraege = [eintrag(s) for s in sessions_today]
        data = {
            "state": "heute",
            **eintraege[0],
            "n_sessions_today": len(sessions_today),
            "sessions": eintraege,
        }
    elif upcoming:
        s = upcoming[0]
        data = {
            "state": "naechste",
            "committee": s["committee"],
            "session_date": s["session_date"],
            "session_time": s.get("session_time") or "",
        }
    else:
        p = pause_mod.sitzungspause(date.today(), None)
        data = {"state": "pause", "label": p["label"], "until": p["until"]}

    _HEUTE_CACHE.update(at=now, data=data)
    return data


@router.get("/diese-woche")
def diese_woche(
    _user: dict = Depends(require_active),
    store: CouncilStore = Depends(get_council_store),
) -> ThisWeek:
    """RL-U15 (13a-A): interessantester Beschluss der letzten 7 Tage — die
    „Diese Woche im Rat"-Karte, wenn es keine persönlichen Treffer gibt.
    Der interest_reason-Satz ist die „Warum spannend"-Zeile."""
    d = store.most_interesting_recent(days_back=7)
    if not d:
        return {"found": False}
    return {
        "found": True,
        "decision_id": d["id"],
        "title": d["title"],
        "outcome": d["outcome"],
        "committee": d["committee"],
        "session_date": d["session_date"],
        "interest_reason": d.get("interest_reason") or "",
    }


@router.get("/week-preview")
def wochenvorschau(
    user: dict = Depends(require_active),
    store: CouncilStore = Depends(get_council_store),
    ratslotse: Store = Depends(get_store),
) -> CouncilWeekPreview:
    """„Die Woche im Rat" (Design 14, davor 11d/12) — als VORSCHAU auf die
    kommenden Sitzungen, nicht als Rückblick auf Beschlüsse.

    Der Entwurf führt beide Blickrichtungen (Punkt 1 kündigt an, Punkt 4 blickt
    zurück); tragfähig ist nur die vordere: Beschlüsse erreichen uns erst mit
    dem Protokoll, im Median 119 Tage nach der Sitzung. Tagesordnungen liegen
    dagegen vor dem Termin vor.

    Seit Design 14 trägt die Antwort **jede** Sitzung der Woche und dazu die
    relevanten Punkte je Sitzung — die Karte ersetzt damit auch „Nächste
    Sitzungen". Die Themen-Treffer liegen in der anderen Datenbank (Konten und
    Themen), deshalb werden sie hier geholt und hineingereicht.
    """
    vorschau_ksinrs = [s["ksinr"] for s in store.sitzungen_im_fenster()]
    meine = ratslotse.agenda_matches_for_owner(user["id"], vorschau_ksinrs)
    return store.wochenvorschau(meine=meine)


@router.get("/daily-find")
def fundstueck(
    _user: dict = Depends(require_active),
    store: CouncilStore = Depends(get_council_store),
) -> DiscoveryOfTheDay:
    """RL-U11: Fundstück des Tages — kuratierter Archiv-Fund für die Übersicht
    (Pipeline: scripts/rate_interest.py + scripts/generate_fundstuecke.py).
    {"found": false} statt 404: ohne Karte des Tages lässt das Frontend die
    Kachel schlicht weg."""
    f = store.get_fundstueck(date.today().isoformat())
    if not f:
        return {"found": False}
    return {
        "found": True,
        "kicker": f["kicker"],
        "story": f["story"],
        "decision_id": f["decision_id"],
        "title": f["title"],
        "outcome": f["outcome"],
        "vote": f["vote"],
        "committee": f["committee"],
        "session_date": f["session_date"],
    }


#: How long after the session "Heute" shows its evening report (Tim,
#: 21.12.2026: "für 5 Tage oder so dort stehen lassen und dann nicht mehr
#: anzeigen"). The next thing a reader gets is the minutes, weeks later.
REPORT_DAYS = 5


@router.get("/session-report")
def sitzungsbericht(
    _user: dict = Depends(require_active),
    store: CouncilStore = Depends(get_council_store),
) -> SessionReport:
    """The evening report of the latest council session for "Heute"
    (``council/session_highlight.py`` writes it after the live recording,
    flag ``sitzungsbericht``) — while the session is at most ``REPORT_DAYS``
    days old. The layout is the mail's (``session_report.layout``): the short
    version in ``chosen``, every other entry in ``more``, what was taken off
    the agenda in ``off``. ``first`` marks the very first report there is —
    the card then says "Neu" and what it is. ``{"found": false}`` without
    one: the card is simply left out."""
    if not features.an("sitzungsbericht"):
        return {"found": False}
    report = store.latest_session_report((date.today() - timedelta(days=REPORT_DAYS)).isoformat())
    if not report:
        return {"found": False}
    ksinr = int(report["ksinr"])
    view = session_report.layout(report, store.agenda_items(ksinr), store.get_video_results(ksinr),
                                 store.live_agenda_changes(ksinr))
    if len(view["chosen"]) < session_highlight.MIN_POINTS:
        return {"found": False}

    def entry(e: dict) -> dict:
        out = {"item_number": e["item_number"], "label": e["label"],
               "parts": session_report.party_parts(e["text"])}
        if e.get("result"):
            out["result"] = e["result"]
        return out

    off = [{"item_number": o["item_number"], "title": o["title"], "result": r}
           for o in view["off"] for r in live_agenda.als_videoergebnisse([o["change"]], [])]
    return {"found": True, "ksinr": ksinr, "committee": report["committee"],
            "session_date": report["session_date"], "first": bool(report["first"]),
            "headline": view["headline"],
            "chosen": [entry(e) for e in view["chosen"]], "more": [entry(e) for e in view["more"]],
            "off": off}


#: Kürzel, hinter denen ein Punkt keinen Satz beendet („9,5 Mio. Euro“).
_KUERZEL_RE = re.compile(r"(?:\b(?:Mio|Mrd|Tsd|Nr|Abs|bzw|ca|Dr|St|vgl|ggf|inkl|zzgl|Std|Min)|\d|\b[a-zA-Z]\.[a-zA-Z])$")


def _erster_satz(text: str | None) -> str | None:
    """Erster Satz der Kurzfassung für die Zahl der Woche — ``None`` ohne
    Kurzfassung. Ein Punkt hinter „Mio“, einer Ziffer oder „z.B“ beendet
    keinen Satz (``kern.knowledge.erster_satz`` schnitte bei „9,5 Mio.“)."""
    sauber = " ".join((text or "").split())
    if not sauber:
        return None
    for m in re.finditer(r"[.!?](?=\s+[A-ZÄÖÜ„])", sauber):
        if m.group() == "." and _KUERZEL_RE.search(sauber[:m.start()]):
            continue
        return sauber[:m.end()]
    return sauber


@router.get("/zahl-der-woche")
def zahl_der_woche(
    _user: dict = Depends(require_active),
    store: CouncilStore = Depends(get_council_store),
) -> NumberOfTheWeek:
    """RL-905: Die Karte, die der Lauf ``zahl_der_woche`` zuletzt gewählt und
    in Alltagssprache geschrieben hat (``council/week_number.py``) — wenn sie
    höchstens sechs Tage alt ist. Sonst rechnet „Heute“ selbst: größter
    Beschluss-Betrag der letzten 7 Tage (Fallback 30) mit dem ersten Satz der
    Kurzfassung, ganz ohne Betrag die Zahl der Beschlüsse.

    Tim, 25.11.2026: „59.000 € — beschlossen für: Überplanmäßige Bewilligung
    … Teilhaushalt 02, Budget 10“ sage niemandem etwas — und es soll ein
    System sein, das die Zahlen regelmäßig mit einfachen Texten erzeugt."""
    from datetime import timedelta
    today = date.today()
    gewaehlt = store.latest_week_number((today - timedelta(days=6)).isoformat())
    # Eine Karte aus dem Haushaltsentwurf nur mit dessen Schalter.
    if gewaehlt and (gewaehlt["payload"].get("kind") != "budget_draft"
                     or features.an("haushaltsentwurf-befunde")):
        return gewaehlt["payload"]
    for days in (7, 30):
        top = store.top_amount_since((today - timedelta(days=days)).isoformat())
        if top:
            return {"kind": "amount", "amount_eur": top["amount_eur"],
                    "decision_id": top["id"], "title": top["title"],
                    "sentence": _erster_satz(top.get("simple_summary")),
                    "session_date": top["session_date"], "window_days": days}
    # Ohne Betrag die Zahl der Beschlüsse — im kleinsten Fenster, in dem es
    # überhaupt welche gibt, mit dem Stand der Protokolle im Satz. `date_from`
    # geht mit: Der Link „Diese N ansehen“ filtert die Liste ab genau diesem
    # Tag. Rechnete das Frontend ihn selbst (in UTC), lag er um Mitternacht
    # einen Tag neben dem gezählten Fenster.
    if card := week_number.count_card(store, today):
        return cast("NumberOfTheWeek", card)     # built in council/, which does not know the contract types
    return {"kind": "count", "count": 0, "window_days": 90,
            "date_from": (today - timedelta(days=90)).isoformat(), "sentence": None}


@router.get("/budget/products")
def haushalt_produkte(
    year: int | None = None,
    sub_budget: int | None = None,
    q: str | None = None,
    office: str | None = None,
    controllability: str | None = None,
    number: str | None = None,
    everyday: bool = False,
    adopted: bool = False,
    store: CouncilStore = Depends(get_council_store),
) -> BudgetProducts:
    """Produktebene eines Haushaltsjahres — was einzelne Aufgaben kosten,
    samt Steckbrief (Kurzbeschreibung, Rechtsgrundlage, Spielraum,
    Wirkungskreis, Zielgruppe) aus den Teilhaushalts-Plänen.

    Aus den Teilhaushalts-Plänen des Ratsinformationssystems. Die Abdeckung
    ist unvollständig (nicht jeder Teilhaushalt liegt für jedes Jahr als
    auslesbares Dokument vor); ``coverage_percent`` sagt, wie viel der
    geplanten Aufwendungen die gefundenen Produkte erklären — damit die
    Oberfläche das nicht als Vollbild ausgeben kann.

    ``q``/``office``/``controllability`` filtern **serverseitig**: Mit dem Steckbrief
    trägt jede der knapp 400 Zeilen mehrere hundert Zeichen Fließtext, die
    niemand im Browser sortieren muss. ``number`` holt zusätzlich ein einzelnes
    Produkt — die Steckbrief-Ansicht braucht es auch dann, wenn der gerade
    gesetzte Filter es aus der Liste nähme.

    ``facets`` liefert die Filterwerte mit Anzahl und dazu, wie viele
    Produkte überhaupt welches Steckbrief-Feld tragen: Die Seite weist die
    Lücke aus, statt sie zu verschweigen.

    Jedes Produkt trägt zusätzlich ``years`` — die Jahrgänge, in denen es im
    Bestand steht. Gegen ``all_years`` gehalten wird daraus das
    Abdeckungs-Badge der Trefferliste (H4-04): Ein Produkt, das erst ab 2021
    vorliegt, soll das sagen, statt wie eine durchgehende Reihe auszusehen.

    ``everyday=true`` searches ``q`` with everyday words
    (``council/budget_words.py``): „Standesamt“ finds „Personenstandswesen“,
    „Theater“ the grant for the state theatre. Each product then says in
    ``evidence`` where the word was found, and ``search`` names the plan's own
    words, the municipal company responsible („Schwimmbad“) and grants whose
    task is not in the list. ``earlier_description`` is the text of an older
    plan where the shown one has none.

    Ohne ``year`` gilt das jüngste Jahr mit Produktebene (``all_years[-1]``,
    dieselbe Liste wie ``product_years`` der Übersicht; 404, wenn es keines
    gibt). Seiten, die nur den jüngsten Stand zeigen, müssen so nicht erst die
    Jahresliste abwarten, bevor sie fragen dürfen.

    ``adopted`` nimmt stattdessen das jüngste Jahr, dessen Haushalt
    beschlossen ist: Der Entwurf für 2027 bringt seine Produkte schon mit,
    während die Seite eines Bereichs noch den Plan 2026 zeigt. Gibt es ein
    solches Jahr nicht, bleibt es beim jüngsten."""
    if year is None:
        years = store.produkte_jahre()
        if not years:
            raise HTTPException(status.HTTP_404_NOT_FOUND, "Keine Produktebene im Bestand.")
        newest_plan = max(store.haushalt_years(), default=None) if adopted else None
        closed = [y for y in years if newest_plan is not None and y <= newest_plan]
        year = (closed or years)[-1]
    by_word = bool(everyday and q and q.strip())
    produkte = store.get_produkte(year, sub_budget, suche=None if by_word else q, office=office,
                                  controllability=controllability)
    einzeln = store.product(year, number) if number else None
    abdeckung, earlier = store.produkt_abdeckung(), store.earlier_product_descriptions(year)
    for p in [*produkte, *([einzeln] if einzeln else [])]:
        p["years"] = abdeckung.get(p["product_no"], [])
        p["earlier_description"] = None if p["short_description"] else earlier.get(p["product_no"])
    search: BudgetProductSearch | None = None
    if by_word:
        produkte, meant = budget_words.search_tasks(produkte, store.get_zuschuesse(year), q or "")
        # A filter by office or room for manoeuvre is a question about tasks;
        # loose grants have neither.
        loose = [] if office or controllability or sub_budget else meant["other_grants"]
        areas, companies = store.sub_budget_names(year), store.company_names()
        search = {
            "plan_words": meant["plan_words"],
            "plan_words_sure": meant["plan_words_sure"],
            "companies": [{"key": c["key"], "name": companies[c["key"]], "amount": c["amount"]}
                          for c in meant["companies"] if c["key"] in companies],
            "grants": [{"description": g["description"], "amount": g["amount"],
                        "area": areas.get(g["sub_budget_no"])} for g in loose],
        }
    summe = sum(p["expenses"] or 0 for p in store.get_produkte(year))
    plan = next((z for z in store.get_haushalt(year) if z["is_total"]), None)
    quote = round(summe / plan["expenses"] * 100, 1) if plan and plan["expenses"] else None
    return {"year": year, "products": produkte, "coverage_percent": quote,
            "plan_expenses": plan["expenses"] if plan else None,
            "matches": len(produkte),
            "all_years": store.produkte_jahre(),
            "facets": store.produkt_facetten(year),
            "product": einzeln, "search": search}


@router.get("/budget/draft")
def haushalt_entwurf(
    store: CouncilStore = Depends(get_council_store),
) -> BudgetDraft:
    """Der Haushaltsentwurf als Jahr der Übersicht — solange es für sein
    Jahr noch keinen beschlossenen Plan gibt.

    Zwischen Einbringung (Herbst) und Genehmigung (Frühjahr) gibt es für das
    kommende Jahr nur den Entwurf der Verwaltung. Dieser Endpunkt liefert ihn
    in der Form, in der die Übersicht ein Planjahr zeichnet, und dazu die
    Auswertung gegen das Vorjahr:

    - ``rows``: Teilhaushalte und Summenzeile wie in ``/budget`` → ``years``.
      Die Summen stammen aus dem Gesamtergebnishaushalt, die Bereiche aus der
      Kontenebene der Teilhaushalte,
    - ``previous``: die Summen des **beschlossenen** Vorjahresplans,
    - ``areas``: je Teilhaushalt beide Jahre aus demselben Dokument (die
      Vorjahresspalte des Entwurfs ist der beschlossene Vorjahresplan),
    - ``bridge``: vom Ergebnis des Vorjahresplans zum Ergebnis des Entwurfs.
      ``change`` ist die Wirkung auf das Ergebnis; Start plus Schritte ergibt
      das Ende,
    - ``movers``: die Konten mit der größten Veränderung in Euro,
    - ``outlook``: das ordentliche Ergebnis über die Jahre. ``kind`` trennt
      abgerechnet, beschlossen, entworfen und Finanzplanung — **ohne diese
      Angabe darf keine der Zahlen angezeigt werden**,
    - ``upcoming``: die nächsten Sitzungen, auf deren Tagesordnung der Entwurf
      steht (höchstens drei),
    - ``security``: die Haushaltssicherung, wenn der Vorbericht sie nennt —
      sein wörtlicher Satz, seine Rechnung zur Rücklage und die Tabelle des
      Sicherungskonzepts. Alles aus den beiden Dokumenten gelesen und nur
      enthalten, wenn es aufgeht; ``reserve`` und ``concept`` können einzeln
      ``null`` sein,
    - ``investments``, ``staff``, ``fees``: was der Entwurf außerhalb des
      Ergebnishaushalts mitbringt; ``null``, wo es (noch) nicht vorliegt.

    Ohne offenen Entwurf ist ``year`` ``null`` und jede Liste leer. Alles hier
    ist der **Stand der Einbringung**: Was der Rat in den Beratungen ändert,
    steht erst im beschlossenen Plan."""
    return cast(BudgetDraft, budget_draft.overview(store))


@router.get("/budget/staff-plan")
def haushalt_stellenplan(
    budget_year: int | None = None,
    store: CouncilStore = Depends(get_council_store),
) -> BudgetStaffPlan:
    """Der Stellenplan: wie viele Stellen die Stadt vorhält und wie viele
    davon nicht besetzt sind.

    Die einzige Schicht des Haushalts-Bereichs, die nicht in Euro rechnet.
    Personal ist der größte Ausgabenblock; hier stehen die Menschen dahinter —
    und die Lücke zwischen geplanten und tatsächlich besetzten Stellen.

    - ``editions``: Haushaltsjahre mit eingelesenem Plan,
    - ``totals``: je Jahrgang und Teil die Gesamtzeile des Dokuments (Stellen
      im Haushaltsjahr, Stellen im Vorjahr, besetzt, nicht besetzt) samt
      Stichtag der Besetzung,
    - ``groups``: dieselben Zahlen je Laufbahn- bzw. Beschäftigtengruppe,
    - ``rows``: die Einzelposten — nur mit ``budget_year``, weil das rund 190
      Zeilen je Jahrgang sind,
    - ``missing``: welche ``(Jahrgang, Teil)`` **nicht** vorliegen, obwohl der
      Jahrgang eingelesen ist. Ohne diese Liste sähe ein Jahrgang mit nur
      einem Teil aus wie ein vollständiger,
    - ``herkunft``: je ``herkunft_id`` Dokument, Fundstelle, bestandene Probe
      samt Messwert und Stichtag. Teil A und Teil B eines Jahrgangs tragen
      **verschiedene** IDs: verschiedene Tabellen, verschiedene Proben.

    Zwei Dinge, die die Zahlen nicht hergeben und die eine Seite dazusagen
    muss: Der Plan zählt **Stellen**, keine Köpfe (Teilzeit steht als
    Bruchteil), und er zählt nur die **Kernverwaltung** — Klinikum, Bäder,
    Bus und Gebäudewirtschaft haben eigene Wirtschaftspläne.

    Und die Besetzungszahlen gehören zur **Vorjahresspalte**, nicht zum
    Haushaltsjahr: Geplant wird vorwärts, gezählt werden kann nur rückwärts.
    ``as_of_date`` sagt, auf welchen Tag sie sich beziehen."""
    summen = store.get_stellenplan(kind="total")
    gruppen = store.get_stellenplan(kind="group")
    zeilen = (store.get_stellenplan(kind="item", budget_year=budget_year)
              if budget_year is not None else [])
    jahrgaenge = sorted({z["budget_year"] for z in summen})

    # Was fehlt, und in welchem Jahrgang: Ein Jahrgang steht mit einem Teil in
    # der Tabelle, wenn der andere seine Probe nicht bestanden hat oder im
    # PDF unlesbar war (Stellenplan 2026, Teil B). Die Oberfläche muss das
    # zeigen können, statt die Lücke als Null darzustellen.
    from council import stellenplan as _sp

    da = store.stellenplan_einheiten()
    fehlend = [{"budget_year": j, "part": t, "name": _sp.TEIL_NAMEN[t]}
               for j in jahrgaenge for t in sorted(_sp.TEIL_SPALTEN)
               if (j, t) not in da]

    ids = sorted({z["herkunft_id"] for z in (*summen, *gruppen, *zeilen)
                  if z["herkunft_id"] is not None})
    return {
        "editions": jahrgaenge,
        "part_names": _sp.TEIL_NAMEN,
        "totals": summen,
        "groups": gruppen,
        "rows": zeilen,
        "missing": fehlend,
        "provenance": {str(h["id"]): h for h in store.get_herkunft(ids)},
    }


@router.get("/budget/execution")
def haushalt_vollzug(
    budget_year: int | None = None,
    store: CouncilStore = Depends(get_council_store),
) -> BudgetExecution:
    """Der Haushaltsvollzug: wie das laufende Jahr gegen seinen Plan läuft.

    Die Schicht zwischen Plan und Abschluss. Die Verwaltung berichtet dem
    Ausschuss für Finanzen und Beteiligungen vierteljährlich, was sie bis zum
    31. Dezember erwartet — je Teilhaushalt und für die ganze Stadt.

    - ``editions``: Haushaltsjahre mit mindestens einem gelesenen Bericht,
    - ``reporting_dates``: je Jahrgang die Stichtage und welche Haushalte an
      ihnen vorliegen. Wo ein Stichtag nur einen der beiden führt, steht das
      hier — sonst sähe ein halbes Quartal aus wie ein ganzes,
    - ``totals``: die Summenzeilen **aller** Jahrgänge. Das ist die
      Zeitreihe, die die Übersicht braucht, und sie ist klein genug, um immer
      mitzukommen,
    - ``rows``: die dreizehn Teilhaushalte — nur mit ``budget_year``, weil das
      über acht Jahrgänge rund 1.800 Zeilen wären,
    - ``provenance``: je ``herkunft_id`` Dokument, Fundstelle und bestandene
      Probe. Ergebnis- und Finanzhaushalt eines Stichtags tragen
      **verschiedene** IDs: dieselbe Datei, aber zwei Tabellen mit je eigener
      Rechenprobe.

    Zwei Dinge, die jede Anzeige mitführen muss:

    ``plan_basis`` sagt, was in der Ansatz-Spalte steht. Bis zum
    Haushaltsjahr 2020 rechnet sie die Ermächtigungsübertragungen aus dem
    Vorjahr mit ein, ab 2021 nicht mehr. Wer beide Jahrgänge nebeneinander
    zeigt, ohne das zu sagen, vergleicht zwei verschiedene Größen —
    ``plan_basis_note`` liefert den Satz dazu.

    Und ``forecast`` ist eine **Erwartung**, kein Ist. „Zum 30. Juni" ist der
    Tag, an dem die Ämter ihre Prognose für den 31. Dezember abgegeben haben,
    nicht ein Halbjahres-Ergebnis. Was am Jahresende wirklich herauskam, steht
    im Jahresabschluss (``…/budget?felder=income_statement``) — und der kommt
    zwei Jahre später."""
    from council import budget_execution as _be

    summen = store.get_haushaltsvollzug(totals_only=True)
    zeilen = (store.get_haushaltsvollzug(budget_year=budget_year)
              if budget_year is not None else [])
    stichtage = store.haushaltsvollzug_stichtage()
    for s in stichtage:
        s["budgets"] = sorted((s.get("budgets") or "").split(","))

    ids = sorted({z["herkunft_id"] for z in (*summen, *zeilen)
                  if z["herkunft_id"] is not None})
    return {
        "scope_note": _be.ABGRENZUNG,
        "plan_basis_note": _be.BASIS_ERKLAERT,
        "budget_names": _be.HAUSHALT_NAMEN,
        "kind_names": _be.ART_NAMEN,
        "editions": sorted({z["budget_year"] for z in summen}),
        "reporting_dates": stichtage,
        "totals": summen,
        "rows": zeilen,
        "provenance": {str(h["id"]): h for h in store.get_herkunft(ids)},
    }


@router.get("/budget/audit-reports")
def haushalt_pruefberichte(
    mark: str | None = Query(None, pattern="^(B|WB|H|K)$"),
    store: CouncilStore = Depends(get_council_store),
) -> BudgetAuditReports:
    """Prüfungsfeststellungen des Rechnungsprüfungsamts, alle Jahrgänge.

    Bewusst alles auf einmal statt je Jahr: Die Aussage dieses Bestands liegt
    nicht im einzelnen Jahrgang, sondern in der Wiederholung — eine
    „Wiederholte Beanstandung" ist erst dann etwas wert, wenn daneben steht,
    seit wann sie dort steht. Dafür braucht die Seite alle Jahre gleichzeitig.

    - ``findings``: eine Zeile je Randmarke, mit Textziffer, Seite und
      Deeplink auf das Quelldokument,
    - ``legend``: die Bedeutung der Marken, wie der Bericht sie selbst
      erklärt (jüngster Jahrgang, der die Marke noch führt),
    - ``without_report``: Jahre, für die ein Jahresabschluss ausgelesen ist, ein
      Schlussbericht aber nicht — die Lücke gehört sichtbar, nicht kaschiert.

    ``mark`` grenzt auf eine Randmarke ein. Gedacht für den Hinweis auf
    ``/haushalt/plan-ist``, der nur die Kette der wiederholten Beanstandungen
    braucht: Der volle Bestand ist eine Viertel-Megabyte Prosa und hat auf
    einer Seite nichts zu suchen, die ihn gar nicht anzeigt. ``years`` und
    ``legend`` bleiben dabei die des Gesamtbestands — sonst stünde in der
    Fußzeile eine Jahresliste, die vom Filter abhängt.
    """
    zeilen = store.get_pruefberichte()
    years = store.pruefbericht_jahre()
    legende: dict[str, dict] = {}
    for z in zeilen:  # aufsteigend sortiert — der letzte Eintrag gewinnt
        legende[z["mark"]] = {"name": z["mark_name"],
                               "explanation": z["mark_explanation"]}
    return {
        "years": years,
        "legend": legende,
        "findings": [z for z in zeilen if mark is None or z["mark"] == mark],
        "without_report": [j for j in store.ergebnisrechnung_jahre() if j not in years],
    }


@router.get("/budget/group")
def haushalt_konzern(
    store: CouncilStore = Depends(get_council_store),
) -> BudgetGroup:
    """Der Konzern Stadt Oldenburg — was der Kernhaushalt **nicht** zeigt.

    Alles auf einmal, weil die Aussage dieser Seite eine Differenz ist: Eine
    Konzernzahl allein sagt nichts, sie sagt erst etwas neben der
    Kernverwaltung im selben Jahr.

    - ``years``: Jahrgänge mit eingelesenem Gesamtabschluss,
    - ``consolidated``: je Jahrgang die Summen des Konzerns (Erträge,
      Aufwendungen, ordentliches Ergebnis, Gesamtjahresergebnis, Zins- und
      Personalaufwand) samt bestandener Rechenprobe und Fundstelle,
    - ``entity``: wer den Konzern ausmacht — je Jahrgang und Aufstellung eine
      Zeile pro Aufgabenträger, Beträge in **Euro** (der Bericht rundet sie
      auf Tausend, daher die glatten Endziffern),
    - ``items``: die vollständige Gesamtergebnisrechnung je Jahrgang,
    - ``cross_check``: dieselbe Kernverwaltungs-Zahl aus zwei unabhängigen
      Dokumenten — der Trägerzeile des Gesamtabschlusses und dem
      Jahresabschluss, den wir getrennt eingelesen haben,
    - ``herkunft``: je ``herkunft_id`` Dokument, Fundstelle, bestandene Probe
      samt Messwert und Stichtag. Die beiden Ebenen eines Jahrgangs tragen
      **verschiedene** IDs: Sie stehen in verschiedenen Abschnitten des
      Berichts und sind durch verschiedene Proben gedeckt.

    Der Gesamtabschluss ist **kein Haushalt**: Er wird rund zwei Jahre später
    aufgestellt, folgt handelsrechtlichen Regeln und ist mit den Planzahlen
    auf ``/haushalt`` nicht verrechenbar. Die Seite sagt das; die API liefert
    deshalb auch keine gemischten Summen, sondern beide Reihen getrennt."""
    posten = store.get_konzern_posten()
    entity = store.get_konzern_traeger()
    kern = store.kernverwaltung_ist()

    je_jahr: dict[int, dict] = {}
    for p in posten:
        eintrag = je_jahr.setdefault(
            p["year"], {"year": p["year"], "herkunft_id": p["herkunft_id"]})
        if p["role"]:
            eintrag[p["role"]] = p["amount"]

    # Gegenprobe: Trägerzeile „Stadt Oldenburg" (TEUR) gegen unseren
    # Jahresabschluss (Euro). Abgeglichen wird auf Tausend genau — feiner
    # kann es nicht sein, der Bericht rundet dort.
    gegenprobe = []
    for t in entity:
        if t["entity_key"] != "stadt":
            continue
        ist = (kern.get(t["year"]) or {}).get(t["kind"])
        if ist is None:
            continue
        gegenprobe.append({
            "year": t["year"], "kind": t["kind"],
            "consolidated": t["amount_keur"] * 1000.0, "annual_accounts": ist,
            "ok": abs(t["amount_keur"] - ist / 1000.0) <= 1.0,
        })

    ids = sorted({z["herkunft_id"] for z in (*posten, *entity)
                  if z["herkunft_id"] is not None})
    return {
        "years": store.konzern_jahre(),
        "consolidated": [je_jahr[j] for j in sorted(je_jahr)],
        "entity": [{**t, "amount": t["amount_keur"] * 1000.0,
                     "prior_year": (t["prior_year_keur"] * 1000.0
                                 if t["prior_year_keur"] is not None else None)}
                    for t in entity],
        "items": posten,
        "cross_check": gegenprobe,
        "provenance": {str(h["id"]): h for h in store.get_herkunft(ids)},
    }


def _lexikon_zuordnung(store: CouncilStore,
                       personen: list[dict]) -> dict[str, dict]:
    """Namen aus dem Beteiligungsbericht → Personen-Seite und Partei.

    Die Zuordnung gehört **hierher** und nicht in die Datenbank: Das Lexikon
    entsteht aus Verzeichnis und Anwesenheitslisten und ändert sich mit jedem
    Protokoll. Als Fremdschlüssel eingefroren, zeigte ein Steckbrief von 2022
    nächstes Jahr auf eine Person, die inzwischen anders geführt wird — der
    Beteiligungsbericht wird aber nur alle paar Wochen neu eingelesen.

    **Eindeutig oder gar nicht.** Zugeordnet wird über Vor- UND Nachnamen, und
    nur, wenn genau ein Lexikon-Eintrag passt. Der Bäderbetrieb führt 2024
    „Dr. Sebastian Rohe" und „Dr. Georg Rohe" nebeneinander; wer auf den
    Nachnamen zuordnet, hängt einem der beiden die Personen-Seite des anderen
    an. Ein fehlender Link ist ein fehlender Link; ein falscher ist eine
    Falschaussage über einen Menschen.

    Namen **ohne** Vornamen bekommen deshalb nie einen Treffer — und die rund
    30 Prozent, die leer ausgehen, sind zum großen Teil gar keine
    Ratspersonen: Aufsichtsräte entsenden auch Banken, Hochschulen und
    Mitgesellschafter, und die TGO Besitz benennt statt Personen ihre
    Entsendungsrechte („Vertreter/in der Landessparkasse").

    **Verlinkt wird nur, wer eine Seite hat** — und das sind allein die
    Ratsmitglieder (``art == "council"``). Das Lexikon führt daneben
    Verwaltungsleute und, seit Tims Auftrag vom 17.08., die Aufsichtsorgane
    selbst; ``/council/person/{slug}`` kennt beide nicht und antwortet mit
    404. Bis hierher zeigte der Steckbrief sechs solcher Links ins Leere,
    darunter den des Oberbürgermeisters — er sitzt qua Amt in fast jedem
    Aufsichtsrat, taucht in den Anwesenheitslisten aber als Verwaltung auf
    und hat deshalb kein Mandats-Profil. Ein toter Link ist schlimmer als
    kein Link.

    Die Funktion aus dem Bericht kommt mit, weil sie die Tippfehler-Heilung
    trägt (:meth:`CouncilStore.tippfehler_ratsmitglied`): Wo der Bericht
    „Ratsmitglied" behauptet und sich nur um einen Buchstaben vertippt hat,
    findet die Person ihre Seite trotzdem."""
    def ganz(anzeige: str) -> tuple[str, ...]:
        """Alle Namensteile gefaltet — für den Stichentscheid unten."""
        return tuple(sorted(CouncilStore._falte_namen(t)
                            for t in anzeige.replace(".", " ").split()
                            if t.lower().rstrip(".") not in CouncilStore._HONORIFICS))

    nach_paar: dict[tuple[str, str], list[dict]] = {}
    for e in _personen_lexikon(store):
        # Blocker tragen keinen Namen, nur einen Nachnamen — sie sind für die
        # Badge-Logik da (Gäste dürfen keinen Treffer erzeugen) und haben hier
        # nichts zu suchen: Ohne Vornamen können sie ohnehin nicht passen.
        if e.get("art") == "blocker" or not e.get("vorname"):
            continue
        nach_paar.setdefault((e["vorname"], e["nachname"]), []).append(e)

    # Je Name die häufigste Funktion des Berichts — Eingang der Heilung unten.
    funktionen: dict[str, Counter] = defaultdict(Counter)
    for p in personen:
        if p.get("position"):
            funktionen[p["name"]][p["position"]] += 1

    aus: dict[str, dict] = {}
    for name in {p["name"] for p in personen}:
        vor, nach = CouncilStore.namensteile(name)
        treffer = nach_paar.get((vor, nach), []) if vor and nach else []
        if len(treffer) > 1:
            # Gleicher Vor- und Nachname, zwei Einträge. Wo dieselbe Person
            # unter zwei Namensformen in den Quellen steht, führt das
            # Verzeichnis sie längst als **einen** Eintrag zusammen
            # (`council.namensformen`) — hier bleiben also die Fälle, die
            # niemand geprüft hat. Dann entscheidet der **ganze** Name: Wer
            # genau so heißt, wie der Bericht ihn druckt, gewinnt. Passen null
            # oder zwei genau, bleibt es beim Verzicht — zwei echte
            # Namensvettern sind hier nicht auseinanderzuhalten.
            treffer = [e for e in treffer if ganz(e["name"] or "") == ganz(name)]
        eintrag = treffer[0] if len(treffer) == 1 else None
        if eintrag is None:
            fn = funktionen[name].most_common(1)
            eintrag = CouncilStore.tippfehler_ratsmitglied(
                vor, nach, fn[0][0] if fn else None, nach_paar)
        verlinkbar = bool(eintrag) and eintrag.get("art") == "council"
        aus[name] = {"slug": eintrag["slug"] if verlinkbar else None,
                     "party": eintrag["party"] if eintrag else None}
    return aus


@router.get("/budget/shareholdings", response_model=BudgetHoldings)
def haushalt_beteiligungen(
    store: CouncilStore = Depends(get_council_store),
) -> Response:
    """Die städtischen Gesellschaften — was sie tun, wer sie beaufsichtigt.

    Die Ergänzung zum Gesamtabschluss (``/haushalt/konzern``): Der sagt, wie
    viel die Betriebe bewegen, diese Seite, was sie damit machen.

    - ``companies``: je Gesellschaft Name, Gliederungsnummer und Seite im
      jüngsten Bericht, dazu ``consolidated_key``, wo der Gesamtabschluss sie als
      eigenen Träger führt,
    - ``texts``: die beschreibenden Abschnitte (Gegenstand, Eigentümer,
      Aufsichtsorgane, eigene Beteiligungen, Auswirkungen auf den Haushalt) —
      alle ausdrücklich **ungeprüft**, denn Fließtext lässt sich gegen nichts
      rechnen,
    - ``people``: die Aufsichtsorgane, Person für Person, mit Gremium,
      Vorsitz, Amtszeit-Hinweis und — wo das Verzeichnis die Person
      eindeutig kennt — ``slug`` und ``party`` für die Personen-Seite.
      ``position`` steht nur da, wo die Spaltenprobe gehalten hat; siehe
      ``roles_assignable`` an der Gesellschaft. Zwei der fünf Abschnitte
      sind nämlich keine Prosa, sondern Tabellen, die der PDF-Extrakt
      spaltenweise ausgibt (``council/beteiligungsbericht.py``),
    - ``owners``: wem die Gesellschaft gehört, mit Betrag und Anteil.
      **Ohne** die Stammkapital-Zeile — die ist die Summe und kein
      Gesellschafter. Gesellschaften, deren Anteile sich nicht auf das
      ausgewiesene Stammkapital summieren, erscheinen hier gar nicht; ihr
      Rohtext steht weiter in ``texts``,
    - ``indicators``: die Zeitreihe je Gesellschaft (Jahresergebnis,
      Bilanzsumme, Eigenkapitalquote). ``n_reports`` sagt, wie viele Berichte
      denselben Wert nennen — 1 heißt „durch eine Probe im Dokument gedeckt",
      mehr heißt zusätzlich „von einer zweiten Veröffentlichung bestätigt"
      (ein Jahresabschluss mit demselben Betrag zählt mit). ``source`` sagt,
      woher die Zeile kommt: ``holdings_report`` (Beteiligungsbericht) oder
      ``annual_accounts`` — das jüngste Jahr, das nur der Jahresabschluss der
      Gesellschaft schon nennt, oder ein Jahr, in dem der Abschluss vom
      Bericht abweicht und deshalb gilt (dann steht die Zahl des Berichts in
      ``report_value``; ``council/gesellschaft_abschluss.py``),
    - ``group_comparison``: für die Gesellschaften, die auch im
      Gesamtabschluss stehen, beide Zahlen desselben Jahres nebeneinander.
      **Keine Probe** — die beiden Rechnungen unterscheiden sich systematisch,
      und zwei Betriebe weisen wegen Ergebnisabführung 0 € aus, obwohl sie
      etwas erwirtschaftet haben. Eine Einordnung, kein Urteil,
    - ``report_years`` / ``years``: welche Berichte gelesen sind und welche
      Bezugsjahre die Kennzahlen abdecken (sie reichen weiter zurück als die
      Berichte — jeder führt vier bis fünf Jahre mit),
    - ``herkunft``: je ``herkunft_id`` Dokument, Fundstelle, Seite und Probe.

    Gelesen werden die Berichte ab 2022; davor ist das Dokument anders
    aufgebaut und nicht maschinenlesbar (``council/beteiligungsbericht.py``)."""
    # Für alle gleich — einmal je Datenstand
    # (app/response_cache.py), für alle gleich. Ungepuffert war das die
    # letzte Antwort von /haushalt/konzern (70 ms, fast alles im Personen-Lexikon).
    return response_cache.cached_json("council.budget_shareholdings", [store],
                                      BudgetHoldings, lambda: _beteiligungen(store))


def _beteiligungen(store: CouncilStore) -> BudgetHoldings:
    berichtsjahre = store.beteiligungsbericht_jahre()
    gesellschaften = store.get_gesellschaften()
    # Eine Reihe, zwei Quellen (Tims Entscheidung 24.09.2026): Der
    # Jahresabschluss füllt die Jahre, die der Bericht noch nicht hat.
    indicators = gesellschaft_abschluss.reihe_ergaenzen(
        store.get_gesellschaft_kennzahlen(), store.get_company_accounts(),
        {g["company"] for g in gesellschaften})
    texte = [t for g in gesellschaften
             for t in store.get_gesellschaft_texte(g["company"])]
    personen = store.get_gesellschaft_personen()
    eigentuemer = store.get_gesellschaft_eigentuemer()
    vergleich = (beteiligungsbericht.konzernvergleich(store, berichtsjahre[-1])
                 if berichtsjahre else [])

    # Die Probe steht an jeder Personenzeile und gilt je Gesellschaft; hier
    # wird sie einmal an die Gesellschaft gehängt, damit die Seite sie zeigen
    # kann, ohne die Personen durchzugehen. Wer gar keine Personen hat, hat
    # auch nichts falsch zuzuordnen.
    gerissen = {p["company"] for p in personen if not p["roles_assignable"]}
    verzeichnis = _lexikon_zuordnung(store, personen)
    mit_personen = {p["company"] for p in personen}

    # Das Handbuch Beteiligungen (council/shareholding_handbook.py): Gilt es
    # für die Gesellschaft, und aus welcher Ratsperiode stammt die Besetzung?
    # Beides gerechnet hier, nicht in der Seite (Logik ins Backend).
    namen = {g["name"].strip().lower() for g in gesellschaften}

    def _scope(g: dict) -> dict | None:
        eigner = [e for e in eigentuemer if e["company"] == g["company"]]
        stadt = next((e["share_pct"] for e in eigner
                      if re.match(r"Stadt Oldenburg\b", (e["name"] or "").strip())), None)
        tochter = any(re.sub(r"\s*\(.*?\)\s*$", "", (e["name"] or "")).strip().lower() in namen
                      for e in eigner)
        return shareholding_handbook.scope(g.get("classification"), stadt, tochter)

    # Plan und Hochrechnungen aus den Quartalsberichten (council/holding_quarterly.py);
    # das Ist steht nur dann daneben, wenn ein Abschluss das Jahr nennt.
    quartal = holding_quarterly.laufendes_jahr(store)
    quartal_ids = {i for f in quartal
                   for i in ([s["herkunft_id"] for s in f["stations"]]
                             + [(f["actual"] or {}).get("herkunft_id")])
                   if i is not None}
    ids = sorted({z["herkunft_id"]
                  for z in (*gesellschaften, *texte, *indicators, *personen,
                            *eigentuemer)
                  if z["herkunft_id"] is not None} | quartal_ids)
    return {
        "report_years": berichtsjahre,
        "forecasts": quartal,
        "years": sorted({z["year"] for z in indicators}),
        "companies": [{**g, "roles_assignable":
                       g["company"] not in gerissen,
                       "board_term": (shareholding_handbook.board_term_note(g["report_year"])
                                      if g["company"] in mit_personen else None),
                       "handbook_scope": _scope(g)}
                      for g in gesellschaften],
        "texts": texte,
        "people": [{**p, "roles_assignable":
                    bool(p["roles_assignable"]),
                    **verzeichnis[p["name"]]} for p in personen],
        "owners": eigentuemer,
        "indicators": indicators,
        "group_comparison": vergleich,
        "provenance": {str(h["id"]): h for h in store.get_herkunft(ids)},
        "handbook": shareholding_handbook.page_summary(),
    }


@router.get("/budget/measures")
def haushalt_budgetbericht(
    sub_budget: int,
    as_of: str | None = None,
    store: CouncilStore = Depends(get_council_store),
) -> BudgetMeasures:
    """Was aus den Investitionen eines Teilhaushalts im Jahr wird — die
    Budgetberichte an die Fachausschüsse (``council/budgetberichte.py``).

    ``reports`` nennt alle eingelesenen Stichtage, jüngster zuerst;
    ``measures`` sind die Maßnahmen des gewählten (Vorgabe: des jüngsten),
    in der Reihenfolge des Berichts. Eingelesen sind Jugend und Familie (11)
    und Schule und Bildung (12); für andere Teilhaushalte ist die Antwort leer."""
    berichte = store.budgetbericht_stichtage(sub_budget)
    stichtage = [b["as_of"] for b in berichte]
    gewaehlt = as_of if as_of in stichtage else (stichtage[0] if stichtage else None)
    zeilen = store.get_budgetbericht(gewaehlt, sub_budget) if gewaehlt else []
    ids = sorted({z["herkunft_id"] for z in zeilen if z["herkunft_id"] is not None})
    return BudgetMeasures(
        reports=[cast(BudgetMeasureReport, {k: b[k] for k in BudgetMeasureReport.__annotations__})
                 for b in berichte],
        as_of=gewaehlt,
        measures=[cast(BudgetMeasure, {k: z[k] for k in BudgetMeasure.__annotations__}) for z in zeilen],
        provenance=cast(Provenance, {str(h["id"]): h for h in store.get_herkunft(ids)}),
    )


@router.get("/budget/preface-figures")
def haushalt_vorbericht_zahlen(
    series: Annotated[list[str], Query()],
    store: CouncilStore = Depends(get_council_store),
) -> BudgetPrefaceFigures:
    """Zahlen aus dem Vorbericht der Haushaltspläne (``council/vorbericht_zahlen.py``):
    Personalaufwand samt Rückstellungen, Steuerarten mit Prognose und
    Finanzplanung, Jahresergebnisse. Je Plan, jüngster zuerst — die Seite
    zeigt den jüngsten und lässt ältere wählen."""
    zeilen = store.get_vorbericht_zahlen(series)
    plaene: dict[int, list[PrefaceFigure]] = {}
    for z in zeilen:
        plaene.setdefault(z["plan_budget_year"], []).append(
            cast(PrefaceFigure, {k: z[k] for k in PrefaceFigure.__annotations__}))
    ids = sorted({z["herkunft_id"] for z in zeilen if z["herkunft_id"] is not None})
    return BudgetPrefaceFigures(
        plans=[PrefacePlan(plan_budget_year=j, figures=f) for j, f in sorted(plaene.items(), reverse=True)],
        provenance=cast(Provenance, {str(h["id"]): h for h in store.get_herkunft(ids)}),
    )


@router.get("/budget/notes")
def haushalt_vorbericht(
    sub_budget: int,
    store: CouncilStore = Depends(get_council_store),
) -> BudgetNotes:
    """Was die Verwaltung im Vorbericht zu einem Teilhaushalt schreibt — je
    Plan der Abschnitt zum Ergebnishaushalt und der zu den Investitionen, im
    Wortlaut (``council/vorbericht.py``). Jüngster Plan zuerst."""
    zeilen = store.get_vorbericht(sub_budget)
    ids = sorted({z["herkunft_id"] for z in zeilen if z["herkunft_id"] is not None})
    return BudgetNotes(
        notes=[cast(BudgetNote, {k: z[k] for k in BudgetNote.__annotations__}) for z in zeilen],
        provenance=cast(Provenance, {str(h["id"]): h for h in store.get_herkunft(ids)}),
    )


@router.get("/budget/grants")
def haushalt_zuschuesse(
    sub_budget: int | None = None,
    year: int | None = None,
    store: CouncilStore = Depends(get_council_store),
) -> BudgetGrants:
    """Wer von der Stadt Zuschüsse bekommt — die Übersicht aus Anlage 003.

    - ``rows``: die Zuschüsse eines Plans (Vorgabe: der jüngste), mit
      ``sub_budget`` nur die eines Teilhaushalts, in Dokument-Reihenfolge,
    - ``totals``: je Plan und Teilhaushalt Zahl und Summe — die Reihe über
      alle eingelesenen Pläne, damit die Seite den Verlauf zeigen kann,
      ohne acht Jahrgänge Zeilen zu laden,
    - ``years``: die eingelesenen Pläne.

    Vereine und Träger stehen mit Namen darin, wie in der Vorlage (Tims
    Entscheidung 24.09.2026); Privatpersonen führt die Übersicht nicht.
    Es ist der Entwurf der Verwaltung: Anlage 003 hängt an der
    Einbringungs-Vorlage (``council/uebersichten.py``)."""
    jahre = store.zuschuss_jahrgaenge()
    jahr = year if year in jahre else (jahre[-1] if jahre else None)
    zeilen = store.get_zuschuesse(jahr, sub_budget) if jahr is not None else []
    summen = [s for s in store.zuschuss_summen()
              if sub_budget is None or s["sub_budget_no"] == sub_budget]
    ids = sorted({z["herkunft_id"] for z in zeilen if z["herkunft_id"] is not None})
    rows: list[GrantRow] = [cast(GrantRow, {k: z[k] for k in GrantRow.__annotations__})
                            for z in zeilen]
    return BudgetGrants(
        years=jahre, year=jahr, rows=rows,
        totals=cast(list[GrantTotal], summen),
        provenance=cast(Provenance, {str(h["id"]): h for h in store.get_herkunft(ids)}),
    )


@router.get("/budget/grants-received")
def haushalt_foerdermittel(
    store: CouncilStore = Depends(get_council_store),
) -> BudgetGrantsReceived:
    """Fördermittel von EU und Bund — je Vorhaben der Stadt oder einer ihrer
    Gesellschaften (``council/foerdermittel.py``).

    - ``rows``: alle Vorhaben, jüngster Beginn zuerst,
    - ``lists``: die eingelesenen Listen mit Datenstand, Zahl und Summe —
      damit die Seite sagen kann, wie aktuell was ist,
    - ``recipients``: Schlüssel → Anzeigename der Empfänger,
    - ``rows[].templates``: Ratsvorlagen, die das Vorhaben erkennbar meinen,
    - ``applications``: Förderanträge und Bewerbungen, die der Rat beraten hat
      (``council/foerder_vorlagen.py``) — Anträge, keine Bewilligungen.

    Beträge sind Bewilligungen, keine Auszahlungen. Städtebauförderung und
    reine Landesprogramme stehen in keiner der Listen."""
    from council.foerdermittel import EMPFAENGER  # noqa: PLC0415
    zeilen = store.get_foerdermittel()
    listen: dict[tuple, GrantReceivedList] = {}
    for z in zeilen:
        k = (z["source"], z["period"])
        eintrag = listen.setdefault(k, GrantReceivedList(
            source=z["source"], period=z["period"], list_as_of=z["list_as_of"],
            list_url=z["list_url"], n=0, amount=0.0))
        eintrag["n"] += 1
        eintrag["amount"] += z["amount_granted"] or 0.0
    summen: dict[str, GrantReceivedTotal] = {}
    for z in zeilen:
        gruppe = "eu" if z["funder"] == "EU" else "bund"
        t = summen.setdefault(gruppe, GrantReceivedTotal(group=gruppe, n=0, amount=0.0))
        t["n"] += 1
        t["amount"] += z["amount_granted"] or 0.0
    ids = sorted({z["herkunft_id"] for z in zeilen if z["herkunft_id"] is not None})
    verweise = store.get_foerder_verweise()
    return BudgetGrantsReceived(
        rows=[cast(GrantReceivedRow, {**{k: z[k] for k in GrantReceivedRow.__annotations__
                                         if k != "templates"},
                                      "templates": verweise.get((z["source"], z["source_id"]), [])})
              for z in zeilen],
        applications=cast(list[GrantTemplate], store.get_foerderantraege()),
        lists=list(listen.values()),
        totals=[summen[g] for g in ("eu", "bund") if g in summen],
        recipients={k: label for k, (label, _) in EMPFAENGER.items()},
        provenance=cast(Provenance, {str(h["id"]): h for h in store.get_herkunft(ids)}),
    )


@router.get("/budget/investments")
def haushalt_investitionen(
    store: CouncilStore = Depends(get_council_store),
) -> BudgetInvestments:
    """Was die Stadt bauen und kaufen will — die Investitionen des
    Finanzhaushalts, je Teilhaushalt.

    Die andere Hälfte des Haushaltsplans: Im Ergebnishaushalt, den der Rest des
    Bereichs zeigt, steht keine einzige Investition (ein Schulneubau taucht dort
    nur als Abschreibung auf, verteilt über Jahrzehnte).

    - ``years``: Haushaltsjahre, für die Investitionen vorliegen,
    - ``sub_budgets``: je Jahr und Teilhaushalt Ein- und Auszahlungen aus
      Investitionstätigkeit,
    - ``investments``: je Jahr die Summenzeile der Datei — das **Ziel der
      Rechenprobe**, nicht unsere Addition,
    - ``financial_budget``: je Jahr der Gesamtbetrag aller Ein- und Auszahlungen,
      also samt laufender Verwaltungstätigkeit. Die Bezugsgröße, die aus
      „80,8 Mio. €" erst eine Aussage macht — und die einzige Zahl hier ohne
      Rechenprobe (eigene ``herkunft_id`` mit ``ungeprueft``, s. u.),
    - ``finance_budget``: die Investitionszeilen des Gesamtfinanzhaushalts
      (Anlage 006) aller Pläne — Summen, Saldo und Auszahlungsarten, je mit
      ``kind`` (Ansatz oder Finanzplanung) und ``plan_budget_year``,
    - ``herkunft``: je ``herkunft_id`` Dokument, Fundstelle, bestandene Probe
      samt Messwert. Die geprüften Zeilen und die Bezugsgröße tragen
      **verschiedene** IDs; sie stehen in derselben Datei, aber nur die einen
      sind durch deren Summenzeile gedeckt.

    Zwei Grenzen, die die Seite nennt und die API deshalb nicht verwischt:
    Diese Zahlen sind **Plan**, nicht Ist, und sie nennen **kein einzelnes
    Vorhaben** — „Verkehr und Straßenbau: 10,5 Mio. €" sagt nicht, welche
    Straße."""
    zeilen = store.get_investitionen()
    # Der Gesamtfinanzhaushalt (Anlage 006): dieselbe Frage aus dem Plan
    # selbst, mit der Finanzplanung bis drei Jahre voraus und der Aufteilung
    # nach Auszahlungsarten (Baumaßnahmen, Grundstücke …).
    plan = store.get_finanzhaushalt_investitionen()
    ids = sorted({z["herkunft_id"] for z in (*zeilen, *plan) if z["herkunft_id"] is not None})
    return {
        "years": store.investitionen_jahre(),
        "sub_budgets": [z for z in zeilen if z["level"] == "sub_budget"],
        "investments": [z for z in zeilen if z["level"] == "investments"],
        "financial_budget": [z for z in zeilen if z["level"] == "financial_budget"],
        "finance_budget": plan,
        "provenance": {str(h["id"]): h for h in store.get_herkunft(ids)},
    }


@router.get("/budget/investment-programme")
def haushalt_investitionsprogramm(
    year: Annotated[str | None, Query(pattern=r"^(\d{4}|latest)$")] = None,
    store: CouncilStore = Depends(get_council_store),
) -> BudgetInvestmentProgram:
    """Die einzelnen Vorhaben — die Ebene unter ``/haushalt/investitionen``.

    Aus Anlage 004 des Haushaltsplans: nicht „Schule und Bildung: 8,3 Mio. €",
    sondern „BBS Haarentor: Ausstattung". Acht Jahrgänge, rund 4.500 Vorhaben.

    - ``years``: Jahrgänge, für die ein Programm vorliegt,
    - ``measures``: je Vorhaben Teilhaushalt, IPSP-Element, Bezeichnung und
      **Gesamtinvestitionssumme**,
    - ``sub_budgets``: je Teilhaushalt die Gesamtsumme, die das Dokument am
      Ende seines Abschnitts ausweist — das **Ziel der Rechenprobe**, nicht
      unsere Addition,
    - ``totals``: je Jahrgang die Gesamtsumme des Investitionsprogramms,
    - ``herkunft``: Dokument, Fundstelle und die drei bestandenen Proben.

    Drei Grenzen, die die Seite nennt und die API deshalb nicht verwischt:

    1. **Nur die Gesamtinvestitionssumme**, keine Jahresraten — im Textextrakt
       fallen leere Zellen ersatzlos weg, die Spaltenzuordnung wäre geraten.
    2. **Plan, nicht Ist.** Was am Jahresende wirklich gebaut wurde, steht
       nicht darin.
    3. **Nicht deckungsgleich mit** ``/haushalt/investitionen``. Beide Zahlen
       stimmen und zählen Verschiedenes: Das Investitionsprogramm führt die
       Gesamtkosten eines Vorhabens über alle Jahre, der Finanzhaushalt die
       Zahlungen eines Jahres — und die zu aktivierenden Eigenleistungen
       gehören nur ins Programm. Das Dokument sagt das in einer Fußnote selbst.

    ``year`` schneidet auf **einen** Jahrgang, ``latest`` auf den jüngsten —
    für Seiten, die nur ihn zeigen: Das Labor braucht die Vorhaben des
    jüngsten Programms, nicht alle acht (161 statt 1.057 KB). ``years`` bleibt
    die volle Liste, ``latest`` ist also ``years[-1]``. Ohne ``year`` kommt
    alles wie bisher. ``measure_count`` zählt die Vorhaben über alle
    Jahrgänge, auch im Schnitt — damit holt ``/haushalt/investitionen`` seit
    12/2026 nur den gezeigten Jahrgang statt aller acht (1,2 MB im HTML).
    """
    years = store.investitionsprogramm_jahre()
    if year is None:
        zeilen = store.get_investitionsmassnahmen()
    else:
        chosen = (years[-1] if years else None) if year == "latest" else int(year)
        zeilen = store.get_investitionsmassnahmen(year=chosen) if chosen is not None else []
    ids = sorted({z["herkunft_id"] for z in zeilen if z["herkunft_id"] is not None})
    return {
        "years": years,
        "measures": [z for z in zeilen if z["level"] == "measure"],
        "sub_budgets": [z for z in zeilen if z["level"] == "sub_budget"],
        "totals": [z for z in zeilen if z["level"] == "total"],
        "provenance": {str(h["id"]): h for h in store.get_herkunft(ids)},
        "measure_count": store.investitionsmassnahmen_anzahl(),
    }


@router.get("/budget/data-status")
def haushalt_datenstand(
    store: CouncilStore = Depends(get_council_store),
) -> BudgetDataState:
    """Bis wann die Zahlen reichen — je Datenschicht ein Jahrgangs-Stand.

    Beantwortet die Frage, die sonst auf jeder Unterseite von ``/haushalt``
    einzeln erklärt werden müsste: „Warum steht hier 2024 und nicht 2025?"
    Der Bereich trägt die Schichten aus ``finanzquellen.REIHENFOLGE``, und
    die haben **verschiedene** Takte: Der Plan liegt im Oktober vor seinem
    Haushaltsjahr, die Abrechnung samt Prüfberichten im September danach,
    der Gesamtabschluss (Konzern Stadt) rund zwei Jahre danach — er entsteht
    erst, wenn alle einbezogenen Jahresabschlüsse geprüft sind. Die beiden
    Reihen des Städtevergleichs hängen an einem ganz anderen Haus: Sie kommen
    vom Landesamt für Statistik, einmal im Jahr. Für einen Jahrgang liegt
    deshalb fast nie alles gleichzeitig vor; das ist der Normalfall, nicht
    die Störung.

    Je Schicht: die vorhandenen Jahrgänge, Lücken darin, der nächste
    erwartete Jahrgang samt Datum, und ob er schon überfällig ist. Die Werte
    kommen aus dem Bestand, nicht aus einer gepflegten Liste — eine Angabe,
    die jemand von Hand nachziehen müsste, wäre genau die, die veraltet.
    Gefüllt wird der Bestand vom Cron ``scripts/check_finanzdaten.py``."""
    from council import finanzquellen

    zeilen = finanzquellen.datenstand(store)
    for z in zeilen:
        z["month_name"] = finanzquellen.MONATE[z["erwarteter_monat"]]
    return {"today": date.today().isoformat(), "layers": zeilen}


@router.get("/budget/source-stats")
def haushalt_quellenzahlen(
    store: CouncilStore = Depends(get_council_store),
) -> BudgetSourceStats:
    """Wie viele Zahlen aus wie vielen Dokumenten der Bereich zusammenträgt —
    gezählt aus dem Bestand, je Datenschicht und gesamt
    (``council/quellenzahlen.py``). Zehn Minuten gepuffert."""
    from council import quellenzahlen  # noqa: PLC0415
    return cast(BudgetSourceStats, quellenzahlen.gepuffert(store, str(store._path)))


@router.get("/budget/documents", response_model=BudgetDocuments)
def haushalt_dokumente(
    keys: Annotated[str | None, Query(pattern=r"^[a-z0-9_]+(,[a-z0-9_]+)*$")] = None,
    store: CouncilStore = Depends(get_council_store),
) -> Response:
    """Je Quelle des Haushalts-Bereichs das **Dokument** — Jahrgang für Jahrgang.

    Das Quellenverzeichnis am Fuß jeder Haushalts-Seite beschreibt eine Quelle
    als Ganzes („Die Jahresabschlüsse der Stadt Oldenburg, 2017–2024"). Diese
    Beschreibung ist redaktionell und kennt keine Jahrgänge — ihr „Dokument
    öffnen" führte deshalb auf die Startseite des Ratsinformationssystems, wo
    man wieder selbst suchen darf. Hier steht, welches PDF zu welchem Jahr
    gehört, damit der Link das Dokument des **gezeigten** Jahres öffnet.

    ``{"documents": {"<quellenschluessel>": [{year, url, label, citation,
    page}, …]}}`` — aufsteigend nach Jahr. Ein Schlüssel fehlt, wo wir kein
    Dokument haben; die Oberfläche fällt dann auf die statische Adresse
    zurück und sagt dazu, wohin sie führt.

    Ein Jahrgang kann mehrere Dokumente tragen: Die Produktebene verteilt sich
    auf rund neun Teilhaushalts-Anlagen. Die Liste nennt sie alle statt eine
    auszuwählen — welche gemeint ist, entscheidet die Seite, nicht die API.

    Die Fundstelle kommt aus ``council_provenance`` und ist der eigentliche
    Gewinn: „Abschnitt 3.2" macht aus einem 300-Seiten-PDF eine nachschlagbare
    Stelle.

    ``editions`` kommt aus derselben Antwort statt aus einem eigenen Aufruf:
    Es beantwortet die Nachbarfrage („welche Jahrgänge deckt diese Quelle
    ab?"), wird an derselben Stelle gebraucht — im Quellenverzeichnis — und
    ist eine Abfrage je Quelle, keine je Zeile. Zwei Endpunkte dafür hießen
    zwei Rundreisen für einen Seitenfuß.

    ``keys`` (kommagetrennt) schneidet auf die Quellen einer Seite: Jede zitiert
    zwei bis vierzehn der rund dreißig, die ganze Liste sind 470 KB, und für
    Gäste lädt jede Haushaltsseite sie beim ersten Aufruf mit
    (``web/frontend/lib/haushalt-ssr.ts``). ``editions`` bleibt vollständig,
    sie ist klein. Ein unbekannter Schlüssel fehlt einfach, wie oben."""
    # Läuft auf jeder der 15 Haushalts-Seiten mit und ändert sich nur mit dem
    # Ingest — einmal je Datenstand (app/response_cache.py).
    def _build_docs() -> BudgetDocuments:
        alles = response_cache.cached("council.budget_documents", [store], lambda: BudgetDocuments(
            documents=store.haushalt_dokumente(),
            editions=store.haushalt_jahrgaenge()))
        if keys is None:
            return alles
        gewuenscht = set(keys.split(","))
        dokumente: dict[str, object] = alles["documents"]
        return BudgetDocuments(
            documents={k: v for k, v in dokumente.items() if k in gewuenscht},
            editions=alles["editions"])

    cache_key = tuple(sorted(set(keys.split(",")))) if keys is not None else None
    return response_cache.cached_json(
        "council.budget_documents.json", [store], BudgetDocuments, _build_docs,
        key=cache_key, maxsize=32,
    )


@router.get("/budget", response_model=BudgetOverview)
def haushalt_uebersicht(
    felder: str | None = None,
    sub_budget_item: str | None = None,
    store: CouncilStore = Depends(get_council_store),
) -> Response:
    """Datenfundament des Haushalts-Bereichs, in einem Aufruf:

    - ``years``: Ergebnishaushalt je Planjahr (Teilhaushalte + Summenzeile,
      Quelle je Zeile — Haushaltsplan-PDF bzw. Open-Data-CSV der Stadt),
    - ``taxes``: Ist-Steuereinnahmen je Steuerart seit 1998 (Langformat),
    - ``tax_capacity``: Steuerkraftmesszahl + Schlüsselzuweisungen je
      Ausgleichsjahr seit 1993 (die Jahreszahl der Quelle ist beim Einlesen
      um ein Jahr korrigiert, s. ``council/haushalt._STEUERKRAFT_VERSATZ``;
      die ``*_je_ew``-Felder sind deshalb leer),
    - ``population``: jüngste Einwohnerzahl (Bezugsgröße für Pro-Kopf-Angaben),
    - ``income_statement``: Ansatz, Plan und Ergebnis je Posten aus den
      Jahresabschlüssen — Grundlage für „geplant gegen tatsächlich",
    - ``cash_flow_statement``: die Kassensicht aus demselben Jahresabschluss
      (Abschnitt 4.1) — nicht was gebucht, sondern was **gezahlt** wurde.
      Jede Zeile trägt neben der Nummer des Dokuments eine ``role``
      (``balance_operating``, ``balance_capital``, ``finanzmittel``, …);
      **an der Rolle hängen, nicht an der Nummer**: Die Tabelle hat
      2017–2020 eine Zeile mehr als ab 2021, alle Nummern ab 08
      verschieben sich dadurch. ``authorization`` ist das aus Vorjahren
      übertragene Geld und ``NULL``, wo der Jahrgang die Spalte nicht führt,
    - ``income_budget``: dieselben Posten für Jahre **ohne**
      Jahresabschluss, aus dem Gesamtergebnishaushalt der Haushaltspläne.
      Jede Zeile trägt ``art`` (``ansatz`` = das Jahr, für das dieser Plan
      der Haushalt ist; ``finanzplanung`` = mittelfristige Vorausschau nach
      § 8 NKomVG) und ``plan_budget_year`` (aus welchem Haushalt sie stammt).
      **Beides gehört an jede Anzeige**: Der Plan nennt alle fünf Spalten
      „Ansatz", der Haushalt ist aber nur eines der Jahre, und die
      Finanzplanung schreibt jeder neue Haushalt neu. Die Zahlen stammen aus
      der Einbringungs-Vorlage, sind also der **Entwurf** der Verwaltung —
      der Beleg (``herkunft.as_of``) sagt das, die Anzeige sollte es
      anschreiben,
    - ``budgeted_years``: die Jahre mit einem Haushaltsansatz — die Liste, aus
      der ein Jahr-Umschalter bestehen darf (ohne die Finanzplanungsjahre),
    - ``business_plans``: die Wirtschaftspläne der Eigenbetriebe und
      städtischen Gesellschaften, je ``enterprise`` und ``year``. **Nicht mit dem
      Kernhaushalt addierbar** — der Eigenbetrieb Gebäudewirtschaft vermietet
      der Stadt ihre eigenen Gebäude, seine Erträge sind zu großen Teilen
      Aufwand des Kernhaushalts; herausgerechnet wird das erst im
      Gesamtabschluss. ``revenues``/``expenses`` sind ``null``, wo die
      Quelle nur das Ergebnis nennt, und ``probes`` sagt, welche Rechenprobe
      für die Zeile gelaufen ist,
    - ``enterprise_accounts``: das Ist zu den Wirtschaftsplänen — je Betrieb,
      Jahr und Kennzahl EINE Zahl aus dem geprüften Jahresabschluss (``value``
      in Euro, ``unit`` sagt, ob der Bericht in TEUR schrieb), aus dem
      jüngsten Bericht, der sie nennt; ``confirmations`` zählt die Berichte,
      die dieselbe Zahl nennen, ``conflicts`` die abweichenden. Buchwerte,
      keine Marktwerte; mit dem Kernhaushalt nicht addierbar,
    - ``variance_reasons``: warum ein Posten vom Plan abwich, in den Worten
      der Verwaltung (Abschnitt 6.3.1 des Jahresabschlusses),
    - ``pruefberichte``: Fundstelle des RPA-Schlussberichts je Jahrgang,
    - ``herkunft``: je ``herkunft_id`` das Dokument, die Fundstelle darin, die
      bestandene Rechenprobe samt Messwert und der Stichtag — nachschlagbar
      über die ``herkunft_id`` der einzelnen Datenzeilen,
    - ``product_years``: Jahre, für die die Produktebene vorliegt,
    - ``plan_actual_years``: Jahre mit „geplant gegen tatsächlich" je Teilhaushalt,
    - ``expense_series``: die lange Reihe aus Datensatz 1102 — ein Betrag je
      Jahr seit 1972. ``zeilen`` trägt je Jahrgang ``accounting_system`` (die Naht
      2009/2010), die bestandenen ``probes`` und, wo die beiden Quellen sich
      widersprechen, den Betrag der unterlegenen (``conflict_amount``).
      ``accounting_systems`` nennt zu jedem Regelwerk den Titel der Quelle und ihre
      Abgrenzung — **beide gehören an jede Anzeige**: Links der Naht steht das
      Anordnungssoll des Verwaltungshaushalts, rechts die ordentlichen
      Aufwendungen der Gesamtergebnisrechnung, und über den Schnitt darf keine
      Linie laufen. Eine Einwohnerzahl liefert dieser Block bewusst nicht
      (Begründung an der Tabelle in ``council/store.py``).
    - ``donations``: was die Stadt an Zuwendungen annimmt, aus den
      Ratsbeschlüssen. ``years`` ist die Reihe (Betrag, Zahl der Vorlagen,
      Aufteilung Rat/Verwaltungsausschuss), ``vorlagen`` die einzelnen
      Beschlüsse mit ihrer Vorlagen-Nummer, ``ohne_beleg`` die Zeilen, die
      ihre Zweitstelle **nicht** tragen — samt dem Satz, warum. Die
      ``schwellen`` sagen, wer über welche Zuwendung entscheidet.
      **Die Namen der Gebenden liefert dieser Block nicht**, und das ist
      keine Lücke, die sich schließt: Sie stehen nur in der Anlage
      „Zuwendungsliste", die nicht im Bestand ist (``council/donations.py``).
    - ``tax_plan``: je Steuerart und Jahr der Ansatz des Haushaltsplans neben
      dem Rechnungsergebnis (Jahrbuch-Tabelle 1103). ``provisional`` ist die
      Angabe der Quelle über sich selbst — die jüngste Spalte heißt dort
      „vorläufiges Rechnungsergebnis". Die ``art``-Werte sind **dieselben** wie
      in ``taxes``; daran hängt die Prüfung der Jahresbeschriftung.
    - ``tax_rates``: die Realsteuer-Hebesätze je **Änderungsjahr** seit 1980
      (Tabelle 1105). Die Jahre dazwischen fehlen nicht, sie ändern nichts —
      ein Satz gilt bis zur nächsten Änderung. Wer die Reihe zeichnet, zeichnet
      eine Treppe und interpoliert nicht. ``bemessung_neu`` nennt die Jahre, in
      denen sich die Bemessungsgrundlage mitänderte; **ohne diese Angabe darf
      kein Hebesatz-Sprung angezeigt werden**, denn 2025 stieg der Satz um
      21 %, während das Aufkommen um 4,6 % sank.
    - ``trade_tax_statistics``: wie viele Betriebe und Betriebsstätten in
      Oldenburg erfasst sind, wie viele davon überhaupt einen Steuermessbetrag
      haben, und wie sich dieser auf reine Festsetzungen und Zerlegungen
      verteilt (Landesamt für Statistik, Bericht L IV 13). **Das ist die
      Veranlagung, nicht das Aufkommen**: Messbetrag mal Hebesatz ergibt nicht
      die Zahl aus ``taxes`` — in den drei prüfbaren Jahren lagen beide
      zwischen 13 % darunter und 27 % darüber. ``abgrenzung`` sagt das im
      Klartext und reist deshalb mit den Zahlen mit.

    Fehlende Jahre (Datenlücken) fehlen schlicht in ``years`` — das Frontend
    zeigt Lücken ehrlich, statt zu interpolieren.

    ``felder`` schneidet die Antwort auf das zu, was die aufrufende Seite
    wirklich rendert (kommagetrennt, z. B. ``?felder=years,product_years``).
    ``sub_budget_item`` schneidet zusätzlich INNERHALB der Ergebnisrechnung — sie
    ist der größte Block, und ihre Teilhaushalts-Ebene braucht fast niemand
    vollständig (s. :func:`_ergebnisrechnung`).
    Ohne den Parameter kommt alles — der Vertrag von vorher gilt unverändert
    weiter. Die Werte sind hier bewusst **Bauanweisungen** und keine fertigen
    Listen: Ein nicht angefordertes Feld soll nicht nur ungesendet bleiben,
    sondern gar nicht erst aus der Datenbank gelesen werden.
    """
    bausteine: dict[str, Callable[[], object]] = {
        "years": lambda: {str(y): store.get_haushalt(y) for y in store.haushalt_years()},
        "taxes": store.get_steuereinnahmen,
        "tax_capacity": store.get_steuerkraft,
        # Die Zeile darüber ist unvollständig, und zwar systematisch: Der
        # Open-Data-Datensatz 1106 führt nur zwei der drei Komponenten des
        # Finanzausgleichs (Gemeinde- und Kreisaufgaben). Die dritte —
        # Zuweisungen für Aufgaben des übertragenen Wirkungskreises, rund 13 %
        # der Summe — steht nur beim Land. Sie kommt hier als eigenes Feld
        # dazu, in **Tausend Euro** und mit der Jahresangabe des Landes
        # (Ausgleichsjahr). Näheres in council/steuerkraft.py.
        "fiscal_equalization": store.get_finanzausgleich,
        "population": store.einwohner_aktuell,
        # Aus den Jahresabschlüssen (RIS-Anlagen): Ansatz UND Ergebnis je
        # Posten — „geplant gegen tatsächlich" und die Erträge nach Arten.
        # `plan` ist die Bezugsgröße der Abweichung, `ansatz` der
        # ursprüngliche Haushaltsansatz; `plan_kind` sagt, welche gemeint ist.
        "income_statement": lambda: _ergebnisrechnung(store, sub_budget_item),
        # Dieselben Dokumente, Abschnitt 4.1: was tatsächlich geflossen ist.
        # Die Ergebnisrechnung darüber weist für 2024 einen Überschuss aus,
        # diese Tabelle im selben Heft einen Finanzmittel-Fehlbetrag — beides
        # stimmt, und ohne die zweite Zahl entsteht ein falscher Eindruck.
        "cash_flow_statement": store.get_finanzrechnung,
        # Die Planjahre: dieselbe Postengliederung für Jahre, die noch keinen
        # Abschluss haben. `art` trennt den Haushaltsansatz von der
        # mittelfristigen Finanzplanung — ohne diese Angabe darf keine Zahl
        # aus dieser Liste angezeigt werden.
        "income_budget": store.get_ergebnishaushalt,
        # Überschussrücklage aus der Bilanz: Position 1.2.1 plus das am
        # Stichtag noch separat ausgewiesene Jahresergebnis. Keine Konstante.
        "reserves": store.get_ruecklagen,
        "budgeted_years": store.budgeted_years,
        # Die Wirtschaftspläne der Eigenbetriebe und städtischen Gesellschaften
        # — der Haushalt NEBEN dem Haushalt. Klein genug für die Übersicht (29
        # Zeilen), deshalb kein eigener Endpunkt.
        #
        # `revenues` und `expenses` sind oft NULL, und das ist die Auskunft
        # und keine Lücke: Nur zwei der sechs Betriebe nennen in einer prüfbaren
        # Form ein Erträge/Aufwendungen-Paar, die übrigen nur das beschlossene
        # Jahresergebnis. Wer die Spalten anzeigt, muss die Leerstellen
        # anschreiben, statt eine 0 zu zeichnen.
        # Die Gebührenbedarfsberechnung — woraus die Abfall- und
        # Straßenreinigungsgebühren entstehen.
        #
        # `fee` und `reference_quantity` sind bei der Abfallsammlung NULL, und das
        # ist die Auskunft: Sie erhebt eine Grundgebühr UND eine Gebühr je
        # Liter, dort gibt es keine einzelne Division. Wer die Spalte anzeigt,
        # schreibt die Leerstelle an, statt eine 0 zu zeichnen.
        "fees": store.get_gebuehren,
        "fee_rates": store.get_gebuehrensaetze,
        # Die Haushaltssatzung — der Rahmen um den Plan (Kreditermächtigung,
        # Dispo-Höchstbetrag, Verpflichtungsermächtigungen, Finanzhaushalt).
        #
        # `version` GEHÖRT AN JEDE ANZEIGE. Im Ratsinformationssystem liegen
        # ausschließlich Verwaltungsentwürfe; die beschlossene Satzung
        # erscheint im Amtsblatt. Wer das Feld wegblendet, macht aus einem
        # Vorschlag der Verwaltung einen Ratsbeschluss.
        "budget_bylaw": store.get_haushaltssatzungen,
        # Die BESCHLOSSENE Fassung dazu, aus dem Amtsblatt (council/amtsblatt.py):
        # je Jahr die Zahlen der bekannt gemachten Satzung, Beschluss- und
        # Bekanntmachungsdatum. Neben den Entwurf gestellt, nicht an seine Stelle.
        "budget_bylaw_published": store.get_satzungen_veroeffentlicht,
        "business_plans": store.get_wirtschaftsplaene,
        # Das Ist dazu: die Kennzahlen der Jahresabschlüsse je Betrieb und
        # Jahr (council/eigenbetriebe_abschluss.py) — Umsatzerlöse,
        # Jahresergebnis, Bilanzsumme, Eigenkapital … Eine Zeile je Kennzahl,
        # `confirmations` sagt, wie viele Berichte dieselbe Zahl nennen.
        "enterprise_accounts": store.get_enterprise_accounts,
        "variance_reasons": store.get_abweichungsgruende,
        "audit_report_sources": store.get_pruefbericht_quellen,
        "product_years": store.produkte_jahre,
        # Jahre mit Teilhaushalts-Ist — füttert den Jahr-Umschalter auf
        # /haushalt/plan-ist, ohne dass das Frontend die Liste durchsucht.
        "plan_actual_years": store.plan_actual_years,
        # Die lange Reihe seit 1972. Die Begriffe reisen mit den Zahlen, statt
        # im Frontend zu stehen: Sie sind Angaben der Quelle wie der Betrag
        # selbst, und eine Legende, die es in zwei Sprachen gibt, driftet.
        "expense_series": lambda: {
            "zeilen": store.get_ausgabenreihe(),
            "naht_ab": ausgabenreihe_mod.NAHT_AB,
            "accounting_systems": {
                r: {"label": ausgabenreihe_mod.REGELWERK[r],
                    "title": ausgabenreihe_mod.TITEL[r],
                    "abgrenzung": ausgabenreihe_mod.ABGRENZUNG[r]}
                for r in ausgabenreihe_mod.REGELWERK
            },
        },
        # Die dreizehn Kennzahlen des Rechenschaftsberichts. Drei Listen, und
        # jede hat ihren eigenen Grund:
        #
        # `series` ist die Anzeigereihe — je Kennzahl und Jahr der Wert aus dem
        # JÜNGSTEN Bericht, der ihn druckt. `staende` ist die Belegkette: alle
        # Stände aller sechs Berichte, aus denen sich `series` ergibt. Ohne die
        # zweite Liste könnte niemand nachvollziehen, dass die Steuerquote
        # 2021 einmal 49,05 % hieß.
        #
        # `formulas` sind die von der Stadt GEDRUCKTEN Rechenwege, im Wortlaut.
        # Sie tragen `version`: Wechselt die Nummer zwischen zwei Berichten,
        # darf über die Stelle keine Linie laufen.
        #
        # `finds` sind die Unterschiede zwischen zwei Berichten, eingeteilt in
        # Korrektur, Definitionswechsel und bloße Umbenennung — gemessen, nicht
        # angenommen (council/kennzahlen.py).
        "indicators": lambda: _kennzahlen(store),
        # Nachbewilligungen nach § 117 NKomVG — was beschlossen wurde,
        # nachdem der Haushalt beschlossen war. Zwei Listen, die **nicht**
        # ineinander gerechnet werden dürfen:
        #
        # `serie` ist unser Bestand aus dem Ratsinformationssystem, je Vorlage
        # eine Zeile (nicht je Beschlusszeile — Finanzausschuss und Rat
        # entscheiden dieselbe Sache, und 131 der 287 Zeilen sind Dubletten).
        # `decision_id` zeigt auf die vorhandene Beschluss-Seite.
        #
        # `years` ist Kapitel 3 des Rechenschaftsberichts mit seinen **vier
        # Entscheidungswegen**. Nur dort steht die Gesamtsumme; der Rat ist
        # eine Teilmenge davon, und sie schrumpft (88 → 73 %). Eine Anzeige,
        # die nur `serie` zeigt, muss das dazusagen.
        #
        # `commitments_amount` steht bewusst getrennt und gehört in
        # **keine** Summe: Eine Verpflichtungsermächtigung bindet künftige
        # Jahre, sie fließt nicht in diesem. Der Bericht zählt sie ebenso
        # getrennt.
        "supplementary_approvals": lambda: {
            "serie": store.get_nachbewilligungen(),
            "years": store.get_nachbewilligung_jahre(),
            "channels": nachbewilligungen_mod.KANAELE,
        },
        # Zuwendungen an die Stadt. `ohne_beleg` reist mit den Zahlen mit,
        # damit die Seite die Lücke anschreiben kann, statt sie stillschweigend
        # aus der Summe zu lassen — sechs Zeilen, jede mit ihrem Grund.
        "donations": lambda: {
            "years": _spenden_jahre(store.get_spenden()),
            "vorlagen": store.get_spenden(),
            "ohne_beleg": store.get_spenden_verworfen(),
            "schwellen": [{"committee": g, "ab": unten, "bis": oben}
                          for g, unten, oben in spenden_mod.SCHWELLEN],
        },
        # Die beiden Steuertabellen des Jahrbuchs (council/steuertabellen.py).
        # Sie gehören zusammen in EINEN Block, weil sie auf derselben Seite
        # zusammen gelesen werden: Ein Hebesatz ohne das Aufkommen daneben ist
        # irreführend (2025: Satz +21 %, Aufkommen −4,6 %).
        #
        # `abgrenzung` reist mit den Zahlen, nicht im Frontend — dieselbe Regel
        # wie bei `expense_series.accounting_systems`: Eine Legende, die es in zwei
        # Sprachen gibt, driftet.
        "tax_plan": lambda: {
            "zeilen": store.get_steuerplan(),
            "abgrenzung": steuertabellen.ABGRENZUNG_1103,
        },
        "tax_rates": lambda: {
            # NUR die Änderungsjahre — die Jahre dazwischen fehlen nicht,
            # sondern haben nichts geändert. Wer diese Reihe zeichnet, zeichnet
            # eine TREPPE: Ein Satz gilt bis zur nächsten Änderung, und
            # zwischen zwei Stufen wird nicht interpoliert.
            "zeilen": store.get_hebesaetze(),
            "abgrenzung": steuertabellen.ABGRENZUNG_1105,
            # Jahre, in denen sich die BEMESSUNGSGRUNDLAGE mitänderte. Ohne
            # diese Angabe liest sich „Hebesatz +21 %" als „alle zahlen 21 %
            # mehr", und das war 2025 nachweislich falsch.
            "bemessung_neu": steuertabellen.BEMESSUNG_NEU,
        },
        # Der Nenner zur Gewerbesteuer: wie viele Betriebe sie aufbringen.
        # Nur Oldenburg, obwohl die Tabelle alle acht kreisfreien Städte führt
        # — diese Seite ist ein Steckbrief und kein Vergleich, und die sieben
        # anderen Städte wären hier Ballast, den niemand rendert.
        "trade_tax_statistics": lambda: {
            "zeilen": store.get_gewerbesteuerstatistik(gewst.OLDENBURG),
            # Zwei Fassungen: `abgrenzung_kurz` ist der eine Satz, ohne den die
            # Zahlen irreführen, und steht auf der Seite immer; `abgrenzung`
            # setzt ihn fort und darf eingeklappt sein. Warum die Aufteilung
            # hier liegt und nicht im Frontend, steht im Modulkopf.
            "abgrenzung_kurz": gewst.ABGRENZUNG_KURZ,
            "abgrenzung": gewst.ABGRENZUNG,
        },
    }

    gewuenscht = {f.strip() for f in (felder or "").split(",") if f.strip()}
    unbekannt = sorted(gewuenscht - set(bausteine) - {"provenance"})
    if unbekannt:
        # Lieber ein lauter Fehler als eine Seite, der still ein Block fehlt:
        # Ein Tippfehler im `felder`-Wert wäre sonst nicht von „dieses Feld ist
        # eben leer" zu unterscheiden — und leere Blöcke sind in diesem Bereich
        # eine Aussage über die Daten, keine über den Aufruf.
        raise HTTPException(400, f"Unbekannte Felder: {', '.join(unbekannt)}")

    def _build_budget() -> dict:
        daten = {name: bau() for name, bau in bausteine.items()
                 if not gewuenscht or name in gewuenscht}
        # Siehe Erklärung oben: Es reisen nur Herkunftseinträge der gelieferten Zeilen.
        if not gewuenscht or "provenance" in gewuenscht:
            daten["provenance"] = {str(h["id"]): h
                                   for h in store.get_herkunft(sorted(_herkunft_ids(daten)))}
        return daten

    sub_key = (sub_budget_item.strip() or None) if (sub_budget_item and (not gewuenscht or "income_statement" in gewuenscht)) else None
    cache_key = (tuple(sorted(gewuenscht)), sub_key)
    return response_cache.cached_json(
        "council.budget", [store], BudgetOverview, _build_budget, key=cache_key, maxsize=16
    )


def _kennzahlen(store: CouncilStore) -> dict:
    """Die Kennzahlen als Anzeigereihe, Rechenwege und Funde.

    Die Einteilung der Funde entsteht **hier** und nicht im Frontend: Sie
    hängt an der gedruckten Genauigkeit und an der Fassungsnummer, also an
    zwei Angaben, die mit den Daten kommen. Eine zweite Fassung derselben
    Regel im Browser wäre eine, die driftet.

    ZUR NUTZLAST. Roh sind es 136 KB — 365 Stände, jeder mit Label, Einheit
    und Zeitstempel, dazu 69 Rechenwege (sechs Berichte mal zwölf). Gesendet
    werden 25 KB, und zwar ohne dass etwas fehlt:

    * Die Label stehen **einmal** in ``label`` statt 365-mal in den Zeilen.
    * Die Rechenwege werden zu ihren Fassungen zusammengezogen: Sechs
      Berichte drucken denselben Satz sechsmal. Eine Fassung mit „gilt vom
      Bericht X bis Y" sagt mehr als sechs gleiche Zeilen.
    * Die älteren **Stände** entfallen. Was sie beweisen, steht vollständig
      in ``finds``: jeder Unterschied zwischen zwei Berichten, mit beiden
      Werten und beiden Berichtsjahren. Wer alle Stände braucht, liest
      ``council_indicators`` — die Tabelle behält sie.
    """
    staende = store.get_kennzahlen()
    _, funde = kennzahlen_mod.ueberlappungsprobe(staende)

    fassungen: dict[tuple[str, int], dict] = {}
    for f in store.get_kennzahl_formeln():
        key = (f["indicator"], f["version"])
        eintrag = fassungen.get(key)
        if eintrag is None:
            fassungen[key] = {
                "indicator": f["indicator"], "version": f["version"],
                "heading": f["heading"], "formula": f["formula"],
                "from_report_year": f["report_year"],
                "to_report_year": f["report_year"],
                "herkunft_id": f["herkunft_id"]}
        elif f["report_year"] > eintrag["to_report_year"]:
            # Der jüngste Bericht gibt Wortlaut und Beleg — er ist der, den
            # jemand aufschlägt, wenn er nachsehen will.
            eintrag.update(to_report_year=f["report_year"], formula=f["formula"],
                           heading=f["heading"],
                           herkunft_id=f["herkunft_id"])
        else:
            eintrag["from_report_year"] = min(eintrag["from_report_year"],
                                              f["report_year"])

    return {
        "label": {k.key: k.label for k in kennzahlen_mod.KENNZAHLEN},
        "unit": {k.key: k.unit for k in kennzahlen_mod.KENNZAHLEN},
        "series": [{"indicator": z["indicator"], "year": z["year"], "value": z["value"],
                   "decimals": z["decimals"], "version": z["version"],
                   "report_year": z["report_year"], "herkunft_id": z["herkunft_id"]}
                  for z in kennzahlen_mod.neueste(staende)],
        "formulas": sorted(fassungen.values(),
                           key=lambda f: (f["indicator"], f["version"])),
        "finds": funde,
    }


def _ergebnisrechnung(store: CouncilStore, sub_budget_item: str | None) -> list[dict]:
    """Die Ergebnisrechnung, auf Wunsch ohne den Teilhaushalts-Ballast.

    Die Tabelle führt zwei Ebenen in einer Liste: die Kernverwaltung
    (``sub_budget_no`` = ``NULL``) und darunter dieselben Posten je Teilhaushalt. Die
    zweite Ebene ist der Brocken — 1.381 von 1.566 Zeilen, 664 der 751 KB.

    ``sub_budget_item`` sagt, welche Posten von der **Teilhaushalts-Ebene** gebraucht
    werden; die Kernverwaltung kommt immer vollständig:

    * ohne Angabe — alles, wie bisher,
    * ``keine`` — nur die Kernverwaltung (185 Zeilen, 87 KB),
    * ``20`` oder ``12,20`` — nur diese Posten je Teilhaushalt.

    Der letzte Fall ist der wichtigste: Das Flussbild der Übersicht zeichnet
    rechts die Aufwendungen je Teilhaushalt, also **einen** Posten (Nr. 20).
    Es braucht die Ebene, aber nicht ihre 170 Zeilen je Jahr — mit
    ``sub_budget_item=20`` sind es 134 statt 751 KB, und das Bild ist dasselbe.

    Der Parameter benennt bewusst DATEN und keine Ansicht („fluss", „labor"):
    Eine Seite, die morgen einen zweiten Posten zeichnet, ändert eine Zahl in
    ihrer Feldliste — nicht den Endpunkt.
    """
    zeilen = store.get_ergebnisrechnung()
    if sub_budget_item is None:
        return zeilen
    if sub_budget_item.strip().lower() in {"keine", "kein", ""}:
        erlaubt: set[int] = set()
    else:
        try:
            erlaubt = {int(p) for p in sub_budget_item.split(",") if p.strip()}
        except ValueError:
            raise HTTPException(400, f"sub_budget_item erwartet Postennummern: {sub_budget_item}") from None
    return [z for z in zeilen
            if z.get("sub_budget_no") is None or z.get("nr") in erlaubt]


def _herkunft_ids(obj: object) -> set[int]:
    """Jede ``herkunft_id``, die irgendwo in einer Antwort steckt.

    Rekursiv und nicht als Aufzählung der bekannten Blöcke: Die Übersicht führt
    19 davon, teils zwei Ebenen tief (``supplementary_approvals.years[].channels[]``).
    Eine Liste zum Nachpflegen wäre die Sorte Code, die beim nächsten Block
    vergessen wird — und der Fehler fiele erst auf, wenn irgendwo ein
    Beleg-Chip fehlt. ``herkunft_id`` ist repo-weit der einzige Feldname, der
    auf diese Tabelle zeigt (geprüft), also findet der Lauf alles."""
    if isinstance(obj, dict):
        gefunden: set[int] = set()
        for key, value in obj.items():
            if key == "herkunft_id":
                if value is not None:
                    gefunden.add(int(value))
            else:
                gefunden |= _herkunft_ids(value)
        return gefunden
    if isinstance(obj, (list, tuple)):
        return set().union(*(_herkunft_ids(x) for x in obj)) if obj else set()
    return set()


def _spenden_jahre(vorlagen: list[dict]) -> list[dict]:
    """Die Jahresreihe aus den Vorlagen — im Backend, nicht in der Tabelle.

    Gespeichert ist je Vorlage eine Zeile; die Jahressumme daraus zu bilden
    ist billig und hält die Tabelle frei von einer abgeleiteten Größe, die bei
    jedem Lauf neu stimmen müsste."""
    years: dict[int, dict] = {}
    for v in vorlagen:
        e = years.setdefault(v["year"], {"year": v["year"], "amount": 0.0, "vorlagen": 0,
                                         "rat": 0, "verwaltungsausschuss": 0})
        e["amount"] += v["amount"]
        e["vorlagen"] += 1
        if v.get("committee") == "Rat":
            e["rat"] += 1
        elif v.get("committee") == "Verwaltungsausschuss":
            e["verwaltungsausschuss"] += 1
    for e in years.values():
        e["amount"] = round(e["amount"], 2)
    return [years[j] for j in sorted(years)]


@router.get("/budget/journey")
def haushalt_weg(
    year: int | None = None,
    store: CouncilStore = Depends(get_council_store),
) -> BudgetPath:
    """Der Weg eines Haushalts durch den Rat — wann welche Station war.

    Anders als der Rest des Haushalts-Bereichs kommt hier nichts aus einem
    Finanzdokument, sondern alles aus den Ratsdaten: Beratungsfolge,
    Tagesordnung und Protokoll-Beschluss. Je Haushaltsjahr eine ``round`` mit
    ``einbringung``, ``fachausschuesse`` (Zeitraum und Gremien) und
    ``stationen`` bis zur Entscheidung im Rat; jede Station trägt ``ksinr``
    und ``top``, ist also auf ihre Sitzung verlinkbar.

    **Ohne ``year`` kommen alle Jahrgänge.** Das ist Absicht: Die Aussage
    dieser Seite liegt nicht im einzelnen Jahr, sondern in der Streuung — dass
    der Entwurf verlässlich im Oktober kommt, die Entscheidung aber zwischen
    Dezember und Februar wandert, sieht man erst über acht Jahrgänge. Eine
    Seite, die das behaupten will, braucht sie alle gleichzeitig; ein
    Jahres-Umschalter, der je Klick nachlädt, wäre acht Anfragen für 30 Zeilen.
    ``year`` grenzt trotzdem ein, wenn jemand nur eine Runde braucht.

    Was hier **nicht** steht: die Termine der laufenden Runde.
    ``council_scheduled_sessions`` kennt keine Tagesordnung — wir können nicht
    sagen, welche der kommenden Sitzungen die Haushaltssitzung wird, und raten
    es auch nicht."""
    # Je `year` einmal je Datenstand (app/response_cache.py).
    return response_cache.cached("council.budget_journey", [store],
                                 lambda: {"rounds": store.haushalt_weg(year)},
                                 key=year, maxsize=16)


@router.get("/budget/debate")
def haushalt_streit(
    year: int | None = None,
    texts: Annotated[str | None, Query(pattern=r"^(\d{4}|latest)$")] = None,
    store: CouncilStore = Depends(get_council_store),
) -> BudgetDispute:
    """Der Streit ums Geld — die Auseinandersetzung um jeden Haushaltsjahrgang.

    Je Haushaltsjahr eine ``round`` mit ihren Stationen (Finanzausschuss und
    Rat), und je Station die Änderungslisten, die Debatte und die
    Schlussabstimmung. Alles kommt aus den Ratsdaten: Beschlusszeilen,
    Anwesenheitsliste und Protokoll-Volltext derselben Sitzung.

    **Ohne ``year`` kommen alle Jahrgänge** — wie bei ``/haushalt/weg``, und
    aus demselben Grund: Dass sich die Mehrheiten verschieben, sieht man erst
    über die Jahre. Die Antwort ist entsprechend groß (rund ein halbes MB);
    bis 11/2026 lud die Seite sie einmal und schaltete danach ohne Netz
    zwischen den Jahrgängen um — heute fragt sie mit ``texts`` (s. u.).

    Was hier **nicht** steht: der Inhalt der Änderungslisten — den liefert
    seit 08/2026 ``/haushalt/aenderungslisten`` (direkt darunter), Position
    für Position aus den gelesenen EHH-Dokumenten. Hier bleibt die
    Verfahrens-Ebene: **wer** was einbrachte und **ob** es durchkam.

    ``texts`` (ein Jahr oder ``latest``; ein Jahr ohne Runde gilt als
    ``latest``) behält den Wortlaut nur für diesen Jahrgang. In allen anderen
    stehen die Wortbeiträge weiter da — Name, Fraktion, Rolle, also alles,
    was die Seite über die Jahre zählt —, nur ``text`` ist ``null``. Die
    Seite zeigt ohnehin einen Jahrgang; die Texte waren 395 der 450 KB
    (gzip 20 statt 130 KB). Beim Jahrgangswechsel holt sie den nächsten.
    Ohne ``texts`` kommt alles wie bisher."""
    rounds = store.haushalt_streit(year)
    if texts is None:
        return {"rounds": rounds}
    years = {r["year"] for r in rounds}
    target = int(texts) if texts != "latest" and int(texts) in years else max(years, default=None)
    # Neue Objekte statt die Runden zu verändern — der Store hält ein
    # Gedächtnis (`haushaltsdebatte`), dessen Fassung vollständig bleiben muss.
    return {"rounds": [
        r if r["year"] == target else {**r, "stationen": [
            {**st, "debatte": [{**b, "text": None} for b in st["debatte"]]}
            for st in r["stationen"]]}
        for r in rounds]}


_AMENDMENT_PARTS = ("rows", "totals", "cash_budget_rows", "cash_budget_totals")


@router.get("/budget/amendment-lists")
def haushalt_aenderungslisten(
    fields: Annotated[str | None, Query(pattern=r"^[a-z_]+(,[a-z_]+)*$")] = None,
    budget_year: Annotated[int | None, Query(ge=1900, le=2999)] = None,
    store: CouncilStore = Depends(get_council_store),
) -> BudgetAmendmentLists:
    """Der Inhalt der Änderungslisten — die Ebene unter ``/haushalt/streit``.

    Dort steht, WER eine Liste einbrachte und ob sie durchkam; hier steht,
    was drinstand: je Dokument (Verw. I–III und die Beschluss-Datei des
    Finanzausschusses) die Einzelpositionen samt der „Zusammenstellung der
    Veränderungen", gegen die jede Positionsliste beim Einlesen bewiesen
    wurde (``council/aenderungslisten.py``).

    - ``rows``: NUR die Positionen des Haushaltsjahrgangs selbst
      (``year == budget_year``). Dieselbe Maßnahme steht im Dokument je
      Finanzplanungsjahr noch einmal — für die Streit-Erzählung zählt das
      Jahr, um das gestritten wurde; die Folgejahre stecken kompakt in den
      Summen. ``author`` trägt, WER die Position vorschlug — gefüllt nur
      beim Jahrgang 2021, dessen Beschluss-Datei als einzige eine Spalte
      „Vorschlag von“ führt; sonst ``null``.
    - ``totals``: die Zusammenstellungen ALLER Planjahre, inklusive der
      Zeilen, die es nur dort gibt: die politisch beschlossene Änderung mit
      Urheber-Label („SPD/CDU/FDP …“) aus den AFB-Dateien — der einzige
      digitale Beleg der Fraktionslisten, die selbst Tischvorlagen blieben.
    - ``cash_budget_rows``/``cash_budget_totals``: dasselbe für den FINANZhaushalt
      (``council/aenderungslisten_fhh.py``) — also für das, was tatsächlich
      fließt und vor allem investiert wird. Getrennte Schlüssel statt einer
      gemeinsamen Liste mit Marke: Die Zeilen haben eine andere Form (fünf
      Betragsspalten statt zwei, dazu ``product`` mit dem Investitionscode),
      und eine gemeinsame Liste wäre auf jeder Seite zur Hälfte leer.
    - ``herkunft``: je ``herkunft_id`` das Papier, aus dem eine Zeile stammt —
      für beide Haushalte gemeinsam.

    ``fields`` (kommagetrennt aus ``rows``, ``totals``, ``cash_budget_rows``,
    ``cash_budget_totals``) liefert nur diese Teile; die übrigen Schlüssel
    bleiben als leere Listen stehen, ``provenance`` trägt nur, worauf die
    gelieferten Zeilen zeigen. Das Labor braucht für seinen Maßstab allein die
    Summen (``fields=totals``: 56 statt 554 KB). Ohne ``fields`` kommt alles
    wie bisher.

    ``budget_year`` schneidet alle vier Teile auf einen Haushaltsjahrgang —
    ``/haushalt/mitreden`` zeigt die Listen nur des gewählten Jahrgangs und
    holt seit 12/2026 nur ihn (der ganze Bestand waren 567 KB im HTML).
    """
    parts = set(_AMENDMENT_PARTS) if fields is None else set(fields.split(","))
    if unknown := parts - set(_AMENDMENT_PARTS):
        raise HTTPException(400, f"fields kennt nur {', '.join(_AMENDMENT_PARTS)}: "
                                 f"{', '.join(sorted(unknown))}")
    empty: dict = {"zeilen": [], "summen": []}
    d = store.get_haushalt_aenderungen(budget_year) if parts & {"rows", "totals"} else empty
    f = (store.get_haushalt_aenderungen_fhh(budget_year)
         if parts & {"cash_budget_rows", "cash_budget_totals"} else empty)
    zeilen = ([z for z in d["zeilen"] if z["year"] == z["budget_year"]]
              if "rows" in parts else [])
    fhh_zeilen = ([z for z in f["zeilen"] if z["year"] == z["budget_year"]]
                  if "cash_budget_rows" in parts else [])
    totals = d["summen"] if "totals" in parts else []
    cash_totals = f["summen"] if "cash_budget_totals" in parts else []
    ids = sorted({z["herkunft_id"] for z in zeilen + fhh_zeilen
                  if z["herkunft_id"] is not None}
                 | {s["herkunft_id"] for s in totals + cash_totals
                    if s["herkunft_id"] is not None})
    return {"rows": zeilen, "totals": totals,
            "cash_budget_rows": fhh_zeilen, "cash_budget_totals": cash_totals,
            "provenance": {str(h["id"]): h for h in store.get_herkunft(ids)}}


# Ohne Anmeldung lesbar (s. `decision_detail`) — die Beschluss-Seite zieht die
# Sitzung nach, um Gremium und Datum zu benennen.
@router.get("/session/{ksinr}")
def session_detail(
    ksinr: int,
    store: CouncilStore = Depends(get_council_store),
) -> SessionDetail:
    session = store.get_session(ksinr)
    if not session:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "Sitzung nicht gefunden.")
    session["agenda_items"] = store.agenda_items(ksinr)
    # Past sessions may have a parsed protocol → enrich with decisions + attendance.
    session["decisions"] = store.session_decisions(ksinr, session["agenda_items"])
    session["attendance"] = store.public_attendance(store.get_attendance(ksinr))
    session["has_protocol"] = store.has_protocol(ksinr)
    # Vorläufige Ergebnisse aus der O1-Videoaufzeichnung (council/videos.py) —
    # die Brücke, bis das Protokoll kommt. Das Frontend zeigt sie nur, solange
    # die Sitzung kein Protokoll hat (web/frontend/lib/ergebnisse.ts); hier
    # kommen sie immer mit, damit der Wechsel eine reine Anzeigefrage bleibt.
    session["video_results"] = store.get_video_results(ksinr)
    # Was die Sitzungsleitung live an der Tagesordnung geändert hat („10.6
    # ist abgesetzt“, council/live_agenda.py) — in derselben Form, für die
    # Punkte, zu denen Mitschnitt und Aufzeichnung noch nichts sagen.
    session["video_results"] += live_agenda.als_videoergebnisse(
        store.live_agenda_changes(ksinr), session["video_results"])
    if features.an("sitzungsbericht") and not session["has_protocol"]:
        report = store.get_session_report(ksinr)
        for item in session["agenda_items"]:
            text = session_report.item_text(report, item["item_number"]) if item["is_public"] else None
            if text:
                item["report_text"] = text
    session["url"] = _ratsinfo_url(ksinr)
    # „Zuletzt geändert" (Tims Wunsch 18.08.): Die Push zur Änderungsmeldung
    # sagt nur noch den Satz — die Einzelheiten stehen hier, aus der Chronik.
    session["agenda_changes"] = _agenda_aenderungen(store, ksinr, session["agenda_items"])
    # When the live window closes — as in the lists: without it a committee
    # stayed LIVE on its own page while the Rat was already meeting.
    _stamp_live_windows([session], store)
    # Live-Stand aus der Übertragung — die Tagesordnung hebt damit den
    # laufenden Punkt hervor (und sagt nach der Sitzung, dass sie vorbei ist).
    live_state = store.get_live_state(ksinr)
    if live_state:
        session["live_state"] = live_state
    # „Kurs der Sitzung" (Plan Sitzungsseite, Schritt 1): Etappen, Art,
    # Piktogramm, „wichtig" und „schon vertagt" je Punkt. Ein Zusatz — fällt
    # er aus, bleibt die Seite mit der Tagesordnung von oben stehen.
    try:
        course = store.session_course(ksinr, outlook=features.an("sitzung-vorbereitung"))
    except Exception:  # noqa: BLE001 — Zusatz, nie 500 der Sitzung
        _log.exception("session_course fehlgeschlagen für %s", ksinr)
        course = None
    if course:
        session["course"] = course
    # Fachwörter am Wort (council/seitenbegriffe.py): je Begriff die erste
    # Karte, die ihn nennt. Ein Zusatz wie der Kurs.
    try:
        from council import seitenbegriffe  # noqa: PLC0415
        aus_vorlagen = (store.template_terms_for([(p.get("template_number") or "").strip()
                                                  for p in session["agenda_items"]])
                        if features.an("begriffe-aus-vorlage") else None)
        begriffe = seitenbegriffe.session_terms(session, aus_vorlagen)
        if begriffe:
            session["terms"] = begriffe
    except Exception:  # noqa: BLE001 — Zusatz, nie 500 der Sitzung
        _log.exception("Begriffe fehlgeschlagen für Sitzung %s", ksinr)
    return session


# Öffentlich wie die Sitzung (Plan Sitzungsseite, Schritt 4): Wer einen Punkt
# weiterreicht, schickt den Link an Leute ohne Konto.
@router.get("/session/{ksinr}/item")
def session_item(
    ksinr: int,
    background: BackgroundTasks,
    nr: str = Query(..., min_length=1, max_length=20),
    store: CouncilStore = Depends(get_council_store),
    user: dict | None = Depends(optional_user),
) -> SessionItemDetail:
    punkt = store.session_item(ksinr, nr, outlook=features.an("sitzung-vorbereitung"))
    if not punkt:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "Tagesordnungspunkt nicht gefunden.")
    # The provisional result, as on the session page — only until the minutes
    # are there (lib/ergebnisse.ts holds the same rule for the session).
    if not punkt["has_protocol"]:
        try:
            treffer = store.preliminary_result(ksinr, punkt["item"]["item_number"])
            if treffer:
                punkt["video_result"] = treffer
            if features.an("sitzungsbericht"):
                text = session_report.item_text(store.get_session_report(ksinr), punkt["item"]["item_number"])
                if text:
                    punkt["report"] = session_report.party_parts(text)
        except Exception:  # noqa: BLE001 — Zusatz, nie ein 500er der Punkt-Seite
            _log.exception("Vorläufiges Ergebnis fehlgeschlagen für %s %s", ksinr, nr)
    # „Aus den Unterlagen": das belegte Dossier (council/template_dossier.py).
    # Fehlt es, holt ein angemeldeter Besuch es im Hintergrund nach — mit
    # Tagesdeckel und Sperre; die Seite zeigt solange die Felder ohne Modell.
    if features.an("aus-den-unterlagen"):
        try:
            dossier = store.item_dossier_view(ksinr, punkt["item"]["item_number"])
            if dossier and punkt["course_item"].get("next_stops"):
                dossier = without_known_stops(dossier, punkt["course_item"]["next_stops"])
            if dossier:
                punkt["dossier"] = dossier
            elif user is not None and (punkt["item"].get("template_number") or "").strip():
                from council import template_dossier as td
                settings = get_settings()
                background.add_task(td.im_hintergrund, lambda: CouncilStore(settings.council_db, einmal=True),
                                    punkt["item"]["template_number"].strip())
        except Exception:  # noqa: BLE001 — Zusatz, nie ein 500er der Punkt-Seite
            _log.exception("Dossier fehlgeschlagen für %s %s", ksinr, nr)
    if features.an("sitzung-vorbereitung") and features.an("themenseiten"):
        try:
            from council import themenakten  # noqa: PLC0415
            akte = themenakten.dossier_link_for_title(store, punkt["item"].get("title"))
            if akte:
                punkt["themenakte"] = akte
        except Exception:  # noqa: BLE001 — Zusatz, nie ein 500er der Punkt-Seite
            _log.exception("Themenseite fehlgeschlagen für %s %s", ksinr, nr)
    if features.an("aenderungsantraege"):
        try:
            antraege = store.item_amendments(ksinr, punkt["item"]["item_number"])
            if antraege:
                punkt["amendments"] = antraege
        except Exception:  # noqa: BLE001 — Zusatz, nie ein 500er der Punkt-Seite
            _log.exception("Anträge fehlgeschlagen für %s %s", ksinr, nr)
    if features.an("punkt-argumente"):
        try:
            args = store.item_arguments_view(ksinr, nr, _person_pages(store))
            if args:
                punkt["arguments"] = args
        except Exception:  # noqa: BLE001 — Zusatz, nie ein 500er der Punkt-Seite
            _log.exception("Argumente fehlgeschlagen für %s %s", ksinr, nr)
    if features.an("wahlprogramm-am-punkt") and (tn := (punkt["item"].get("template_number") or "").strip()):
        try:
            from council import programm_bezug  # noqa: PLC0415
            gespeichert = store.program_stances(tn)
            sicht = programm_bezug.item_view(gespeichert["payload"]) if gespeichert and gespeichert["status"] == "ok" else None
            if sicht:
                punkt["program_stances"] = sicht
        except Exception:  # noqa: BLE001 — Zusatz, nie ein 500er der Punkt-Seite
            _log.exception("Wahlprogramme fehlgeschlagen für %s %s", ksinr, nr)
    if features.an("punkt-umfeld"):
        try:
            from council import punkt_umfeld  # noqa: PLC0415
            umfeld = punkt_umfeld.item_surroundings(store, punkt)
            if umfeld:
                punkt["surroundings"] = umfeld
        except Exception:  # noqa: BLE001 — Zusatz, nie ein 500er der Punkt-Seite
            _log.exception("Umfeld fehlgeschlagen für %s %s", ksinr, nr)
    if features.an("haushaltsentwurf-befunde"):
        try:
            befunde = store.item_budget_findings(ksinr, nr)
            if befunde:
                punkt["budget_findings"] = befunde
        except Exception:  # noqa: BLE001 — Zusatz, nie ein 500er der Punkt-Seite
            _log.exception("Haushalts-Befunde fehlgeschlagen für %s %s", ksinr, nr)
    if features.an("haushalt-am-punkt"):
        try:
            from council import punkt_haushalt  # noqa: PLC0415
            haushalt = punkt_haushalt.item_budget_context(
                store, punkt, store.get_vorlage_by_nr(punkt["item"].get("template_number") or ""),
                outlook=features.an("sitzung-vorbereitung"))
            if haushalt:
                punkt["budget_context"] = haushalt
        except Exception:  # noqa: BLE001 — Zusatz, nie ein 500er der Punkt-Seite
            _log.exception("Haushalt am Punkt fehlgeschlagen für %s %s", ksinr, nr)
    try:
        from council import seitenbegriffe  # noqa: PLC0415
        aus_vorlage = None
        if features.an("begriffe-aus-vorlage") and (tn := (punkt["item"].get("template_number") or "").strip()):
            gespeichert = store.template_terms(tn)
            if gespeichert and gespeichert["status"] == "ok":
                aus_vorlage = (gespeichert["payload"] or {}).get("terms")
        begriffe = seitenbegriffe.item_terms(punkt, aus_vorlage)
        if begriffe:
            punkt["terms"] = begriffe
    except Exception:  # noqa: BLE001 — Zusatz, nie ein 500er der Punkt-Seite
        _log.exception("Begriffe fehlgeschlagen für %s %s", ksinr, nr)
    return punkt


# Vorschlagsfragen unter „Frag den Rat“ (Schalter `vorschlagsfragen`,
# council/vorschlagsfragen.py). Erzeugt nur für angemeldete Konten — sonst
# könnte ein Crawler jede Seite einmal bezahlen lassen; ohne Konto gibt es,
# was schon gespeichert ist.
@router.get("/page-questions")
def page_questions(
    request: Request,
    ksinr: int | None = Query(None),
    nr: str | None = Query(None, min_length=1, max_length=20),
    decision_id: int | None = Query(None),
    store: CouncilStore = Depends(get_council_store),
    user: dict | None = Depends(optional_user),
) -> PageQuestions:
    from council import vorschlagsfragen as vf  # noqa: PLC0415

    leer: PageQuestions = {"questions": []}
    if not features.an("vorschlagsfragen"):
        return leer
    if decision_id is not None:
        d = store.get_decision(decision_id)
        if not d:
            raise HTTPException(status.HTTP_404_NOT_FOUND, "Beschluss nicht gefunden.")
        key = f"decision:{decision_id}"
        material = vf.decision_material(d, store.get_vorlage_by_nr(d.get("template_number") or ""))
    elif ksinr is not None and nr:
        punkt = store.session_item(ksinr, nr)
        if not punkt:
            raise HTTPException(status.HTTP_404_NOT_FOUND, "Tagesordnungspunkt nicht gefunden.")
        # Der Schlüssel aus den Daten, nicht aus der Anfrage: „Ö 9" und
        # „ Ö 9 " träfen sonst denselben Punkt unter zwei Schlüsseln und
        # zahlten zweimal.
        key = f"item:{ksinr}|{punkt['item']['item_number']}"
        material = vf.item_material(
            punkt, store.get_vorlage_by_nr(punkt["item"].get("template_number") or ""),
            store.dossier_lines(ksinr, punkt["item"]["item_number"]) if features.an("aus-den-unterlagen") else None)
    else:
        raise HTTPException(status.HTTP_422_UNPROCESSABLE_ENTITY, "ksinr und nr oder decision_id angeben.")
    gespeichert = store.page_questions(key)
    if gespeichert and gespeichert["sources_hash"] == vf.sources_hash(material):
        return {"questions": gespeichert["questions"]}
    if user is None:
        return leer
    if not user.get("limits_unlocked"):
        try:
            page_questions_limiter.check(request, subject=user["id"])
        except HTTPException:
            return leer  # die festen Fragen statt eines Fehlers
    return {"questions": vf.questions_for(store, key, material) or []}


def _agenda_aenderungen(store: CouncilStore, ksinr: int, aktuell: list[dict]) -> list[dict]:
    from council.agenda_diff import diff_satz, diff_zeilen

    out: list[dict] = []
    try:
        for c in store.agenda_changes(ksinr, limit=3):
            # Today's agenda gives each line its target: the item to jump to
            # and the new attachments to open.
            zeilen = diff_zeilen(c["diff"], aktuell)
            if zeilen:
                out.append({"changed_at": c["changed_at"],
                            "satz": diff_satz(c["diff"]), "zeilen": zeilen})
    except Exception:  # noqa: BLE001 — Chronik ist Zusatz, nie 404/500 der Sitzung
        _log.exception("agenda_aenderungen fehlgeschlagen für %s", ksinr)
    return out


def _search_by_matter(
    store: CouncilStore, find_ids: Callable[[], list[int]], *, everything: bool = False,
    narrowed: bool, sort: str, limit: int, offset: int,
) -> tuple[int, int, list[dict], dict[int, list[DecisionStation]]]:
    """The decisions a search found, as matters (``council/decision_groups.py``):
    ``(number of decisions, number of matters, the row that speaks for each on
    this page, the stations of each by the id of that row)``.

    ``everything``: neither words nor filters. That page is the same for
    everyone and the only one that sorts the whole holding, so it is kept."""
    def page() -> tuple[int, int, list[decision_groups.Hit]]:
        grouping = response_cache.cached(
            "council.decision_groups", [store],
            lambda: decision_groups.build(store.decision_group_rows()), maxsize=1, per_day=False)
        ids = find_ids()
        return len(ids), *decision_groups.page(grouping, ids, narrowed=narrowed, sort=sort,
                                               limit=limit, offset=offset)

    total, matters, hits = (response_cache.cached(
        "council.all_matters", [store], page, key=(sort, limit, offset), maxsize=64)
        if everything else page())
    stations: dict[int, list[DecisionStation]] = {
        hit.lead: [{"id": s.id, "committee": s.committee, "session_date": s.session_date,
                    "item_number": s.item_number, "outcome": s.outcome, "matched": matched}
                   for s, matched in hit.stations]
        for hit in hits}
    return total, matters, store.decision_rows([hit.lead for hit in hits]), stations


def _topic_page_first(
    store: CouncilStore, query: str, topics: list[PublicSearchTopic],
) -> tuple[SearchTopicPage | None, list[PublicSearchTopic]]:
    """The curated topic page the words mean (without the renderer it has no
    picture), and the other topics without that page and its namesake."""
    from council import themenakten as _themenakten
    page = cast("SearchTopicPage | None", _themenakten.page_for_search(store, query))
    if page is None:
        return None, topics
    if not page_images.available():
        page["image"] = None
    own = (page["slug"], page["name"].casefold())
    return page, [t for t in topics if t["slug"] != own[0] and t["name"].casefold() != own[1]]


_SEARCH_RECENT_LOCK = threading.Lock()
_SEARCH_RECENT: dict[tuple[str, int], tuple[str, float]] = {}
_SEARCH_DEDUPE_WINDOW_S = 15.0


def _record_search_activity(
    ratslotse: Store,
    user_id: int,
    query: str,
    *,
    offset: int = 0,
    preview: bool = False,
    client: str = "web",
) -> None:
    """Zählt echte Suchabsichten statt Live-Tipp-Vorschauen oder Blättern.

    - Befehls-Palette (⌘K) markiert Live-Vorschauen mit ``preview=True``.
    - Blättern (``offset > 0``) ist dieselbe Suche.
    - Schnelle Tipp-Präfixe („Flie“ → „Flieger“ → „Fliegerhorst“) oder
      identische Abfragen desselben Kontos binnen 15 s zählen genau einmal.
    """
    norm = " ".join((query or "").split()).lower()
    if not norm or preview or offset > 0:
        return
    now = time.monotonic()
    key = (str(getattr(ratslotse, "path", "")), user_id)
    with _SEARCH_RECENT_LOCK:
        prev = _SEARCH_RECENT.get(key)
        if prev is not None:
            prev_q, prev_t = prev
            if (now - prev_t) < _SEARCH_DEDUPE_WINDOW_S and (
                norm == prev_q or norm.startswith(prev_q) or prev_q.startswith(norm)
            ):
                _SEARCH_RECENT[key] = (norm, now)
                return
        if len(_SEARCH_RECENT) > 512:
            cutoff = now - _SEARCH_DEDUPE_WINDOW_S
            for k in [uid for uid, (_q, ts) in _SEARCH_RECENT.items() if ts < cutoff]:
                _SEARCH_RECENT.pop(k, None)
        _SEARCH_RECENT[key] = (norm, now)
    ratslotse.record_activity(user_id, "search", client)


@router.get("/decisions")
def decisions(
    request: Request,
    q: str = "",
    committee: str = "",
    outcome: str = Query("", pattern="^(|accepted|rejected|postponed|noted|no_decision|settled)$"),
    faction: str = "",
    date_from: str = "",
    date_to: str = "",
    kind: str = Query("", pattern="^(|decision|subvote)$"),
    category: str = Query("", pattern="^(|vote|report)$"),
    sort: str = Query("date_desc", pattern="^(date_desc|date_asc|faction|importance|interest)$"),
    field: str = "",
    party: str = "",
    district: str = Query("", max_length=100),
    location: str = Query("", max_length=120),
    # Design 23a: Standard blendet Änderungsanträge (subvotes) aus der Trefferliste
    # aus — sie hängen als Kontext am Ursprungsbeschluss. Rechercheure können sie
    # per Filter „Änderungsanträge einzeln zeigen" wieder einblenden.
    include_subvotes: bool = Query(False),
    # Design 28a/S4: Auf die Treffer EINES eigenen Themas einschränken. Damit
    # ersetzt die richtige Suchseite (Filter, Sortierung, Seiten, teilbare URL)
    # den früheren Trefferdialog, der nichts davon konnte.
    topic: int | None = Query(None, ge=1),
    # "matter": one entry per matter instead of one per committee; `limit` and
    # `offset` then count matters. Without it the answer is as before (iOS).
    group: str = Query("", pattern="^(|matter)$"),
    limit: int = Query(50, ge=1, le=200),
    offset: int = Query(0, ge=0),
    preview: bool = Query(False),
    user: dict = Depends(require_active),
    store: CouncilStore = Depends(get_council_store),
    ratslotse: Store = Depends(get_store),
) -> DecisionList:
    if district:
        place = store.resolve_place(district)
        if not place:
            raise HTTPException(status.HTTP_400_BAD_REQUEST, "Unbekannter Ort.")
        district = place.id
    location_row = store.location_by_slug(location) if location else None
    if location and not location_row:
        raise HTTPException(status.HTTP_400_BAD_REQUEST, "Unbekannter Beschlussort.")
    # Design 20a: die Beschluss-Suche zählt fürs Admin-Panel (Block
    # `features.suche`). Gezählt wird eine echte Suchabsicht — keine ⌘K-Vorschau
    # (`preview=True`), kein Blättern (`offset > 0`) und keine Tipp-Präfix-Kette.
    if q.strip():
        _record_search_activity(
            ratslotse, user["id"], q, offset=offset, preview=preview,
            client=client_kind(request),
        )
    only_ids: list[int] | None = None
    if topic is not None:
        # Nur eigene Themen — sonst ließe sich über eine fremde id deren
        # Trefferliste abfragen.
        if not ratslotse.get_topic_for_owner(user["id"], topic):
            raise HTTPException(status.HTTP_404_NOT_FOUND, "Thema nicht gefunden.")
        only_ids = [m["decision_id"] for m in ratslotse.get_topic_decision_matches(topic)]
    # A filter chooses among the stations of a matter; words and an own topic
    # mean the matter itself.
    filtered = bool(committee or outcome or faction or date_from or date_to or kind or category
                    or field or party or district or location)
    matters_total: int | None = None
    stations: dict[int, list[DecisionStation]] = {}
    if group == "matter":
        total, matters_total, rows, stations = _search_by_matter(
            store, lambda: store.matching_decision_ids(
                q, committee, outcome, faction, date_from, date_to, kind, category, field, party,
                include_subvotes=include_subvotes, only_ids=only_ids, district=district,
                location_slug=location),
            everything=not (q.strip() or filtered or topic or include_subvotes),
            narrowed=filtered, sort=sort, limit=limit, offset=offset)
    else:
        total = store.count_decisions(
            q, committee, outcome, faction, date_from, date_to, kind, category, field, party,
            include_subvotes=include_subvotes, only_ids=only_ids, district=district,
            location_slug=location,
        )
        rows = store.search_decisions(q, committee, outcome, faction, date_from, date_to, kind, category,
                                      sort=sort, field=field, party=party, limit=limit, offset=offset,
                                      include_subvotes=include_subvotes, only_ids=only_ids,
                                      district=district, location_slug=location)
    location_matches = store.location_matches_for_decisions(
        [row["id"] for row in rows], district=district, location_slug=location
    )
    # Design 23a: je Beschluss die kompakte Änderungsantrags-Zusammenfassung
    # anhängen (Anzahl · Fraktion · Ergebnis) für die Karten-Unterzeile.
    pairs = [(r["ksinr"], r["item_number"]) for r in rows
             if r.get("kind") == "decision" and r.get("item_number")]
    summaries = store.subvote_summaries(pairs)
    for r in rows:
        if district or location:
            r["location_matches"] = location_matches.get(r["id"], [])
        s = summaries.get((r.get("ksinr"), r.get("item_number")))
        if s:
            r["subvote_summary"] = s
        if r["id"] in stations:
            r["stations"] = stations[r["id"]]
    out: DecisionList = {"total": total, "decisions": rows}
    if matters_total is not None:
        out["matters_total"] = matters_total
    if q.strip() and category in ("vote", "report"):
        other_cat = "report" if category == "vote" else "vote"
        other_total = store.count_decisions(
            q, committee, "", faction, date_from, date_to, kind, other_cat, field, party,
            include_subvotes=include_subvotes, only_ids=only_ids, district=district,
            location_slug=location,
        )
        if other_total:
            out["other_category_total"] = other_total
    if total and q.strip() and (" " not in q.strip() or with_umlauts(q) != q):
        # Which spelling was searched in the end: a typo ("Flierghorst") or a
        # word typed without umlauts ("Caecilienbruecke").
        *_, corrected = store._resolve_search(  # noqa: SLF001
            q, committee, outcome, faction, date_from, date_to, kind, category, field, party,
            include_subvotes=include_subvotes, only_ids=only_ids, district=district,
            location_slug=location)
        if corrected:
            out["corrected_query"] = corrected
    # "Alexanderstraße" is a page of its own before it is 147 hits. Only for the
    # words themselves: whoever filters is already past the overview.
    if q.strip() and offset == 0 and not preview and not (filtered or topic):
        words = store.street_split(keywords_of_question(out.get("corrected_query") or q))
        hits = _topics_by_name(store, words, limit=2, at_least=2)
        # The topic called exactly that is what was meant; next to it
        # "Schulzentrum Alexanderstraße" is only in the way.
        if hits and hits[0]["name"].casefold() == words.casefold():
            hits = hits[:1]
        out["topics"] = cast(list[PublicSearchTopic], hits)
        if group:
            out["topic_page"], out["topics"] = _topic_page_first(store, words, out["topics"])
    return out


def _eigene_rueckmeldungen(cities: CitiesStore, user: dict | None) -> dict[str, str]:
    """Was DIESES Konto zu den Urteilen gesagt hat — einmal je Request.

    Ohne Konto leer: Die Liste ist öffentlich, der Rückkanal nicht. Eine
    Rückmeldung ohne Konto ließe sich nicht zählen, und ein Maßstab, den ein
    Mensch beliebig oft bedienen kann, ist keiner.
    """
    if not user:
        return {}
    ann, ver = CitiesStore.IDEEN_FIT
    return cities.feedback_by_paper(ann, ver, int(user["id"]))


def _papier_kennung(roh: str) -> str:
    """Die Vorlagen-Kennung aus dem Pfad, so wie der Speicher sie führt.

    Die Kennungen der OParl-Städte SIND Adressen (``https://…/papers/1``).
    Die App bis Build 3.0 setzte sie roh in den Pfad; aus ``https://`` wurde
    unterwegs ``https:/`` (ein Doppel-Schrägstrich übersteht Proxy und
    Weiterleitung nicht), und jede Rückmeldung endete mit „unbekannte
    Vorlage". Die ausgelieferten Builds kommen so weiter an — der neue
    kodiert die Kennung vollständig.
    """
    return re.sub(r"^(https?):/+(?=[^/])", r"\1://", roh)


class CitiesFeedbackBody(BaseModel):
    """Rückmeldung zu einem Urteil des Städtevergleichs — im KÖRPER.

    Bis 10/2026 kam ``note`` als Query-Parameter: Freitext einer Person in
    der URL, und damit in jedem Zugriffsprotokoll von Proxy und Server. Die
    ausgelieferten Clients schicken nur ``verdict`` (und ``id``) in der Query
    und gar keine Notiz; das bleibt angenommen, eine Notiz gibt es nur noch
    hier."""
    verdict: str | None = Field(default=None, pattern="^(right|wrong)$")
    note: str | None = Field(default=None, max_length=500)
    #: Nur für ``/cities/movements/feedback``: die Gruppen-Kennung.
    id: int | None = None


def _feedback_werte(body: CitiesFeedbackBody | None, verdict: str | None) -> tuple[str, str | None]:
    """Urteil und Notiz aus Körper oder (für ausgelieferte Clients) Query."""
    verdict = (body.verdict if body and body.verdict else None) or verdict
    if verdict not in ("right", "wrong"):
        raise HTTPException(400, "verdict muss 'right' oder 'wrong' sein")
    note = ((body.note if body else None) or "").strip()[:500] or None
    return verdict, note


@router.post("/cities/movements/feedback")
def cities_movement_feedback(
    request: Request,
    body: CitiesFeedbackBody | None = None,
    id: int | None = None,
    verdict: str | None = None,
    user: dict = Depends(require_active),
    cities: CitiesStore = Depends(get_cities_store),
) -> FeedbackAck:
    """„Stimmt" oder „stimmt nicht" zum Urteil über Oldenburg JE IDEE.

    Derselbe Rückkanal wie an der Einzelkarte, nur am Urteil ``idea_fit``
    (``object_kind='cluster'``) — die Tabelle ``feedback`` kennt die Art
    schon. Die Antwort trägt die Gruppen-Kennung als ``paper_id``, damit die
    Form dieselbe bleibt.
    """
    from council.cities.clusters import CLUSTER_VERSION

    cities_feedback_limiter.check(request, subject=user["id"])
    verdict, note = _feedback_werte(body, verdict)
    id = (body.id if body and body.id is not None else None) or id
    if id is None:
        raise HTTPException(400, "id fehlt")
    if not cities.idea_group(EMBED_MODEL_FUER_SUCHE, CLUSTER_VERSION, id):
        raise HTTPException(404, "unbekannte Bewegung")
    ann, ver = CitiesStore.IDEEN_IDEA_FIT
    cities.put_feedback("cluster", f"{CLUSTER_VERSION}:{id}", ann, ver, int(user["id"]),
                        verdict, note)
    return {"paper_id": f"{CLUSTER_VERSION}:{id}", "verdict": verdict}


@router.post("/cities/ideas/{paper_id:path}/feedback")
def cities_idea_feedback(
    request: Request,
    paper_id: str,
    body: CitiesFeedbackBody | None = None,
    verdict: str | None = None,
    user: dict = Depends(require_active),
    cities: CitiesStore = Depends(get_cities_store),
) -> FeedbackAck:
    """„Stimmt" oder „stimmt nicht" zu einem Urteil — ein Klick an der Karte.

    **Warum das der billigste Maßstab ist, den es gibt.** Jedes Urteil des
    Städtevergleichs wird gegen vierzig Fälle gemessen, die EIN Mensch an
    einem Tag beurteilt hat — und in vier von sieben Pull Requests war genau
    dieser Maßstab der Fehler, nicht das Modell. Vierhundert Rückmeldungen von
    zwei Ratsmitgliedern wären ein besserer, und sie kosten niemanden Arbeit.

    **Nur angemeldet**, und das ist keine Hürde, sondern der Punkt: Eine
    Rückmeldung ohne Konto ließe sich nicht zählen (ein Mensch, viele
    Stimmen), und der Maßstab wäre wieder wertlos. **Und nur aktiv**
    (``require_active``): ein gesperrtes oder unbestätigtes Konto schreibt
    hier so wenig wie anderswo; die Bremse zählt je Konto.

    Die FASSUNG des Annotators geht in den Schlüssel: „Das Urteil ist falsch"
    gilt für das Urteil, das jemand gesehen hat, nicht für ein späteres.
    """
    cities_feedback_limiter.check(request, subject=user["id"])
    verdict, note = _feedback_werte(body, verdict)
    paper_id = _papier_kennung(paper_id)
    if not cities.paper(paper_id):
        raise HTTPException(404, "unbekannte Vorlage")
    ann, ver = CitiesStore.IDEEN_FIT
    cities.put_feedback("paper", paper_id, ann, ver, int(user["id"]), verdict, note)
    return {"paper_id": paper_id, "verdict": verdict}


@router.get("/cities/ideas/fields")
def cities_idea_fields(cities: CitiesStore = Depends(get_cities_store)) -> IdeaFields:
    """Je Themenfeld, wie viele Ideen dort liegen — die Übersicht.

    **Öffentlich**, wie die Beschluss-Seiten: Es stehen ausschließlich
    Ratsdokumente anderer Städte darin und ein Urteil darüber, ob Oldenburg
    dasselbe schon hat.
    """
    # Die Zählung läuft über rund 50.000 Urteile im Städte-Speicher (gut 100 ms)
    # und ändert sich nur mit dem Cron check_cities — deshalb einmal je
    # Datenstand von cities.sqlite (app/response_cache.py).
    return response_cache.cached("cities.idea_fields", [cities],
                                 lambda: _idea_fields(cities))


def _idea_fields(cities: CitiesStore) -> IdeaFields:
    from council.cities.clusters import CLUSTER_VERSION

    # ALLE Bewegungen des Feldes, nicht nur die offenen: Solange `idea_fit`
    # noch nicht gelaufen ist, stand sonst überall 0, und die Feld-Chips
    # verschwanden ganz (gemessen am ersten Bild, 22.09.2026).
    bewegungen = cities.idea_group_counts(EMBED_MODEL_FUER_SUCHE, CLUSTER_VERSION,
                                          BEWEGUNG_AB_STAEDTEN)
    felder: list[IdeaFieldSummary] = [
        {"field": r["field"], "total": int(r["total"] or 0),
         "missing": int(r["missing"] or 0), "partial": int(r["partial"] or 0),
         "present": int(r["present"] or 0),
         "not_applicable": int(r["not_applicable"] or 0),
         "multi_city": int(r["multi_city"] or 0),
         "movements": bewegungen.get(r["field"], 0)}
        for r in cities.idea_fields()]
    from council.cities.registry import BODIES
    ids = cities.idea_body_ids()
    namen = sorted({(BODIES[b].name if b in BODIES else b) for b in ids})
    return {"fields": felder, "bodies": namen, "data_status": _datenstand(cities, ids)}


#: Ab wann eine Stadt als „hinkt hinterher" gilt: so viele Tage zwischen
#: ihrer jüngsten Vorlage und ihrem letzten Abgleich. Zwei Monate tragen eine
#: Sommerpause; Wolfsburg (25.06. gegen 14.09.2026) fällt trotzdem auf.
STAND_LUECKE_TAGE = 60


def _datenstand(cities: CitiesStore, body_ids: list[str]) -> IdeaDataStatus:
    """„Stand: …" für die Seite — welche Stadt deutlich älter endet, und
    welche uns bei der letzten Ernte nicht alles herausgab."""
    from datetime import date as _date

    from council.cities.registry import BODIES

    zeilen = cities.coverage(body_ids)
    # Städte, die der Wochenlauf gar nicht mehr holt (in der Registry aus),
    # zählen nicht in den Stand: Hildesheim steht seit 13.09.2026 still, und
    # „Stand: 13.09.2026" stand damit über einer Seite, deren übrige Städte
    # am selben Tag abgeglichen waren. Sie bekommen stattdessen ihren Satz.
    ruht = {str(z["body_id"]) for z in zeilen
            if str(z["body_id"]) in BODIES and not BODIES[str(z["body_id"])].active}
    abgleiche = [str(z["last_fetched"])[:10] for z in zeilen
                 if z.get("last_fetched") and str(z["body_id"]) not in ruht]
    if not abgleiche:  # nur ruhende Städte: dann ist ihr Abgleich der Stand
        abgleiche = [str(z["last_fetched"])[:10] for z in zeilen if z.get("last_fetched")]
    hinten: list[IdeaLaggingCity] = []
    gesperrt: list[IdeaBlockedCity] = []
    for z in zeilen:
        b = str(z["body_id"])
        stadt = BODIES[b].name if b in BODIES else b
        if b in ruht:
            gesperrt.append({"body_id": b, "city": stadt,
                             "status": "blocked" if BODIES[b].access_blocked else "paused",
                             "since": str(z.get("last_fetched") or "")[:10],
                             "latest_paper": (str(z["latest_paper"])[:10]
                                              if z.get("latest_paper") else None)})
            continue
        if z.get("access") in ("documents_blocked", "blocked"):
            gesperrt.append({"body_id": b, "city": stadt, "status": z["access"],
                             "since": str(z["access_since"])[:10],
                             "latest_paper": (str(z["latest_paper"])[:10]
                                              if z.get("latest_paper") else None)})
            continue
        if not z.get("last_fetched") or not z.get("latest_paper"):
            continue
        try:
            luecke = (_date.fromisoformat(str(z["last_fetched"])[:10])
                      - _date.fromisoformat(str(z["latest_paper"])[:10])).days
        except ValueError:
            continue
        if luecke > STAND_LUECKE_TAGE:
            hinten.append({"body_id": b, "city": stadt,
                           "latest_paper": str(z["latest_paper"])[:10]})
    return {"as_of": min(abgleiche) if abgleiche else None,
            "lagging": sorted(hinten, key=lambda h: h["city"]),
            "blocked": sorted(gesperrt, key=lambda g: g["city"])}


@router.get("/cities/search")
def cities_search(
    q: str,
    body: str | None = None,
    limit: int = IDEEN_PRO_SEITE,
    store: CouncilStore = Depends(get_council_store),
    cities: CitiesStore = Depends(get_cities_store),
    user: dict | None = Depends(optional_user),
) -> IdeaSearchResponse:
    """„Was haben andere Städte zu …?" — frei durchsuchbar.

    **Zwei Hälften, keine Vektor-Suche über die Anfrage.** Die bräuchte
    ``fastembed`` im Web-Dienst, und das ist es bewusst nicht. Stattdessen
    Volltext plus die schon berechneten Nachbarschaften der besten Treffer;
    die Einzelheiten stehen an ``CitiesStore.search_ideas``.

    Öffentlich wie die Ideen-Liste, und hinter demselben Schalter.
    """
    zeilen = cities.search_ideas(q, EMBED_MODEL_FUER_SUCHE, body_id=body,
                                 limit=max(1, min(limit, 100)))
    peers = cities.peers_by_paper(EMBED_MODEL_FUER_SUCHE)
    eigenes = _eigene_rueckmeldungen(cities, user)
    abschnitte = cities.section_counts()
    return {"query": q, "total": len(zeilen),
            "items": [_idee_aus_zeile(store, cities, r, peers, eigenes, abschnitte)
                      for r in zeilen]}


@router.get("/cities/ideas")
def cities_ideas(
    field: str,
    status: str = ",".join(IDEEN_STATUS_VORGABE),
    effort: str = "",
    body: str | None = None,
    page: int = 1,
    per_page: int = IDEEN_PRO_SEITE,
    store: CouncilStore = Depends(get_council_store),
    cities: CitiesStore = Depends(get_cities_store),
    user: dict | None = Depends(optional_user),
) -> IdeasResponse:
    """Was andere Städte haben und Oldenburg fehlt — je Themenfeld.

    **Ein Feld ist Pflicht.** Eine Liste über alle zwölf Felder wäre ein
    Fließband ohne Anfang; die Übersicht (``/cities/ideas/fields``) ist der
    Einstieg, und von dort geht es in ein Feld.

    Filtern, Sortieren und Zählen macht die Abfrage (``CitiesStore.ideas``),
    nicht das Frontend — sonst blätterte die App durch alles, um zu zählen.

    **Die Belege werden hier aufgelöst.** Das Urteil nennt Kennungen wie
    ``oldenburg:paper:28119``; die Karte soll auf die Beschluss-Seite führen.
    Die Übersetzung braucht die Rats-Datenbank und gehört deshalb hierher,
    nicht in den Städte-Speicher.
    """
    zeilen, gesamt, zaehler = cities.ideas(
        field,
        status=tuple(x for x in status.split(",") if x),
        effort=tuple(x for x in effort.split(",") if x),
        body_id=body,
        limit=max(1, min(per_page, 100)),
        offset=max(0, (page - 1) * per_page))

    # Kein `peers_by_paper` hier: Die Zeilen der Liste tragen `peers` selbst
    # (aus `idea_group_status`, nie NULL), das Dict wurde nie gelesen — und
    # zählte die Nachbarstädte für ALLE Vorlagen des Bestands, um dreißig zu
    # zeigen (gemessen 11/2026: 50 ms von rund 215). Die Suche braucht es
    # weiter, ihre Zeilen haben die Spalte nicht.
    eigenes = _eigene_rueckmeldungen(cities, user)
    abschnitte = cities.section_counts()
    items = [_idee_aus_zeile(store, cities, r, None, eigenes, abschnitte)
             for r in zeilen]
    return {"field": field, "total": gesamt, "page": page, "per_page": per_page,
            "counts": {k: int(v) for k, v in zaehler.items()}, "items": items}


@router.get("/cities/movements")
def cities_movements(
    field: str | None = None,
    oldenburg: str = ",".join(IDEEN_STATUS_VORGABE),
    min_cities: int = BEWEGUNG_AB_STAEDTEN,
    q: str = "",
    sort: str = "staedte",
    page: int = 1,
    per_page: int = BEWEGUNGEN_PRO_SEITE,
    store: CouncilStore = Depends(get_council_store),
    cities: CitiesStore = Depends(get_cities_store),
) -> MovementsResponse:
    """Ideen, die mehrere andere Räte hatten — je Idee EINE Zeile.

    **Öffentlich**, wie die übrigen Städte-Endpunkte: Es stehen nur
    Ratsdokumente anderer Städte darin und ein Urteil darüber, ob Oldenburg
    dasselbe hat. Der Schalter sitzt an der Seite, nicht hier.

    ``oldenburg`` filtert nach dem Urteil je Idee (``idea_fit``); leer heißt
    alle, auch die noch unbeurteilten. ``sort`` ist ``staedte`` (die meisten
    Städte zuerst) oder ``zuletzt`` (die jüngste Vorlage zuerst).
    """
    from council.cities.clusters import CLUSTER_VERSION

    if sort not in ("staedte", "zuletzt"):
        raise HTTPException(400, "sort muss 'staedte' oder 'zuletzt' sein")
    per_page = max(1, min(per_page, BEWEGUNGEN_HOECHSTENS))
    page = max(1, page)
    min_cities = max(1, min_cities)
    status = tuple(x for x in oldenburg.split(",") if x)
    zeilen, gesamt = cities.idea_groups(
        EMBED_MODEL_FUER_SUCHE, CLUSTER_VERSION, field=field, min_cities=min_cities,
        oldenburg=status, q=q, sort=sort, limit=per_page, offset=(page - 1) * per_page)
    zaehler = cities.idea_group_verdict_counts(
        EMBED_MODEL_FUER_SUCHE, CLUSTER_VERSION, field=field, min_cities=min_cities, q=q)
    return {"items": [_bewegung(store, z) for z in zeilen], "total": gesamt,
            "page": page, "per_page": per_page,
            "axis": _achse(cities, CLUSTER_VERSION, min_cities),
            "counts": zaehler,
            "field_counts": cities.idea_group_counts(
                EMBED_MODEL_FUER_SUCHE, CLUSTER_VERSION, min_cities, status, q)}


@router.get("/cities/movements/detail")
def cities_movement_detail(
    id: int,
    store: CouncilStore = Depends(get_council_store),
    cities: CitiesStore = Depends(get_cities_store),
) -> MovementDetail:
    """Eine Bewegung mit allen Vorlagen — die Ideen-Seite.

    Die Kennung als Query-Parameter, nicht als Pfadsegment: Der statische
    Export des Frontends kennt keine dynamischen Pfade
    (``web/frontend/CLAUDE.md``). Auch eine unbelegte Gruppe (``stable=0``)
    ist abrufbar — sie steht nur in keiner Liste.
    """
    from council.cities.clusters import CLUSTER_VERSION
    from council.cities.model import display_originator

    zeile = cities.idea_group(EMBED_MODEL_FUER_SUCHE, CLUSTER_VERSION, id)
    if not zeile:
        raise HTTPException(404, "unbekannte Bewegung")
    abschnitte = cities.section_counts()
    namen = _stadtnamen()
    dokumente: list[MovementDocument] = []
    oldenburger: list[str] = []
    for m in cities.idea_group_members(EMBED_MODEL_FUER_SUCHE, CLUSTER_VERSION, id):
        if m["body_id"] == "oldenburg":
            oldenburger.append(m["id"])
            continue
        klasse = json.loads(m.get("classify_json") or "{}")
        dokumente.append({
            "paper_id": m["id"], "body_id": m["body_id"],
            "city": namen.get(m["body_id"]) or m.get("body_name") or m["body_id"],
            "name": display_title(m.get("name")), "date": (m.get("date") or "")[:10] or None,
            "kind": m.get("kind") or "other", "web": m.get("web"),
            "outcome": (cities.outcome_for_paper(m["id"]) or {}).get("outcome") or "none",
            "originator": display_originator(klasse.get("originator"), m.get("kind")),
            "instrument": klasse.get("instrument"), "summary": klasse.get("summary"),
            "protocol": _protokoll(cities, m["id"]),
            "protocol_source": _protokoll_quelle(m["body_id"], abschnitte),
        })
    aehnliche: list[MovementSimilar] = [
        {"cluster_id": int(a["cluster_id"]), "label": a["label"],
         "cities": int(a["cities"]), "members": int(a["members"])}
        for a in cities.similar_idea_groups(EMBED_MODEL_FUER_SUCHE, CLUSTER_VERSION,
                                            zeile["field"], id, BEWEGUNG_AB_STAEDTEN)]
    bewegung = _bewegung(store, zeile, namen)
    return {"movement": bewegung,
            "axis": _achse(cities, CLUSTER_VERSION, BEWEGUNG_AB_STAEDTEN),
            "documents": dokumente,
            "oldenburg_documents": _belege_aufloesen(store, oldenburger, hoechstens=6),
            "similar": aehnliche,
            # „Stand: …" für die Städte DIESER Idee. Bis 11/2026 holte die Seite
            # dafür die ganze Themenfeld-Übersicht (`/cities/ideas/fields`, gut
            # 100 ms Rechnung, in jeder Messung die letzte Antwort) und filterte
            # im Browser auf die Städte der Bewegung. `coverage` für die paar
            # Städte kostet hier weniger als eine Millisekunde.
            "data_status": _datenstand(cities, [c["body_id"] for c in bewegung["cities"]])}


def _stadtnamen() -> dict[str, str]:
    from council.cities.registry import BODIES
    return {k: v.name for k, v in BODIES.items()}


def _achse(cities: CitiesStore, version: str, min_cities: int) -> TimeAxis:
    """Vom Jahresanfang der frühesten bis zum Jahresende der spätesten Vorlage."""
    frueh, spaet = cities.idea_groups_axis(EMBED_MODEL_FUER_SUCHE, version, min_cities)
    return {"start": f"{frueh[:4]}-01-01" if frueh else None,
            "end": f"{int(spaet[:4]) + 1}-01-01" if spaet else None}


def _bewegung(store: CouncilStore, z: dict,
              namen: dict[str, str] | None = None) -> Movement:
    """Eine Zeile aus ``idea_groups`` als Bewegung für die Oberfläche."""
    namen = namen if namen is not None else _stadtnamen()
    staedte = [
        MovementCity(body_id=str(c["body_id"]),
                     city=namen.get(c["body_id"], str(c["body_id"])),
                     first_date=c.get("first_date"), members=int(c.get("members") or 0),
                     outcomes={str(k): int(v) for k, v in (c.get("outcomes") or {}).items()})
        for c in json.loads(z.get("per_city") or "[]")]
    punkte = [
        TimelinePoint(paper_id=str(p["paper_id"]), body_id=str(p["body_id"]),
                      city=namen.get(p["body_id"], str(p["body_id"])), date=p.get("date"),
                      outcome=p.get("outcome") or "none", kind=p.get("kind") or "other",
                      title=display_title(p.get("title")))
        for p in json.loads(z.get("timeline") or "[]")]
    return {
        "cluster_id": int(z["cluster_id"]), "label": z.get("label") or "",
        "field": z.get("field"), "cities": staedte, "members": int(z["members"]),
        "oldenburg_members": int(z.get("oldenburg_members") or 0),
        "first_date": z.get("first_date"), "last_date": z.get("last_date"),
        "outcomes": {k: int(v) for k, v in json.loads(z.get("outcomes") or "{}").items()},
        "timeline": punkte,
        "oldenburg": _urteil_je_idee(store, z.get("verdict_json")),
    }


def _urteil_je_idee(store: CouncilStore, roh: str | None) -> OldenburgVerdict | None:
    """Das ``idea_fit``-Urteil mit aufgelösten Belegen — oder ``None``."""
    if not roh:
        return None
    u = json.loads(roh)
    return {"status": u.get("status") or "", "situation": u.get("situation") or "",
            "confidence": u.get("confidence") or "",
            "evidence": _belege_aufloesen(store, u.get("evidence") or []),
            "related": _belege_aufloesen(store, u.get("related") or [])}


def _protokoll_quelle(body_id: str, abschnitte: dict[str, int] | None) -> str:
    """Warum an dieser Karte kein „Warum" steht — drei Zustände, nicht zwei.

    Hannover hält die Beratungsergebnisse ausdrücklich zurück; Magdeburgs
    Protokolle sind schlicht nicht abrufbar. Beides als „kein Warum" zu
    zeigen, machte aus einer Entscheidung der Stadt eine Lücke bei uns.
    """
    from council.cities.registry import BODIES

    spec = BODIES.get(body_id)
    if spec is not None and not spec.protocols_public:
        return "withheld"
    return "available" if (abschnitte or {}).get(body_id) else "none"


def _idee_aus_zeile(store: CouncilStore, cities: CitiesStore, r: dict,
                    peers: dict[str, int] | None = None,
                    feedback: dict[str, str] | None = None,
                    abschnitte: dict[str, int] | None = None) -> Idea:
    """Eine Zeile des Städte-Speichers als Idee für die Oberfläche.

    Beide Endpunkte — Liste und Suche — bauen dieselbe Form; sie zweimal zu
    tippen hieße, dass ein neues Feld in einem von beiden fehlt und niemand
    es merkt.
    """
    from council.cities.model import display_originator
    from council.cities.registry import BODIES

    klasse = json.loads(r.get("classify_json") or "{}")
    urteil = json.loads(r.get("fit_json") or "{}")
    aufwand = json.loads(r.get("effort_json") or "{}")
    return {
        "paper_id": r["id"], "body_id": r["body_id"],
        "body_name": (BODIES[r["body_id"]].name if r["body_id"] in BODIES
                      else (r.get("body_name") or r["body_id"])),
        "name": display_title(r.get("name")), "date": r.get("date"),
        "kind": r.get("kind") or "other", "web": r.get("web"),
        "outcome": (cities.outcome_for_paper(r["id"]) or {}).get("outcome") or "none",
        "field": klasse.get("field"), "instrument": klasse.get("instrument"),
        "summary": klasse.get("summary"), "transfer": klasse.get("transfer") or "",
        "competence": klasse.get("competence"),
        "originator": display_originator(klasse.get("originator"), r.get("kind")),
        # Der Status der IDEE (Mehrheit der Vorlagen dieser Stadt, `idea_group_status`),
        # nicht der dieser einen Vorlage — sonst zeigte die Karte „fehlt" für eine
        # Sache, die zwei von drei Urteilen als vorhanden ansahen.
        "status": r.get("group_status") or urteil.get("status") or "",
        "votes": r.get("group_votes") or "",
        "reason": urteil.get("reason") or "",
        "confidence": urteil.get("confidence") or "",
        "evidence": _belege_aufloesen(store, urteil.get("evidence") or []),
        "effort": aufwand.get("effort") or "",
        "addressee": aufwand.get("addressee"),
        "protocol": _protokoll(cities, r["id"]),
        "protocol_source": _protokoll_quelle(r["body_id"], abschnitte),
        "window_since": (BODIES[r["body_id"]].compare_since
                         if r["body_id"] in BODIES else None),
        "siblings": _geschwister(r.get("siblings_json")),
        "stance": r.get("stance") or "",
        "peer_stances": {k[5:]: int(r[k]) for k in ("peer_for", "peer_against", "peer_review")
                         if r.get(k)} if "peer_for" in r.keys() else {},
        # Aus der Zeile (`idea_group_status`), wenn die Abfrage sie liefert; die
        # Suche kennt die Spalte nicht und bringt das Dict mit.
        "peers": int(r["peers"]) if "peers" in r.keys() and r["peers"] is not None
                 else (peers or {}).get(r["id"], 0),
        "feedback": (feedback or {}).get(r["id"], ""),
    }


def _richtungen(roh: str | None) -> dict[str, int]:
    """Die Richtungen der anderen Städte, gezählt.

    `json_group_array` liefert auch `null` für Mitglieder ohne Urteil; die
    fallen hier weg, statt als Richtung „null" auf der Karte zu landen.
    """
    if not roh:
        return {}
    zaehler: dict[str, int] = {}
    for x in json.loads(roh):
        if x:
            zaehler[x] = zaehler.get(x, 0) + 1
    return zaehler


def _protokoll(cities: CitiesStore, paper_id: str) -> IdeaProtocol | None:
    """Das „Warum" aus der Niederschrift — oder nichts.

    **Ohne Begründung im Text wird nichts gezeigt.** Das ist keine
    Vorsichtsmaßnahme, sondern der Zweck: Ein „Warum", das ein Modell aus dem
    Ergebnis erschließt, ist eine Behauptung über einen echten Ratsbeschluss.
    Der Annotator sagt mit ``grounded``, ob eine dasteht; steht keine, gibt es
    hier ``None`` und auf der Karte eine Leerstelle statt einer Erfindung.
    """
    zeile = cities.reason_for_paper(paper_id)
    if not zeile:
        return None
    nutzlast = zeile["payload"]
    if not nutzlast.get("grounded") or not (nutzlast.get("why") or "").strip():
        return None
    return {
        "discussed": nutzlast.get("discussed") or "",
        "decided": nutzlast.get("decided") or "",
        "vote": nutzlast.get("vote"),
        "why": nutzlast.get("why") or "",
        "grounded": True,
        "organization": zeile.get("organization_name") or zeile.get("meeting_name"),
        "date": (zeile.get("start") or "")[:10] or None,
    }


def _geschwister(roh: str | None) -> list[IdeaSibling]:
    """Die verdrängten Vorlagen derselben Stadt, älteste zuerst.

    Die Abfrage liefert sie als JSON in einer Spalte — ein zweiter Rundgang
    je Zeile wären dreißig Abfragen für eine Seite. Undatierte kommen ans
    Ende: `None` sortiert sonst vor jedem Datum und behauptet damit Alter.
    """
    if not roh:
        return []
    zeilen = json.loads(roh)
    zeilen.sort(key=lambda z: (z.get("date") is None, z.get("date") or ""))
    return [{"paper_id": z["id"], "name": display_title(z.get("name")),
             "date": z.get("date")} for z in zeilen]


def _belege_aufloesen(store: CouncilStore, kennungen: list,
                      hoechstens: int = 3) -> list[IdeaEvidence]:
    """``oldenburg:paper:28119`` → der Beschluss dahinter, wenn es einen gibt.

    Anträge aus Anlagen (``…:att:…``) und der Themenfeld-Rückblick tragen
    keine Vorlagen-Id; sie fallen hier weg. Auf der Karte stünde sonst eine
    Zeile ohne Titel und ohne Ziel.
    """
    from council.cities.evidence import (BESCHLUSS_PRAEFIX, beschluss_zu, kvonr_aus,
                                         vorlage_hinter)

    aus: list[IdeaEvidence] = []
    for kennung in kennungen[:hoechstens]:
        titel_ersatz = ""
        if str(kennung).startswith(BESCHLUSS_PRAEFIX):
            # Ein Beschluss als Beleg — `idea_fit` und `fit` dürfen ihn nennen.
            # Bis 22.09.2026 fiel er hier still weg: Die Karte zeigte dann
            # „vorhanden" ohne die Zeile, die es belegt. Aufgelöst wird über
            # Sitzung und Punkt (`beschluss_zu`), nicht über die Zeilennummer:
            # Die stammte aus der Datenbank, in der das Urteil entstand, und
            # auf Prod fand sie keinen einzigen der 1.294 Beschluss-Belege.
            beschluss = beschluss_zu(store, str(kennung))
            if beschluss:
                aus.append({"decision_id": beschluss["id"], "kvonr": beschluss.get("kvonr"),
                            "title": beschluss.get("title") or "",
                            "date": beschluss.get("session_date"),
                            "outcome": beschluss.get("outcome")})
                continue
            # Der Beschluss fehlt hier, der Punkt nicht: dann seine Vorlage.
            kvonr, titel_ersatz = vorlage_hinter(store, str(kennung))
        else:
            kvonr = kvonr_aus(str(kennung))
        if kvonr is None:
            continue
        vorlage = store.get_vorlage(kvonr)
        stationen = store.neueste_stationen_fuer([kvonr], [])
        jung = max(stationen, key=lambda s: s.get("session_date") or "", default=None)
        beschluss = store.get_decision(jung["id"]) if jung else None
        aus.append({
            "decision_id": beschluss["id"] if beschluss else None,
            "kvonr": kvonr,
            "title": ((beschluss or {}).get("title") or (vorlage or {}).get("title")
                      or titel_ersatz),
            "date": (beschluss or {}).get("session_date"),
            "outcome": (beschluss or {}).get("outcome"),
        })
    return _ohne_doppelte([b for b in aus if b["title"]])


def _ohne_doppelte(belege: list[IdeaEvidence]) -> list[IdeaEvidence]:
    """Denselben Vorgang nur einmal zeigen.

    Ein Urteil nennt oft die Vorlage UND ihren Beschluss — beim Oldenburger
    Wärmeplan standen so drei Zeilen für einen Ratsbeschluss (gesehen am
    22.09.2026). Doppelt ist, was auf denselben Beschluss führt, oder ohne
    Beschluss denselben Titel trägt wie ein schon gezeigter Beleg.
    """
    def norm(t: str) -> str:
        return " ".join(t.lower().replace("- beschluss", "").split())

    ids: set[int] = set()
    titel: set[str] = set()
    aus: list[IdeaEvidence] = []
    for b in belege:
        if b["decision_id"] is not None and b["decision_id"] in ids:
            continue
        if b["decision_id"] is None and norm(b["title"]) in titel:
            continue
        if b["decision_id"] is not None:
            ids.add(b["decision_id"])
        titel.add(norm(b["title"]))
        aus.append(b)
    return aus


@router.get("/decision/{decision_id}/elsewhere")
def decision_elsewhere(
    decision_id: int,
    store: CouncilStore = Depends(get_council_store),
    cities: CitiesStore = Depends(get_cities_store),
) -> ElsewhereResponse:
    """Was andere Städte zu derselben Sache beantragt oder beschlossen haben.

    **Öffentlich**, wie die Beschluss-Seite selbst.

    Die Brücke ist die Vorlage: Ein Oldenburger Beschluss hängt an einer
    ``kvonr``, und die ist im Städte-Speicher das Papier
    ``oldenburg:paper:<kvonr>``. Beschlüsse ohne Vorlage — Wahlen,
    Verfahrensfragen — bekommen eine leere Liste; für sie gibt es anderswo
    auch nichts zu holen.

    **Die ``kvonr`` allein reicht nicht.** Sie steht an 274 von 9.059
    Beschlüssen, die Vorlagennummer dagegen an 6.553 — und
    ``council_templates`` übersetzt die eine in die andere. Ohne diesen Umweg
    erschien der Block auf 50 Beschluss-Seiten, mit ihm auf 486 (gemessen
    08.09.2026). Die ``kvonr`` am Beschluss bleibt die genauere Angabe und
    hat Vorrang; die Nummer ist der Rückfall, nicht umgekehrt.

    Eine leere Liste ist der Normalzustand, solange ``check_cities`` noch
    nicht gelaufen ist. Der Endpunkt antwortet dann trotzdem mit 200: Der
    Block blendet sich aus, statt einen Fehler zu zeigen.
    """
    beschluss = store.get_decision(decision_id)
    if not beschluss:
        raise HTTPException(status_code=404, detail="Beschluss nicht gefunden")
    kvonr = beschluss.get("kvonr")
    if not kvonr and beschluss.get("template_number"):
        # `get_vorlage_by_nr` fällt von „22/0348/1" auf „22/0348" zurück —
        # genau die Fälle, in denen das Protokoll eine Fassung zitiert, die
        # die Tagesordnung unter der Grundnummer führt.
        vorlage = store.get_vorlage_by_nr(beschluss["template_number"])
        kvonr = vorlage.get("kvonr") if vorlage else None
    if not kvonr or ELSEWHERE_FORMAL.search(beschluss.get("title") or ""):
        return {"decision_id": decision_id, "items": [], "bodies": []}

    from council.cities.annotators import USABLE, get as get_annotator
    from council.cities.index import EMBED_MODEL
    from council.cities.model import display_originator
    from council.cities.registry import BODIES

    ann = get_annotator("classify")
    # Der Anzeigename kommt aus unserer Registry, nicht aus dem Bestand: Dort
    # steht, was die jeweilige Schnittstelle über sich selbst sagt, und das
    # ist „Stadt Osnabrück" neben „Braunschweig" und „Münster". Für eine
    # Aufzählung im Fließtext braucht es eine Form.
    namen = {b["id"]: (BODIES[b["id"]].name if b["id"] in BODIES else b["name"])
             for b in cities.bodies()}
    # Mehr holen als angezeigt wird: Der `one_off`-Filter unten nimmt welche
    # heraus, und der Index legt ohnehin nur acht Kanten je Papier an.
    treffer = cities.neighbors("paper", f"oldenburg:paper:{kvonr}", EMBED_MODEL,
                               limit=ELSEWHERE_LIMIT + 4)
    # Die Einordnung der EIGENEN Vorlage: Themenfeld und ob sie ortsgebunden ist.
    eigen = (cities.annotation("paper", f"oldenburg:paper:{kvonr}", ann.key, ann.version)
             or {}).get("payload", {})
    eigenes_feld = eigen.get("field")
    ortsgebunden = eigen.get("transfer") == "local"

    items: list[ElsewhereItem] = []
    gesehen: set[tuple[str, str]] = set()
    for t in treffer:
        if len(items) >= ELSEWHERE_LIMIT:
            break
        if not t.get("body_id") or float(t["score"]) < ELSEWHERE_MIN_SCORE:
            continue
        # Dieselbe Sache zweimal aus derselben Stadt kostet nur einen Platz:
        # Magdeburg führt „Projekt Nachtengel" als Antrag UND als Vorlage.
        # Verschiedene Titel bleiben (Osnabrücks Antrag und der
        # Änderungsantrag dazu sind zwei Nachrichten, keine Dublette).
        schluessel = (t["body_id"], (t.get("name") or "").strip().casefold())
        if schluessel in gesehen:
            continue
        gesehen.add(schluessel)
        annotation = (cities.annotation("paper", t["b_id"], ann.key, ann.version) or {}).get("payload", {})
        # **Nur übertragbare Treffer.** Das Einbettungsmodell misst, wie ein
        # Dokument geschrieben ist, nicht wovon es handelt: Ein Oldenburger
        # Bebauungsplan findet Osnabrücker Bebauungspläne bei 0,84, ein
        # Haushaltsvollzug die Münsteraner Haushaltssatzung bei 0,86. Eine
        # Schwelle trennt das nicht — sie stünde über den guten Treffern.
        #
        # Die Einordnung sieht es dagegen: In einer Stichprobe von zwölf
        # Beschluss-Seiten trugen alle vier Gattungs-Fehltreffer auf der
        # fremden Seite `local` oder `one_off`, und alle sechs guten hatten
        # mindestens einen Treffer mit `direct` oder `adaptable`.
        #
        # Preis: Von 361 Vorlagen mit Block bleiben 190 (gemessen 08.09.2026).
        # Die EIGENE Seite wird bewusst nicht gefiltert — das kostete
        # Oldenburgs Mittagsverpflegungs-Satzung (ein `one_off`, dessen
        # Braunschweiger Gegenstück eine Idee ist) und die Parkgebühren.
        #
        # Ein Papier ohne Annotation fällt damit auch heraus. Das ist richtig:
        # Es ist noch nicht eingeordnet, der nächste Cron holt es nach.
        if annotation.get("transfer") not in USABLE:
            continue
        # **Dasselbe Themenfeld.** Wo beide Seiten eingeordnet sind und sich
        # widersprechen, ist es nicht dieselbe Sache: Die Pflasterung am
        # Rathausmarkt (Verkehr) fand die Entgeltordnung eines Gemeindehofs
        # (Kultur/Sport) und zwei Zentrenkonzepte (Wirtschaft). In einer
        # Stichprobe von 36 Beschlüssen nahm diese Regel 16 Fehltreffer und
        # einen guten heraus (Review 3.0.0). „sonstiges" ist kein Feld, sondern
        # „im Zweifel" — es widerspricht nichts: „Partnerschaften für
        # Demokratie" stand in Magdeburg dort und ist dasselbe Bundesprogramm.
        fremdes_feld = annotation.get("field")
        if (eigenes_feld and fremdes_feld and fremdes_feld != eigenes_feld
                and "sonstiges" not in (eigenes_feld, fremdes_feld)):
            continue
        if ortsgebunden and (float(t["score"]) < ELSEWHERE_LOKAL_MIN_SCORE
                             or (t.get("kind") or "other") not in ELSEWHERE_LOKAL_ARTEN):
            continue
        ergebnis = cities.outcome_for_paper(t["b_id"]) or {}
        items.append({
            "body_id": t["body_id"],
            "body_name": namen.get(t["body_id"], t["body_id"]),
            "paper_id": t["b_id"],
            # Privatpersonen im Titel nur mit Anfangsbuchstaben (Hannover).
            "name": display_title(t.get("name")),
            "reference": t.get("reference"),
            "date": t.get("date"),
            "kind": t.get("kind") or "other",
            "paper_type_raw": t.get("paper_type_raw"),
            "web": t.get("web"),
            "outcome": ergebnis.get("outcome") or "none",
            "outcome_raw": ergebnis.get("result_raw"),
            "score": round(float(t["score"]), 3),
            "summary": annotation.get("summary"),
            "instrument": annotation.get("instrument"),
            "transfer": annotation.get("transfer"),
            # Namen von Ratsmitgliedern bleiben, Eingaben von Privatleuten
            # nicht — die Regel steht in `council/cities/model.py`.
            "originator": display_originator(annotation.get("originator"), t.get("kind")),
        })
    return {
        "decision_id": decision_id,
        "items": items,
        "bodies": sorted({i["body_name"] for i in items}),
    }


@router.get("/decision/{decision_id}")
def decision_detail(
    decision_id: int,
    user: dict | None = Depends(optional_user),
    store: CouncilStore = Depends(get_council_store),
    ratslotse: Store = Depends(get_store),
) -> DecisionDetail:
    """Ein Beschluss mit allem Drum und Dran — **ohne Anmeldung lesbar**.

    Teilen ist die Kernhandlung der App, aber wer einen weitergereichten Link
    öffnete, sah zuerst das Registrierungsformular. Das schreckt genau die
    Leute ab, die man gewinnen will: Sie haben noch gar nicht gesehen, wofür
    sich ein Konto lohnen würde.

    Was hier steht, stammt vollständig aus dem amtlichen
    Ratsinformationssystem und ist dort ohnehin für alle einsehbar — es
    entsteht keine neue Öffentlichkeit, nur eine lesbare (dieselbe Abwägung
    wie bei `preview`). Persönliches bleibt draußen: ``follow`` kommt nur
    dazu, wenn wirklich jemand angemeldet ist.
    """
    d = store.get_decision(decision_id)
    if not d:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "Beschluss nicht gefunden.")
    attendance = store.get_attendance(d["ksinr"])
    # Anwesende Stimmberechtigte — für den Hinweis „einstimmig → diese
    # Fraktionen waren da". `faction_label` statt `normalize_party`: Letzteres
    # kollabiert Rats-GRUPPEN auf eine ihrer Parteien und behauptet damit etwas
    # Falsches über reale Personen — „FDP/Volt" wurde zu „FDP" (Volt fiel weg),
    # „Gruppe DIE LINKE./Piratenpartei" zu „Die Linke" (Piraten fielen weg).
    present = {faction_label(a["party"]) for a in attendance
               if (a.get("role") or "member") in ("chair", "member")}
    present.discard("parteilos")   # keine Fraktion, gehört nicht in die Reihe
    out: dict = {
        "decision": d,
        "attendance": store.public_attendance(attendance),
        "present_parties": sorted((p for p in present if p), key=order_key),
        "ratsinfo_url": _ratsinfo_url(d["ksinr"]),
        "dissent_side": dissent.dissent_side(d, attendance),
        "sub_votes": [],
        "template_journey": [],
        "similar": store.get_similar(decision_id, limit=5),
        "entities": store.entities_for_decision(decision_id),
        # Nachbar-TOPs derselben Sitzung — vorher lud das Web dafür die
        # ganze Sitzung nach (eine Stufe später, 69 KB statt einer Zeile).
        "neighbors": (store.decision_neighbors(d["ksinr"], decision_id)
                      if d.get("kind") == "decision" else None),
    }
    # Läuft zu diesem Bauleitplan GERADE eine Beteiligung? Dann gehört der
    # Hinweis samt Frist an den Beschluss — Stellungnahme ist eine der wenigen
    # Handlungen, die Bürger*innen JETZT offenstehen (Stufe 3b).
    try:
        from council import beteiligung as bet_mod
        out["participation"] = next(
            ({"title": b["title"], "schritt": b["schritt"], "valid_from": b["valid_from"],
              "valid_until": b["valid_until"], "url": b["url"], "status": b.get("status") or "laufend",
              "beendet_am": b.get("beendet_am")}
             # Auch beendete: Sie sind der einzige Ort, an dem eine
             # abgelaufene Beteiligung überhaupt noch dokumentiert ist.
             for b in store.list_beteiligungen(nur_laufende=False)
             if bet_mod.passt_zu_titel(b["plan_nrs"], d.get("title") or "")), None)
    except Exception:  # noqa: BLE001 — Zusatzinfo, nie Blocker
        out["participation"] = None
    # Wichtigkeits-Aufschlüsselung (welche Signale trieben den Score) — erklärt
    # transparent, warum ein Beschluss als wichtig gilt.
    n_ber = len(store.get_beratungen(d["kvonr"])) if d.get("kvonr") else None
    out["importance_breakdown"] = importance.importance_breakdown(
        d, n_beratungen=n_ber, outvoted=dissent.outvoted(d, attendance))
    # RL-U16: gleiche 50/50-Mischung wie beim persistierten Wichtig-Wert —
    # sonst zeigten Liste (DB) und Detail (Live-Heuristik) verschiedene Zahlen.
    # `base_score` (Heuristik) und `impact` bleiben einzeln erhalten, damit die
    # Beschluss-Seite die Rechnung offenlegen kann: die vier Signal-Balken
    # erklären nur die Heuristik-Hälfte, nicht den gemischten Endwert.
    # impact_reason erklärt die Tragweite („Warum wichtig: …", Design 13a-B).
    bd = out["importance_breakdown"]
    bd["base_score"] = bd["score"]
    if d.get("impact") is not None:
        bd["impact"] = int(d["impact"])
        bd["score"] = round((bd["base_score"] + bd["impact"]) / 2)
        if reason := reader_reason(d.get("impact_reason")):
            bd["impact_reason"] = reason
    out["follow_topic"] = follow_topic.topic_of(d, out["entities"])
    out["title_topic"] = follow_topic.topic_of(d, out["entities"], title_only=True)
    if d.get("kind") == "decision" and d.get("item_number"):
        out["sub_votes"] = store.get_subvotes(d["ksinr"], d["item_number"])
        # „Aus der Vorlage" (Plan Vorlagen § 6.3): das Dossier des Punkts, wie es
        # bis zur Sitzung stand — ausdrücklich der Vorschlag, das Ergebnis zeigt
        # die Seite selbst. Dazu „Vorgeschlagen ↔ beschlossen" als Wortdiff.
        if features.an("aus-den-unterlagen"):
            try:
                punkt_nr = store.agenda_item_for_decision(d["ksinr"], d["item_number"])
                dossier = store.item_dossier_view(d["ksinr"], punkt_nr) if punkt_nr else None
                if dossier:
                    out["template_dossier"] = dossier
            except Exception:  # noqa: BLE001 — Zusatz, nie ein 500er der Beschluss-Seite
                _log.exception("Dossier zum Beschluss fehlgeschlagen für %s", d["id"])
        # „Was beantragt wurde": der gelesene Antrag an seiner Teilabstimmung
        # (council/motions.py, Zuordnung nur wenn eindeutig).
        if out["sub_votes"] and features.an("aenderungsantraege"):
            try:
                punkt_nr = store.agenda_item_for_decision(d["ksinr"], d["item_number"])
                if punkt_nr:
                    je_abstimmung = {a["decision_id"]: a for a in store.item_amendments(d["ksinr"], punkt_nr)
                                     if a.get("decision_id")}
                    for sv in out["sub_votes"]:
                        if sv["id"] in je_abstimmung:
                            sv["amendment"] = je_abstimmung[sv["id"]]
            except Exception:  # noqa: BLE001 — Zusatz, nie ein 500er der Beschluss-Seite
                _log.exception("Anträge zur Teilabstimmung fehlgeschlagen für %s", d["id"])
    if d.get("template_number"):
        out["template_journey"] = store.vorlage_journey(d["template_number"])
        out["template_url"] = _vorlage_url(d["kvonr"]) if d.get("kvonr") else None
        # Ingested Vorlage text (Sachverhalt/Begründung) — the why behind the
        # decision. Also our only kvonr source: protocols never carry one.
        v = store.get_vorlage_by_nr(d["template_number"])
        if v:
            proposed = ernte.join_hyphenated(v["proposed_decision"]) if v.get("proposed_decision") else None
            out["template"] = {
                "template_number": v.get("template_number"), "title": v.get("title"),
                "kind": v.get("kind"), "document_url": v.get("document_url"),
                "n_pages": v.get("n_pages"),
                # Ungekürzt: Der Auszug IST der Bericht — bei gut der Hälfte
                # aller Vorlagen brach er nach 2600 Zeichen mitten im Satz ab,
                # auch hinter „Mehr anzeigen". Gekappt wird in der Anzeige
                # (Web: line-clamp, App: lineLimit), nicht in den Daten.
                #
                # Ohne den „Auswirkungen"-Block, ABER nur wenn die beiden
                # Karten darunter ihn auch wirklich tragen. Sonst stünde er
                # zweimal auf derselben Seite; ist die Ernte an dieser Vorlage
                # gescheitert (Sonderformen wie „a) Finanzen:" mit Doppelpunkt
                # oder die alte Überschrift „Klimarelevante Auswirkungen:"),
                # bleibt er im Auszug stehen statt ersatzlos zu verschwinden.
                "excerpt": vorlagen_mod.excerpt(
                    v.get("raw_text") or "", None,
                    karte_finanzen=v.get("financial_impact"),
                    karte_klima=v.get("climate_impact")) or None,
                # Regex-Ernte: federführendes Amt + Klima-Check der Verwaltung.
                "office": v.get("office"),
                "climate_impact": v.get("climate_impact"),
                "klima_relevant": ernte.klima_relevant(v.get("climate_impact")),
                # „Finanzielle Auswirkungen" der Verwaltung — dieselbe
                # Regex-Ernte wie der Klima-Check, auf der Beschluss-Seite als
                # „Was kostet das?" (Design H-21). Amtlicher Wortlaut, deshalb
                # unverändert und als Zitat gekennzeichnet.
                "financial_impact": v.get("financial_impact"),
                "proposed_decision": proposed,
            }
            if not out["template_url"] and v.get("kvonr"):
                out["template_url"] = _vorlage_url(v["kvonr"])
            # Vorgeschlagen ↔ beschlossen: nur, wo die Abweichung messbar ist
            # (ernte.deviation slight) — Wortdiff ohne Modell.
            if d.get("deviation") == "slight" and proposed and d.get("official_text"):
                from council.motions import word_diff
                # Geglättet: ganze Absätze, kein Konfetti aus Allerweltswörtern.
                out["proposal_diff"] = word_diff(proposed, d["official_text"], min_equal=4)
        out["attachments"] = store.anlagen_for_vorlage_nr(d["template_number"])
        # Wo dieser Beschluss im Haushalts-Bereich wieder auftaucht — belegt
        # über eine echte Verknüpfung, nicht über eine Textsuche. `None` heißt
        # „nirgends nachweisbar", und die Seite lässt die Karte dann weg.
        out["budget_link"] = store.haushalts_anschluss(
            d["id"], d.get("template_number"))
        # P1: gerenderte Planzeichnung (scripts/render_plaene.py) — B-Plan-
        # Beschlüsse leben vom Bild, nicht vom Anlagen-Download. Echte
        # Planzeichnungen vor Mischdokumenten: „Begründung mit Leitplan" hat
        # auch bild=1, zeigt auf Seite 1 aber Begründungstext — alphabetisch
        # gewann „B…" vor „P…" (Review-Befund P3, kvonr 16438/17168).
        def _plan_rang(a: dict) -> int:
            label = (a.get("label") or "").lower()
            return 0 if ("planzeichnung" in label or "plandarstellung" in label) else 1

        bilder = sorted((a for a in out["attachments"] if a.get("is_image") == 1), key=_plan_rang)
        out["plan_image"] = bilder[0]["document_id"] if bilder else None
        # Offizielle Beratungsfolge aus dem Ratsinfo — reicher als die aus
        # unseren Tagesordnungen abgeleitete Journey (Ergebnis je Station,
        # geplante künftige Beratungen). Die Journey bleibt der Fallback.
        kv = d.get("kvonr") or (v.get("kvonr") if v else None)
        if kv:
            # Protocols rarely carry it: from here on the decision names its
            # template to guests too (`follow` below only comes with an account).
            d["kvonr"] = kv
            today = date.today().isoformat()
            out["deliberation_path"] = [
                {**b, "future": bool(b["date"] and b["date"] > today)}
                for b in store.get_beratungen(kv)
            ]
            # Design 28a/W1: Folgt dieses Konto dem Vorgang schon? Die kvonr
            # gehört zur Antwort, weil nur sie den Vorgang eindeutig benennt —
            # die Vorlagen-Nummer wird im Ratsinfo wiederverwendet.
            # Ohne Anmeldung fehlt der Schlüssel ganz: Das Frontend blendet den
            # Verfolgen-Knopf über `data.follow &&` aus, ohne etwas zu wissen.
            if user:
                out["follow"] = {"kvonr": kv, "following": ratslotse.is_following_vorlage(user["id"], kv)}
    elif d.get("kind") == "decision":
        # A motion without a template: its other sessions by title, sender and
        # date — before 12/2026 the page did not show them at all.
        out["template_journey"] = [
            {**{k: v for k, v in s.items() if k != "outcome"},
             "result": _PREVIEW_OUTCOME.get(s["outcome"] or "")}
            for s in store.motion_journey(d.get("title"))]
    # Each station of the path links to its decision there — the other
    # sessions were plain text, for readers and for crawlers alike.
    if d.get("template_number"):
        ksinrs = {s["ksinr"] for s in out["template_journey"]} | {
            b["ksinr"] for b in out.get("deliberation_path", []) if b.get("ksinr")}
        ids = store.template_decision_ids(d["template_number"], sorted(ksinrs))
        for s in out["template_journey"]:
            s["decision_id"] = ids.get(s["ksinr"])
        for b in out.get("deliberation_path", []):
            b["decision_id"] = ids.get(b["ksinr"]) if b.get("ksinr") else None
    # Fachwörter am Wort — wie auf der Punkt-Seite (council/seitenbegriffe.py).
    try:
        from council import seitenbegriffe  # noqa: PLC0415
        tn = (d.get("template_number") or "").strip()
        aus_vorlage = (store.template_terms_for([tn]).get(tn)
                       if tn and features.an("begriffe-aus-vorlage") else None)
        begriffe = seitenbegriffe.decision_terms(out, aus_vorlage)
        if begriffe:
            out["terms"] = begriffe
    except Exception:  # noqa: BLE001 — Zusatz, nie ein 500er der Beschluss-Seite
        _log.exception("Begriffe fehlgeschlagen für Beschluss %s", decision_id)
    if features.an("themenseiten"):
        from council import themenakten as _themenakten
        out["themenakte"] = _themenakten.dossier_link_for_decision(store, decision_id)
    else:
        out["themenakte"] = None
    # Where it is — the same places as on the page of an agenda item.
    if features.an("punkt-umfeld"):
        try:
            from council import punkt_umfeld  # noqa: PLC0415
            orte = punkt_umfeld.places(store, {"decision_id": decision_id, "item": {"title": d.get("title")}})
            if orte:
                out["places"] = orte
        except Exception:  # noqa: BLE001 — Zusatz, nie ein 500er der Beschluss-Seite
            _log.exception("Orte fehlgeschlagen für Beschluss %s", decision_id)
    return out


# ---- „Meine Gespräche" (5a/I-04 + Design 6a) --------------------------------


class ConversationSettingBody(BaseModel):
    an: bool


@router.get("/conversations")
def gespraeche_liste(limit: int = Query(30, ge=0, le=100),
                     offset: int = Query(0, ge=0),
                     q: str | None = Query(None, max_length=120),
                     user: dict = Depends(require_active),
                     ratslotse: Store = Depends(get_store)) -> ConversationList:
    """Einwilligungs-Stand + eine Seite der gespeicherten Gespräche.
    `einstellung` ist null, solange die Erstnutzungs-Frage (6a①) nie
    beantwortet wurde.

    Drei Zahlen, weil sie drei Dinge bedeuten: `gesamt` ist der Bestand des
    Kontos (die Anzeige „n gespeichert" und der Zähler am Kopf-Knopf hängen
    daran, nicht an der Seitenlänge), `treffer` gilt zur aktuellen Suche, und
    `weitere` sagt, ob „Ältere anzeigen" noch etwas nachliefert. `limit=0`
    holt nur die Zahlen — so fragt die Konto-Einstellung.
    """
    page = ratslotse.qa_conversations(user["id"], limit=limit, offset=offset, suche=q)
    treffer = ratslotse.qa_gespraeche_anzahl(user["id"], suche=q)
    gesamt = ratslotse.qa_gespraeche_anzahl(user["id"]) if q else treffer
    return {"saves_conversations": ratslotse.get_qa_speichern(user["id"]),
            "conversations": page,
            "total": gesamt,
            "matches": treffer,
            "has_more": offset + len(page) < treffer}


@router.post("/conversations/setting")
def gespraeche_einstellung(body: ConversationSettingBody,
                           user: dict = Depends(require_active),
                           ratslotse: Store = Depends(get_store)) -> ConversationSetting:
    """6a②: Schalter setzen. Löscht nichts — das entscheidet der Dialog
    über DELETE /gespraeche getrennt."""
    ratslotse.set_qa_speichern(user["id"], body.an)
    return {"saves_conversations": 1 if body.an else 0}


@router.get("/conversations/{conversation_id}")
def gespraech_detail(conversation_id: int, user: dict = Depends(require_active),
                     ratslotse: Store = Depends(get_store)) -> ConversationDetail:
    g = ratslotse.qa_gespraech(conversation_id, user["id"])
    if not g:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "Gespräch nicht gefunden.")
    for t in g["turns"]:
        try:
            # Gespeichert vor dem Umzug des Ratsinfos (11/2026): Die Links in
            # alten Gesprächen zeigten sonst auf die Startseite der Stadt.
            t["sources"] = ris.current_in(json.loads(t["sources"])) if t["sources"] else None
        except ValueError:
            t["sources"] = None
        if isinstance(t["sources"], dict) and t["sources"].get("attachments"):
            t["sources"]["attachments"] = _attachments_with_nr(t["sources"]["attachments"])
        if isinstance(t["sources"], dict):
            # Which block stays open — computed on reading, so that older
            # conversations are tidy as well (council/answer_blocks.py).
            t["sources"]["lead_block"] = answer_blocks.lead_block(
                f"{t['question']}\n{t['sources'].get('context') or ''}",
                t["sources"], t["sources"].get("sources") or [])
        t["answer"] = ris.current(t.get("answer"))
    return g


class ConversationRenameBody(BaseModel):
    title: str = Field(min_length=1, max_length=120)


@router.patch("/conversations/{conversation_id}")
def gespraech_umbenennen(conversation_id: int, body: ConversationRenameBody,
                         user: dict = Depends(require_active),
                         ratslotse: Store = Depends(get_store)) -> Ok:
    """Design 9a②: Umbenennen aus dem Gespräche-Sheet (Wisch nach links)."""
    if not ratslotse.qa_gespraech_umbenennen(conversation_id, user["id"], body.title):
        raise HTTPException(status.HTTP_404_NOT_FOUND, "Gespräch nicht gefunden.")
    return {"ok": True}


@router.delete("/conversations/{conversation_id}")
def gespraech_loeschen(conversation_id: int, user: dict = Depends(require_active),
                       ratslotse: Store = Depends(get_store)) -> Ok:
    if not ratslotse.qa_gespraech_loeschen(conversation_id, user["id"]):
        raise HTTPException(status.HTTP_404_NOT_FOUND, "Gespräch nicht gefunden.")
    return {"ok": True}


@router.delete("/conversations")
def gespraeche_alle_loeschen(user: dict = Depends(require_active),
                             ratslotse: Store = Depends(get_store)) -> ConversationsDeleted:
    """„Alle löschen": Gespräche UND die Fragen und Berichte der gründlichen
    Recherche — die standen bis 10/2026 weiter mit dem Konto in
    ``deep_research_jobs``, obwohl der Dialog „alles gelöscht" sagte."""
    return {"deleted": ratslotse.qa_gespraeche_loeschen(user["id"]),
            "research_deleted": ratslotse.deep_jobs_inhalt_loeschen(user["id"])}


class QaFeedbackBody(BaseModel):
    question: str = Field(min_length=1, max_length=300)
    answer_excerpt: str | None = Field(default=None, max_length=500)
    rating: str = Field(pattern="^(up|down)$")
    reason: str | None = Field(default=None, max_length=500)
    # Aus welcher Fläche der Daumen kommt. Ohne das Feld stünden Lottis
    # Erklärungen und die Archiv-Antworten in einem Topf — und die Frage
    # „taugen Lottis Antworten?" wäre nicht mehr zu stellen.
    source: str = Field(default="ask", pattern="^(ask|lotti)$")
    #: Fester Grund zum Daumen runter — auswertbar, anders als Freitext.
    reason_kind: Literal["wrong", "incomplete", "outdated", "off_topic"] | None = None
    #: Die Antwort, um die es geht (done-Ereignis von /ask).
    answer_id: str | None = Field(default=None, max_length=64)
    #: Ausdrückliche Einwilligung: Die Antwort samt Quellen darf zur Prüfung
    #: gespeichert werden. Ohne sie bleibt es beim Auszug von 500 Zeichen.
    share_answer: bool = False


@router.post("/qa-feedback", status_code=status.HTTP_201_CREATED)
def qa_feedback(
    body: QaFeedbackBody,
    request: Request,
    user: dict | None = Depends(optional_user),
    store: CouncilStore = Depends(get_council_store),
    ratslotse: Store = Depends(get_store),
) -> Ok:
    """Daumen hoch/runter zu einer KI-Antwort (5a/I-03) — der einzige
    Qualitätsmesser außerhalb der Eval-Gold-Fälle. Anonym erlaubt (die
    KI-Frage selbst ist es auch); die Feldlängen begrenzt das Schema, das
    Rate-Limit hält Skript-Flutung von Tabelle und Backups fern."""
    qa_feedback_limiter.check(request)
    # Die Antwort-Kopie nur mit Einwilligung, nur zum Daumen runter und nur
    # aus der EIGENEN Antwort-Kopie (`qa_answer_record_get` prüft das Konto).
    # Bis 10/2026 ließ sich ein 👎 keiner Antwort zuordnen: Gespeichert waren
    # Frage und 500 Zeichen — welche Quellen gefehlt hatten, blieb offen.
    kopie: str | None = None
    if body.share_answer and body.rating == "down" and body.answer_id and user:
        rec = ratslotse.qa_answer_record_get(body.answer_id, user["id"])
        if rec is not None:
            kopie = json.dumps({"answer": rec["answer"], "sources": rec["sources"]},
                               ensure_ascii=False)
    store.save_qa_feedback(person_lock.mask(body.question), person_lock.mask(body.answer_excerpt) or None,
                           body.rating, person_lock.mask(body.reason) or None, user_id=(user or {}).get("id"),
                           source=body.source, reason_kind=body.reason_kind,
                           shared_answer=kopie)
    return {"ok": True}


class DebatesBody(BaseModel):
    question: str = Field(min_length=3, max_length=300)
    #: Die Beschlüsse, auf denen die Antwort steht — über sie kommt die
    #: Aussprache zu genau diesen Stationen.
    decision_ids: list[int] = Field(default_factory=list, max_length=40)


#: So viele Beiträge liefert der nachgeladene Baustein höchstens.
DEBATTEN_NACHLADEN_MAX = 60


@router.post("/debates")
def debatten_nachladen(
    body: DebatesBody,
    request: Request,
    user: dict = Depends(require_active),
    store: CouncilStore = Depends(get_council_store),
) -> DebatesMore:
    """Der Baustein „Aus den Ratsdebatten“, vollständig — nach der Antwort.

    Die Antwort selbst bekommt wenige, ausgewählte Beiträge (das Modell soll
    schnell sein und nicht in Material ertrinken). Wer darunter weiterliest,
    darf alles sehen: Das Frontend lädt diesen Endpunkt automatisch, sobald die
    Antwort steht, und hängt an, was es noch nicht zeigt. Kein Sprachmodell,
    nur Suche und Rerank. Anlass: Zum Schlossplatz-Spielplatz fehlte die
    Aussage der Verwaltung vom 16.04.2026 in der Antwort — lesen konnte man
    sie nirgends.

    Zwei Kanäle wie in der Gründlichen Recherche: die weite Ähnlichkeitssuche
    (Frage und Begriffe, 150 Kandidaten, 700 Zeichen im Rerank) und die
    Aussprache zu allen belegten Beschlüssen. Neueste Sitzung zuerst.
    """
    if not user.get("limits_unlocked"):
        # Je KONTO, nicht je Adresse (Review 05.10.2026): Mobilfunkanbieter
        # bündeln viele Geräte hinter einer Adresse, und ein Konto ist die
        # Einheit, an der die Kosten hängen — dieselbe Wahl wie bei /ask.
        debatten_limiter.check(request, subject=user["id"])
    if person_gate.blocked(store, body.question):
        return {"debates": []}
    from council import embeddings as emb
    rows: list[dict] = []
    try:
        hits = emb.search_wortbeitraege(store, body.question, body.question, top_k=40,
                                        kandidaten=150, pair_max=700,
                                        text_ids=qa.speech_text_ids(store, body.question))
        rows = store.wortbeitraege_by_ids([wid for wid, _ in hits])
    except Exception:  # noqa: BLE001 — Zusatz, nie Blocker
        rows = []
    if body.decision_ids:
        try:
            schon = {r["id"] for r in rows}
            rows += [w for w in store.wortbeitraege_zu_beschluessen(
                store.get_decisions_by_ids(body.decision_ids[:40]),
                max_gesamt=DEBATTEN_NACHLADEN_MAX, max_je_top=15) if w["id"] not in schon]
        except Exception:  # noqa: BLE001
            pass
    rows.sort(key=lambda r: (r.get("session_date") or "", -(r.get("id") or 0)), reverse=True)
    rows = rows[:DEBATTEN_NACHLADEN_MAX]
    qa.parteien_aufloesen(store, rows)
    qa.protokolle_verlinken(store, rows)
    return {"debates": _debatten_kompakt(rows)}  # type: ignore[typeddict-item]


class PartyOpinionsBody(BaseModel):
    question: str = Field(min_length=3, max_length=300)
    #: Die Antwort, zu der der Baustein gehört (done-Ereignis von /ask). Mit
    #: ihr wandert der Block in die Server-Kopie und damit ins Teilen.
    answer_id: str | None = Field(default=None, max_length=64)
    #: Die Beschlüsse, auf denen die Antwort steht (Reihenfolge = Relevanz).
    #: Über sie kommt die Aussprache dazu, die ZU diesen Stationen gehört —
    #: siehe Kommentar im Endpoint. Leer (ältere Clients) → nur Vektor-Kanal.
    decision_ids: list[int] = Field(default_factory=list, max_length=20)


def _cited_decisions(store: CouncilStore, ids: list[int]) -> list[dict]:
    """The decisions the party block hangs on — an extra, never a blocker."""
    try:
        return store.get_decisions_by_ids(ids[:10]) if ids else []
    except Exception:  # noqa: BLE001
        return []


def _partei_meinungen_cache_key(question: str, alle_ids: list[int]) -> str:
    """Cache key over sorted speech IDs + normalized question (v5: the
    speeches come from the debate of the cited decisions)."""
    import hashlib

    frage_norm = " ".join(re.findall(r"\w+", question.lower()))
    return "v5:" + hashlib.sha1(  # Cache-Schlüssel, keine Sicherheitsfunktion
        (",".join(str(wid) for wid in alle_ids) + "|" + frage_norm).encode(),
        usedforsecurity=False).hexdigest()


def _partei_meinungen_ohne(store: CouncilStore, meinungen: list[dict] | None) -> list[str]:
    """Vollständigkeits-Ehrlichkeit (Tims Direktive 10.08.): aktive Fraktionen
    ohne passende Wortbeiträge zum Thema. FDP/Volt zählt als Einzel-Parteien."""
    if not meinungen:
        return []
    vertreten = {qa.ratspartei_label(e["party"]) or qa._fraktions_label(e["party"])
                 for e in meinungen}
    aktive: list[str] = []
    for x in store.aktive_fraktionen():
        label = qa.ratspartei_label(x)
        if label in ("FDP/Volt", "FDP", "Volt"):
            aktive += ["FDP", "Volt"]
        elif label:
            aktive.append(label)
    gesehen_aktiv: set[str] = set()
    aktive = [f for f in aktive if not (f in gesehen_aktiv or gesehen_aktiv.add(f))]
    return [f for f in aktive if f not in vertreten]


def _partei_meinungen_speichern(
    ratslotse: Store,
    answer_id: str | None,
    user_id: int,
    meinungen: list[dict] | None,
) -> None:
    if not (answer_id and meinungen):
        return
    try:
        ratslotse.qa_answer_record_set_parties(answer_id, user_id, [
            {k: p.get(k) for k in ("party", "stance", "position", "unanimous", "note",
                                   "kernaussage", "contributions")}
            for p in meinungen][:12])
    except Exception:  # noqa: BLE001 — Teilen ist Zusatz, nie Blocker
        _log.exception("Parteien-Baustein ließ sich nicht festhalten")


@router.post("/party-meinungen")
def partei_meinungen_endpoint(
    body: PartyOpinionsBody,
    request: Request,
    user: dict = Depends(require_active),
    store: CouncilStore = Depends(get_council_store),
    ratslotse: Store = Depends(get_store),
) -> PartyOpinions:
    """Baustein „Das sagen die Parteien" (Task 30): Wird vom Frontend NACH der
    gestreamten Antwort geladen (kostet die Hauptantwort keine Latenz). Sammelt
    aus ZWEI Kanälen — fraktions-bewusste Ähnlichkeitssuche (Cross-Encoder-
    geprüft) und die Aussprache zu den belegten Beschlüssen — und verdichtet
    das per LLM je Fraktion. Leer ({parteien: []}), wenn die Datenlage zu dünn
    ist — der Baustein erscheint dann nicht."""
    if not user.get("limits_unlocked"):
        # Je Konto, wie bei /ask — der Baustein kostet einen Modellaufruf.
        partei_meinungen_limiter.check(request, subject=user["id"])
    if person_gate.blocked(store, body.question):
        return {"parties": [], "without_speeches": []}
    try:
        from council import embeddings as emb
        # Fraktions-bewusst sammeln (je Fraktion bis 5 Beiträge) — das globale
        # Top-24 bestand zur Hälfte aus Verwaltungs-Beiträgen ohne Fraktion,
        # die „Parteimeinung" war real eine Einzel-Paraphrase (Befund 10.08.).
        decisions = _cited_decisions(store, body.decision_ids)
        hits = emb.search_wortbeitraege_je_fraktion(
            store, body.question, body.question, since=qa.debate_since(decisions))
        # ZWEITER KANAL: die Aussprache, die zu den belegten Beschlüssen GEHÖRT.
        anker: list[dict] = []
        if decisions:
            try:
                anker = store.wortbeitraege_zu_beschluessen(
                    decisions, max_gesamt=60, max_je_top=12)
            except Exception:  # noqa: BLE001 — Anker ist Zusatz, nie Blocker
                anker = []
        alle_ids = sorted({wid for wid, _ in hits} | {r["id"] for r in anker})
        key = _partei_meinungen_cache_key(body.question, alle_ids)
        meinungen = store.partei_meinungen_cache_get(key) if alle_ids else None
        if meinungen is None and alle_ids:
            vektor = store.wortbeitraege_by_ids([wid for wid, _ in hits])
            schon = {r["id"] for r in vektor}
            rows = vektor + [r for r in anker if r["id"] not in schon]
            # FDP/Volt über die Personen-Stammdaten in Einzel-Parteien
            # auflösen (Tims Standing-Punkt) — der Baustein führt die beiden
            # danach getrennt, statt sie in einen Gruppen-Eimer zu werfen.
            qa.parteien_aufloesen(store, rows)
            meinungen = qa.partei_meinungen(body.question, rows)
            if meinungen:
                store.partei_meinungen_cache_set(key, body.question, meinungen)
        ohne = _partei_meinungen_ohne(store, meinungen)
    except Exception:  # noqa: BLE001 — Zusatzbaustein, nie 500 im Gespräch
        _log.exception("partei_meinungen fehlgeschlagen")
        meinungen = None
        ohne = []
    _partei_meinungen_speichern(ratslotse, body.answer_id, int(user["id"]), meinungen)
    return {"parties": meinungen or [], "without_speeches": ohne}


@router.post("/party-meinungen/stream", response_class=EventStreamResponse, responses=SSE_PARTEIEN)
def partei_meinungen_stream_endpoint(
    body: PartyOpinionsBody,
    request: Request,
    user: dict = Depends(require_active),
    store: CouncilStore = Depends(get_council_store),
    ratslotse: Store = Depends(get_store),
):
    """Streaming-Zwilling von ``POST /party-meinungen``: meldet jeden Schritt
    des Suchwegs und liefert jede fertige Fraktions-Position sofort live aus."""
    if not user.get("limits_unlocked"):
        partei_meinungen_limiter.check(request, subject=user["id"])
    user_id = int(user["id"])

    def gen():
        gesammelt: list[dict] = []
        meinungen: list[dict] = []
        ohne: list[str] = []
        try:
            if person_gate.blocked(store, body.question):
                yield _sse({"type": "done", "parties": [], "without_speeches": []})
                return
            from council import embeddings as emb

            yield _sse(trail.start("search", "Wortbeiträge nach Fraktionen durchsuchen"))
            decisions = _cited_decisions(store, body.decision_ids)
            hits = emb.search_wortbeitraege_je_fraktion(
                store, body.question, body.question, since=qa.debate_since(decisions))
            hit_ids = {wid for wid, _ in hits}
            yield _sse(trail.result(
                "search",
                f"{trail.count(len(hits), 'Wortbeitrag', 'Wortbeiträge')} gefunden"
                if hits else "Keine passenden Wortbeiträge gefunden",
            ))

            anker: list[dict] = []
            if decisions:
                yield _sse(trail.start("anchor", "Aussprache zu den belegten Beschlüssen laden"))
                try:
                    anker = store.wortbeitraege_zu_beschluessen(
                        decisions, max_gesamt=60, max_je_top=12)
                except Exception:  # noqa: BLE001 — Anker ist Zusatz, nie Blocker
                    anker = []
                neu_anker = [r for r in anker if r["id"] not in hit_ids]
                beschluss_n = len({r.get("zu_beschluss") for r in neu_anker if r.get("zu_beschluss")})
                yield _sse(trail.result(
                    "anchor",
                    trail.anchor_speeches_detail(len(neu_anker), beschluss_n, had_prior=bool(hits)),
                ))

            alle_ids = sorted(hit_ids | {r["id"] for r in anker})
            if not alle_ids:
                yield _sse({"type": "done", "parties": [], "without_speeches": []})
                return

            key = _partei_meinungen_cache_key(body.question, alle_ids)
            gecacht = store.partei_meinungen_cache_get(key)
            if gecacht is not None:
                meinungen = sorted(
                    gecacht,
                    key=lambda p: (-(int(p.get("contributions") or 0)), str(p.get("party") or "")),
                )
                nur_fraktionen = all(qa.ratspartei_label(p.get("party")) is not None for p in meinungen)
                yield _sse(trail.start("summarize", "Gespeicherte Positionen laden"))
                yield _sse(trail.result(
                    "summarize",
                    trail.parties_detail(meinungen, only_factions=nur_fraktionen),
                ))
            else:
                vektor = store.wortbeitraege_by_ids([wid for wid, _ in hits])
                schon = {r["id"] for r in vektor}
                rows = vektor + [r for r in anker if r["id"] not in schon]
                qa.parteien_aufloesen(store, rows)
                gruppen = qa.partei_meinungen_gruppen(rows)
                if len(gruppen) < 2 or sum(len(v) for v in gruppen.values()) < 4:
                    yield _sse({"type": "done", "parties": [], "without_speeches": []})
                    return

                nur_fraktionen = all(qa.ratspartei_label(lbl) is not None for lbl in gruppen)
                yield _sse(trail.start("summarize", "Positionen je Fraktion zusammenfassen"))
                yield _sse(trail.result(
                    "summarize",
                    trail.party_groups_detail(gruppen, only_factions=nur_fraktionen),
                ))
                for eintrag in qa.partei_meinungen_stream(body.question, rows, gruppen=gruppen):
                    gesammelt.append(eintrag)
                    yield _sse({"type": "party", "party": eintrag})
                    yield _sse(trail.result(
                        "summarize",
                        trail.party_progress_detail(gesammelt, len(gruppen),
                                                    only_factions=nur_fraktionen),
                    ))
                meinungen = sorted(
                    gesammelt,
                    key=lambda p: (-(int(p.get("contributions") or 0)), str(p.get("party") or "")),
                )
                ergebnis_nur_fraktionen = all(
                    qa.ratspartei_label(p.get("party")) is not None for p in meinungen
                )
                yield _sse(trail.result(
                    "summarize",
                    trail.parties_detail(meinungen, only_factions=ergebnis_nur_fraktionen),
                ))
                if meinungen:
                    store.partei_meinungen_cache_set(key, body.question, meinungen)

            ohne = _partei_meinungen_ohne(store, meinungen)
            _partei_meinungen_speichern(ratslotse, body.answer_id, user_id, meinungen)
        except Exception:  # noqa: BLE001 — Zusatzbaustein, nie 500 im Gespräch
            _log.exception("partei_meinungen_stream fehlgeschlagen")
            # Bereits vollständig gestreamte Positionen retten (ohne Cache),
            # solange mindestens zwei Fraktionen vorliegen.
            meinungen = sorted(
                gesammelt,
                key=lambda p: (-(int(p.get("contributions") or 0)), str(p.get("party") or "")),
            ) if len(gesammelt) >= 2 else []
            ohne = _partei_meinungen_ohne(store, meinungen) if meinungen else []
            _partei_meinungen_speichern(ratslotse, body.answer_id, user_id, meinungen)
        yield _sse({"type": "done", "parties": meinungen, "without_speeches": ohne})

    return EventStreamResponse(
        person_gate.masked(gen(), body.question),
        headers={"Cache-Control": "no-cache", "X-Accel-Buffering": "no"},
    )


def _stadt_link(v: str | None) -> str | None:
    """Nur Links auf die Stadt Oldenburg (https, Host ``oldenburg.de`` oder
    eine Subdomain) — sonst ``None``.

    Geteilte Antworten (``/g``) sind öffentlich, und Presse- und Anlagen-Links
    kommen mit dem Snapshot vom Client. Bis 10/2026 wurden sie ungeprüft
    gespeichert: Unter ratslotse.de ließ sich so ein Link auf eine beliebige
    Seite oder eine ``javascript:``-URL verbreiten. Echte Werte kommen nur von
    ``www.oldenburg.de`` (Presse) und ``ratsinfo.oldenburg.de`` (Anlagen).

    Python und Browser lesen eine URL nicht gleich: ``urlsplit`` hält ``\\``
    für ein gewöhnliches Zeichen, ein Browser für ``/``. Aus
    ``https://evil.example\\.oldenburg.de/`` las die Prüfung den Host
    ``evil.example\\.oldenburg.de`` (passt), der Browser ging zu
    ``evil.example`` (F7/F23). Deshalb fliegt alles raus, worüber die beiden
    sich uneinig sein können — Backslash, Leer- und Steuerzeichen, Zugangsdaten
    (``@``), ein eigener Port —, und gespeichert wird die neu zusammengesetzte
    Fassung, nicht die Eingabe.
    """
    if not v:
        return None
    from urllib.parse import urlsplit, urlunsplit
    roh = v.strip()
    if any(z in roh for z in "\\@") or any(z.isspace() or ord(z) < 32 or ord(z) == 127 for z in roh):
        return None
    try:
        teile = urlsplit(roh)
        port = teile.port
    except ValueError:
        return None
    host = (teile.hostname or "").lower()
    if (teile.scheme != "https" or port is not None or teile.username or teile.password
            or not (host == "oldenburg.de" or host.endswith(".oldenburg.de"))):
        return None
    return urlunsplit(("https", host, teile.path, teile.query, teile.fragment))


class QaSharePress(BaseModel):
    title: str = Field(max_length=300)
    url: str = Field(max_length=500)

    @field_validator("url")
    @classmethod
    def _nur_stadt(cls, v: str) -> str:
        # Pflichtfeld: Eine Meldung ohne gültigen Link ist keine echte —
        # lieber den ganzen Snapshot abweisen als ihn mit leerem Link zu speichern.
        sauber = _stadt_link(v)
        if sauber is None:
            raise ValueError("Pressemitteilungen verlinken nur auf oldenburg.de")
        return sauber
    date: str | None = Field(default=None, max_length=10)
    # Ohne den Anriss verlöre ein geteiltes Gespräch die Meldung selbst und
    # zeigte nur noch einen Link nach draußen. Der Name folgt seinen
    # Geschwistern ``attachments[].excerpt`` und ``debates[].excerpt``: Beim
    # Anlegen dieses Feldes (01.09.2026) hießen die noch deutsch und der
    # Wire-Umbau stand aus — er ist seit 02.09.2026 durch.
    excerpt: str = Field(default="", max_length=600)


class QaShareAttachment(BaseModel):
    # Beleg-Nummer des Recherche-Berichts („[A1]") — ohne sie findet der
    # Marker im geteilten Text seine Anlage nicht.
    number: int | None = Field(default=None, ge=1, le=99,
                               validation_alias=AliasChoices("number", "nr"))
    label: str | None = Field(default=None, max_length=300)
    url: str | None = Field(default=None, max_length=500)
    template_number: str | None = Field(default=None, max_length=60)

    @field_validator("url")
    @classmethod
    def _nur_stadt(cls, v: str | None) -> str | None:
        # Optional: ein fremder Link fällt weg, die Anlage selbst bleibt.
        return _stadt_link(v)
    template_title: str | None = Field(default=None, max_length=300)
    excerpt: str = Field(default="", max_length=600)


class QaShareBody(BaseModel):
    """Was geteilt wird — als KENNUNG, nicht als Inhalt.

    Bis 10/2026 schickte der Client Frage, Antwort, Zitate, Debattenauszüge
    und Parteipositionen selbst, und der Server veröffentlichte sie unter
    ratslotse.de als „Automatische Antwort von ‚Frag den Rat‘". Jedes Konto
    konnte so erfundene Zitate echter Ratsmitglieder verbreiten (zweite
    Sicherheitsprüfung, F3; Tims Entscheidung 08.10.2026: nur, was der Server
    geliefert hat). Geteilt wird jetzt die Server-Kopie: einer KI-Antwort
    (``answer_id`` aus dem done-Ereignis) oder eines eigenen Recherche-Berichts
    (``deep_job_id``). Alles andere im Körper wird ignoriert — ältere
    App-Versionen schicken noch den Inhalt und bekommen einen 422 mit der
    Bitte, die App zu aktualisieren.
    """
    answer_id: str | None = Field(default=None, max_length=64)
    deep_job_id: str | None = Field(default=None, max_length=64)


_SHARE_BLOCKED_PHRASES = (
    "heil hitler",
    "sieg heil",
    "kinderporno",
    "child porn",
    "kill yourself",
    "bring dich um",
)


def _share_text_is_objectionable(text: str) -> bool:
    """Enges Vorab-Filter für absichtlich öffentlich gemachte Snapshots.

    Das Ratsgespräch selbst darf schwierige politische Themen behandeln. Für
    den öffentlichen Link blocken wir deshalb nur sehr eindeutige
    Missbrauchsphrasen sowie eingebettete Web-/Script-Ziele. Amtliche Links
    kommen strukturiert aus den validierten Quellenfeldern, nie aus diesem
    freien Text. Meldung und menschliche Moderation bleiben das zweite Netz.
    """
    folded = unicodedata.normalize("NFKC", text).casefold()
    folded = re.sub(r"\s+", " ", folded)
    if any(phrase in folded for phrase in _SHARE_BLOCKED_PHRASES):
        return True
    if re.search(r"(?:https?://|javascript:|data:text/|<\s*script\b)", folded):
        return True
    # Ein Link muss nicht `https://` heißen, um einer zu sein: Markdown macht
    # aus `[Text](tel:…)`, `[Text](https\://…)` oder `[Text](https&#58;//…)`
    # genauso einen antippbaren Verweis, und die App rendert die Antwort als
    # Markdown (Sicherheitsprüfung 10/2026, F4). Eine Antwort von Ratslotse
    # trägt keine eigenen Links — ihre Quellen kommen strukturiert. `](` ohne
    # Leerzeichen, weil Markdown nur das als Link liest; ein Beleg wie
    # „[123] (2024)" bleibt erlaubt.
    return bool(re.search(r"\]\(|<[a-z][a-z0-9+.-]*:|:\s*//|\\:|&#0*58;|&colon;", folded))


def _grafik_pruefen(g: dict | None) -> dict | None:
    """Nur durchlassen, was eine Grafik aus `geld_grafik` sein kann.

    Der Snapshot ist öffentlich abrufbar, und `grafik` kommt als loses dict
    vom Client — ungeprüft übernommen könnte dort beliebiger Inhalt landen
    und über die Share-Seite ausgeliefert werden. Deshalb: feste Felder,
    feste Typen, begrenzte Längen, alles andere fällt weg.
    """
    if not isinstance(g, dict):
        return None
    try:
        series = [{"year": int(p["year"]), "value": float(p["value"])}
                 for p in (g.get("series") or [])[:60]]
        nachkomma = max(0, min(int(g.get("nachkomma") or 0), 3))
    except (KeyError, TypeError, ValueError, OverflowError):
        return None
    # Ein Haushaltsjahr, keine beliebige Zahl: Die iOS-App wandelt `year` in
    # einen `Int` und stürzt ab, wenn der Wert nicht hineinpasst — ein
    # geteilter Link mit `year: 2^63` legte sie bei jedem Öffnen lahm (F10/F24).
    # Und keine Unendlichkeiten als Wert, die kein Diagramm zeichnen kann.
    if any(not (1900 <= p["year"] <= 2200) or not math.isfinite(p["value"]) for p in series):
        return None
    if len(series) < 2:
        return None
    # Der „Mehr dazu"-Link: NUR relative Ziele in den Haushalts-Bereich.
    # Der Snapshot ist öffentlich — ein durchgereichtes href wäre sonst ein
    # Link-Baukasten für beliebige Ziele unter unserem Absender.
    mehr = g.get("mehr")
    if (isinstance(mehr, dict) and isinstance(mehr.get("href"), str)
            and mehr["href"].startswith("/haushalt")):
        mehr = {"href": mehr["href"][:120], "label": str(mehr.get("label") or "")[:120]}
    else:
        mehr = None
    return {"kind": str(g.get("kind") or "")[:30],
            "title": str(g.get("title") or "")[:120],
            "unit": str(g.get("unit") or "")[:20],
            "nachkomma": nachkomma,
            "series": series,
            "note": (str(g["note"])[:500] if g.get("note") else None),
            "source": (str(g["source"])[:200] if g.get("source") else None),
            "mehr": mehr}


@router.post("/qa-share", status_code=status.HTTP_201_CREATED)
def qa_share_anlegen(
    body: QaShareBody,
    request: Request,
    user: dict = Depends(require_active),
    ratslotse: Store = Depends(get_store),
) -> QaShareToken:
    """Teilen mit Substanz (Task 31): speichert die KONKRETE Antwort als
    Snapshot — der alte ?q=-Link ließ Empfänger die Frage neu würfeln und
    eine andere Antwort sehen. Bewusste Einzel-Veröffentlichung per Klick.

    Inhalt kommt nur noch aus der Server-Kopie (s. ``QaShareBody``)."""
    if body.answer_id:
        rec = ratslotse.qa_answer_record_get(body.answer_id, int(user["id"]))
        if rec is None:
            raise HTTPException(status.HTTP_404_NOT_FOUND,
                                "Diese Antwort lässt sich nicht mehr teilen.")
        question, answer, sources, extras = (rec["question"], rec["answer"],
                                             rec["sources"], rec["extras"])
    elif body.deep_job_id:
        job = ratslotse.deep_job_get(body.deep_job_id, int(user["id"]))
        if not job or not job.get("report") or job.get("status") not in ("fertig", "teilbericht"):
            raise HTTPException(status.HTTP_404_NOT_FOUND,
                                "Dieser Bericht lässt sich nicht teilen.")
        try:
            quellen = json.loads(job.get("sources") or "{}")
        except (ValueError, TypeError):
            quellen = {}
        zitiert = set(quellen.get("cited") or [])
        question, answer = job["question"], job["report"]
        sources = [_share_quelle(c) for c in (quellen.get("sources") or [])
                   if c.get("id") in zitiert][:40]
        extras = {"debates": (quellen.get("debates") or [])[:20],
                  "press_releases": _links_pruefen(quellen.get("press_releases") or [])[:10],
                  "attachments": _links_pruefen(quellen.get("attachments") or [])[:10],
                  # Der Bericht als Bausteine (Recherche Plus) — ohne sie stand
                  # in der geteilten Fassung nur seine Markdown-Fassung.
                  "bausteine": quellen.get("bausteine") or [],
                  "planning_procedures": quellen.get("planning_procedures") or [],
                  "more_sources": [_share_quelle(c) for c in (quellen.get("sources") or [])
                                   if c.get("id") not in zitiert][:30],
                  "research": True}
    else:
        raise HTTPException(
            status.HTTP_422_UNPROCESSABLE_CONTENT,
            "Bitte aktualisiere die App, um Antworten zu teilen.")
    if _share_text_is_objectionable(question) or _share_text_is_objectionable(answer):
        raise HTTPException(
            status_code=status.HTTP_422_UNPROCESSABLE_CONTENT,
            detail="Dieser Inhalt kann nicht als öffentlicher Link geteilt werden.",
        )
    if not user.get("limits_unlocked"):
        qa_share_limiter.check(request)
    token = ratslotse.qa_share_anlegen(user["id"], question, answer, sources,
                                       extras if any(extras.values()) else None)
    return {"token": token}


def _links_pruefen(eintraege: list[dict]) -> list[dict]:
    """Presse und Anlagen: nur Links auf die Stadt, sonst ohne Link.

    Die Werte stammen aus der eigenen Datenbank; die Prüfung ist die zweite
    Linie dafür, dass unter ratslotse.de/g nie ein fremdes Ziel steht.
    """
    return [{**e, "url": _stadt_link(e.get("url"))} for e in eintraege]


@router.get("/qa-share/{token}")
def qa_share_lesen(token: str, ratslotse: Store = Depends(get_store)) -> QaShare:
    """Öffentliche Snapshot-Ansicht — bewusst OHNE Login (der Link soll auch
    Menschen ohne Konto erreichen); enthält nie Konto-Daten."""
    if len(token) > 64:
        raise HTTPException(status_code=404, detail="Nicht gefunden.")
    share = ratslotse.qa_share_get(token)
    if not share:
        raise HTTPException(status_code=404, detail="Nicht gefunden.")
    share["attachments"] = _attachments_with_nr(share["attachments"])
    # Die Lesehilfen der Tabellen aus dem Text — beim Lesen gerechnet, damit
    # auch Antworten sie zeigen, die vor ihnen geteilt wurden.
    share["table_analysis"] = (report_table.analyse_answer(share["answer"])
                               if qa.hat_tabelle(share["answer"]) else None)
    # The shared page shows the condensed positions, not the raw speeches.
    share["lead_block"] = answer_blocks.lead_block(
        share["question"],
        {**share, "debates": share["parties"] if len(share["parties"]) >= 2 else []},
        share["sources"])
    return ris.current_in(share)  # geteilt vor dem Umzug des Ratsinfos


class QaShareReportBody(BaseModel):
    reason: str = Field(
        default="other",
        pattern="^(inappropriate|misleading|privacy|other)$",
    )


@router.post("/qa-share/{token}/report", status_code=status.HTTP_202_ACCEPTED)
def qa_share_melden(
    token: str,
    body: QaShareReportBody,
    request: Request,
    ratslotse: Store = Depends(get_store),
) -> Ok:
    """Öffentlicher Meldeweg für geteilte Inhalte (App Review 1.2).

    Eine Meldung darf kein Konto verlangen: Empfänger*innen eines Links sind
    gerade häufig nicht angemeldet. Der interne Eigentümerbezug ermöglicht
    Moderation und bei Missbrauch eine Kontosperre, wird aber niemals an den
    meldenden Client zurückgegeben.
    """
    if len(token) > 64:
        raise HTTPException(status_code=404, detail="Nicht gefunden.")
    owner_id = ratslotse.qa_share_owner_id(token)
    if owner_id is None:
        raise HTTPException(status_code=404, detail="Nicht gefunden.")
    qa_share_report_limiter.check(request)
    labels = {
        "inappropriate": "Unangemessener Inhalt",
        "misleading": "Irreführende oder falsche Antwort",
        "privacy": "Privatsphäre / personenbezogene Daten",
        "other": "Anderer Grund",
    }
    ratslotse.add_feedback(
        0,
        None,
        "qa_share",
        f"{labels[body.reason]}\nShare-Token: {token}\nInhaber-ID: {owner_id}",
    )
    return {"ok": True}


#: So viele Zeichen einer Frage kommen an — s. ``AskBody._frage_kappen``.
QA_FRAGE_MAX = 300


class AskTurn(BaseModel):
    """Eine frühere Gesprächsrunde (Chat): Frage + gekürzte Antwort."""
    question: str = Field(max_length=300)
    answer: str = Field(default="", max_length=600)


# ---- „Gründliche Recherche" (RG-10, Task 34) -------------------------------
# Kein Request-gebundener Stream wie /ask: der Job läuft in einem Backend-
# Thread weiter, wenn der Client wegnavigiert (Tims Kernanforderung). POST
# startet, GET …/events klemmt sich an (Replay + live), GET …/{id} liefert
# den persistierten Endzustand — auch nach App- oder Server-Neustart.


class DeepResearchBody(BaseModel):
    question: str = Field(min_length=4, max_length=300)
    # Wie bei /ask: die letzten Runden lösen Rückbezüge auf. Ohne sie
    # zerlegte der Job eine Anschlussfrage wörtlich („Nochmal bitte
    # ausführlich") — und recherchierte am Thema vorbei.
    history: list[AskTurn] = Field(default_factory=list, max_length=4)
    # „Meine Gespräche": läuft ein Gespräch, wird der fertige Bericht dort
    # angehängt — auch wenn die App längst zu ist.
    conversation_id: int | None = Field(default=None, ge=1)
    # Aus dem Angebot unter einer Antwort gestartet (``research_offer``) —
    # nur für die Nutzungsstatistik, ändert am Job nichts.
    from_offer: bool = False


def _deep_limit(user: dict) -> int | None:
    """Tageslimit des Kontos: Admin-Override aus web_users.deep_limit —
    None = unbegrenzt (Wert 0), sonst eigener Wert bzw. Standard."""
    override = user.get("deep_limit")
    if override == 0:
        return None
    return override if override is not None else deepresearch.TAGES_KONTINGENT


def _deep_frei(ratslotse: Store, user: dict) -> int | None:
    limit = _deep_limit(user)
    if limit is None:
        return None  # unbegrenzt — der Client zeigt dann keinen Zähler
    return max(0, limit - ratslotse.deep_jobs_heute(user["id"]))


@router.post("/deep-research", status_code=status.HTTP_201_CREATED)
def deep_research_start(body: DeepResearchBody, request: Request,
                        user: dict = Depends(require_active),
                        store: CouncilStore = Depends(get_council_store),
                        ratslotse: Store = Depends(get_store)) -> ResearchStarted:
    """Recherche-Job starten. Kontingent: 5/Tag je KONTO aus der DB (nicht
    IP — übersteht Neustarts, und Abbruch/Fehler kosten laut Design nichts,
    was ein Fenster-Zähler nicht abbilden kann). Admins können das Limit je
    Konto erhöhen oder ausschalten (web_users.deep_limit)."""
    _deep_kontingent_pruefen(ratslotse, user)
    # Den Platz belegen, BEVOR irgendetwas Langsames passiert, und erst
    # freigeben, wenn der Job registriert ist — dazwischen liegt die Analyse
    # der Frage, ein Modell-Aufruf. Danach das Kontingent noch einmal: Ein
    # paralleler Start desselben Kontos kann es in genau dieser Spanne
    # verbraucht haben (F5).
    _deep_platz_belegen(user)
    try:
        _deep_kontingent_pruefen(ratslotse, user)
        return _deep_research_anlegen(body, request, user, store, ratslotse)
    finally:
        deepresearch.platz_freigeben(user["id"])


def _deep_kontingent_pruefen(ratslotse: Store, user: dict) -> None:
    limit = _deep_limit(user)
    if limit is not None and ratslotse.deep_jobs_heute(user["id"]) >= limit:
        raise HTTPException(status.HTTP_429_TOO_MANY_REQUESTS,
                            "Deine Recherchen für heute sind aufgebraucht — ab morgen geht es weiter.")


def _partial_reports_check(ratslotse: Store, user: dict) -> None:
    """A partial report costs no quota, but it is a report run of the same
    model: at most as many of them per day as whole reports. Without this cap
    "stop after the first sub-question, take the partial report" had no end."""
    limit = _deep_limit(user)
    if limit is not None and ratslotse.deep_partial_reports_today(user["id"]) >= limit:
        raise HTTPException(status.HTTP_429_TOO_MANY_REQUESTS,
                            "Deine Teilberichte für heute sind aufgebraucht — ab morgen geht es weiter.")


def _deep_platz_belegen(user: dict) -> None:
    grund = deepresearch.platz_reservieren(user["id"])
    if grund == "konto":
        raise HTTPException(status.HTTP_409_CONFLICT,
                            "Es läuft bereits eine Recherche — warte kurz, bis sie fertig ist.")
    if grund == "voll":
        raise HTTPException(status.HTTP_503_SERVICE_UNAVAILABLE,
                            "Gerade laufen viele Recherchen — bitte versuche es gleich nochmal.")


def _deep_research_anlegen(body: DeepResearchBody, request: Request, user: dict,
                           store: CouncilStore, ratslotse: Store) -> ResearchStarted:
    question = body.question.strip()
    # Derselbe Riegel wie bei der schnellen Frage — hier wiegt er schwerer:
    # Ein Job auf eine gegenstandslose Frage zerlegt sie in Facetten, sucht zu
    # jeder, liest Dokumente und schreibt einen Bericht. Das dauert eine halbe
    # Minute, kostet ein Vielfaches einer normalen Antwort und verbraucht eine
    # der fünf Recherchen des Tages — für eine Frage, die niemand gestellt hat.
    #
    # Deshalb VOR `deep_job_anlegen`: Das Kontingent zählt angelegte Jobs
    # (`deep_jobs_heute`), eine Rückfrage darf also gar nicht erst einen
    # anlegen. Und nach den Kontingent-Prüfungen oben: Wer heute ohnehin keine
    # Recherche mehr hat, soll dafür keinen Modell-Aufruf auslösen.
    #
    # Die Erkennung ist wörtlich die von `/ask` — Analyse, dann die drei
    # deterministischen Anker, die sie überstimmen.
    def not_about_people() -> ResearchStarted:
        # Same shape as the query back below: no job, no quota.
        return JSONResponse(  # pyright: ignore[reportReturnType] — wie /api/health
            {"detail": person_lock.NEUTRAL_REPLY, "unclear": True, "questions": []},
            status_code=status.HTTP_400_BAD_REQUEST)

    runden = [r.model_dump() for r in body.history]
    if person_gate.blocked(store, question, runden):
        return not_about_people()
    verlauf = person_lock.clean_history(runden)
    orte = qa.ortsliste(store) if qa.braucht_ortsliste(qa.finde_ort(question, store)) else None
    analyse = qa.analyse_query(question, verlauf=verlauf, orte=orte)
    q_suche = analyse.get("question") or question
    if q_suche != question and person_gate.blocked(store, q_suche):
        return not_about_people()
    person = qa.finde_person(store, q_suche)
    # Für die Rückfrage zählt auch ein gewählter Ort: Die Frage NENNT einen
    # Gegenstand, ob er nun wörtlich im Katalog steht oder nicht.
    ort = (qa.finde_ort(q_suche, store) or qa.finde_ort(question, store)
           or qa.ort_aus_id(analyse.get("ort_id"), store))
    sitzungen = [] if person else (qa.finde_sitzungen(store, q_suche)
                                   or qa.finde_sitzungen(store, question))
    direkte = qa.direkte_vorlagen(store, question, q_suche)
    if qa.rueckfrage_noetig(analyse, person=person, ort=ort, sitzungen=sitzungen,
                            vorlagen=direkte):
        ratslotse.record_activity(user["id"], "ai_question_unclear", client_kind(request))
        try:
            vorschlaege = qa.rueckfrage_vorschlaege(store, question)
        except Exception:  # noqa: BLE001 — ein Ausweg darf nie die Rückfrage brechen
            vorschlaege = []
        # `detail` bleibt bewusst ein STRING: Die ausgelieferte App zeigt genau
        # dieses Feld als Fehlertext des Turns an (APIClient.ErrorEnvelope) —
        # sie bekommt so die Rückfrage im Wortlaut statt „Die Anfrage konnte
        # nicht verarbeitet werden". Die Marke und die Vorschläge daneben liest
        # das Web, das daraus einen richtigen Rückfrage-Turn baut.
        return JSONResponse(  # pyright: ignore[reportReturnType] — wie /api/health
            {"detail": qa.RUECKFRAGE_TEXT, "unclear": True, "questions": vorschlaege},
            status_code=status.HTTP_400_BAD_REQUEST)
    ratslotse.record_activity(user["id"], "research", client_kind(request))
    if body.from_offer:
        ratslotse.record_activity(user["id"], "research_offer_taken", client_kind(request))
    # Recherche Plus: Das Recht wird HIER am Konto geprüft und mit dem Job
    # festgehalten — der Hintergrundlauf fragt das Konto nicht noch einmal.
    # Das Konto-Dict trägt `roles`, nie ein `permissions`-Feld. Das
    # Kontingent oben gilt für beide Modelle gleich (Tim: keine Erhöhung).
    premium = "premium_models" in rollen.permissions_for(user.get("roles"))
    modell = qa.deep_model_for(premium)
    # Ohne eigenes Plus-Modell (Schalter leer) ist es kein Plus-Bericht, und
    # der Client soll auch keinen Hinweis darauf zeigen.
    premium = premium and modell != qa.DEEP_MODEL
    job_id = ratslotse.deep_job_anlegen(user["id"], question, model=modell, premium=premium)
    settings = get_settings()
    job = deepresearch.DeepJob(id=job_id, user_id=user["id"], question=question,
                               conversation_id=body.conversation_id, verlauf=verlauf,
                               model=modell, premium=premium,
                               agent=features.an("recherche-agentisch"),
                               blocks=premium and features.an("recherche-bausteine"))
    deepresearch.start_job(job, settings.ratslotse_db, settings.council_db)
    return {"job_id": job_id, "remaining": _deep_frei(ratslotse, user)}


@router.get("/deep-research/current")
def deep_research_aktuell(user: dict = Depends(require_active),
                          ratslotse: Store = Depends(get_store)) -> ResearchCurrent:
    """Der jüngste Job des Kontos + Rest-Kontingent — damit der Client nach
    Navigation/App-Neustart einen laufenden Job oder ungesehenen Bericht
    wiederfindet, ohne sich die ID gemerkt zu haben."""
    return {"job": ratslotse.deep_job_aktuell(user["id"]),
            "remaining": _deep_frei(ratslotse, user)}


@router.get("/deep-research/{job_id}")
def deep_research_snapshot(job_id: str, user: dict = Depends(require_active),
                           ratslotse: Store = Depends(get_store)) -> ResearchSnapshot:
    """Persistierter Stand des Jobs (Bericht + Quellen bei fertig/teilbericht)."""
    if len(job_id) > 64:
        raise HTTPException(status_code=404, detail="Nicht gefunden.")
    row = ratslotse.deep_job_get(job_id, user["id"])
    if not row:
        raise HTTPException(status_code=404, detail="Nicht gefunden.")
    # Läuft laut DB, aber kein Thread mehr da (Server-Neustart, Deploy):
    # ehrlich als Fehler ausweisen, sonst wartete der Client ewig.
    if row["status"] == "laeuft" and deepresearch.get_job(job_id) is None:
        ratslotse.deep_job_update(job_id, "fehler")
        row["status"] = "fehler"
    try:
        row["sources"] = json.loads(row["sources"]) if row.get("sources") else None
    except (ValueError, TypeError):
        row["sources"] = None
    return row


@router.get("/deep-research/{job_id}/events", response_class=EventStreamResponse,
            responses=SSE_RECHERCHE)
def deep_research_events(job_id: str, ab: int = Query(default=0, ge=0),
                         user: dict = Depends(require_active),
                         ratslotse: Store = Depends(get_store)) -> StreamingResponse:
    """SSE-Anschluss an einen laufenden Job: Replay aller Events ab ``ab``,
    dann live weiter. Ein Verbindungsabriss ist folgenlos — der Job läuft
    im Backend weiter, der Client verbindet sich einfach neu."""
    row = ratslotse.deep_job_get(job_id, user["id"])
    if not row:
        raise HTTPException(status_code=404, detail="Nicht gefunden.")
    job = deepresearch.get_job(job_id)
    if job is None:
        # Kein lebender Job (fertig + aus dem Speicher geräumt, oder Neustart)
        # → der Client holt den Endzustand über den Snapshot-Endpoint.
        raise HTTPException(status.HTTP_410_GONE, "Recherche nicht mehr aktiv — Snapshot laden.")
    return StreamingResponse(
        deepresearch.sse_events(job, ab=ab), media_type="text/event-stream",
        # `no-transform`: Ohne das komprimiert die Next-Weiterleitung den
        # Strom und hält kleine Antworten zurück, bis sie fertig sind —
        # Lotti „schrieb" dann nichts und alles kam auf einmal (FS-11).
        headers={"Cache-Control": "no-cache, no-transform", "X-Accel-Buffering": "no"},
    )


@router.post("/deep-research/{job_id}/stop")
def deep_research_stop(job_id: str, user: dict = Depends(require_active),
                       ratslotse: Store = Depends(get_store)) -> ResearchStopped:
    """Abbrechen (Design 8c⑥): stoppt vor dem nächsten Such-/LLM-Schritt.
    Fertige Facetten bleiben als Material — die Antwort sagt, ob sich ein
    Teilbericht lohnt. Kostet kein Kontingent."""
    if not ratslotse.deep_job_get(job_id, user["id"]):
        raise HTTPException(status_code=404, detail="Nicht gefunden.")
    job = deepresearch.get_job(job_id)
    if job is None or job.done:
        raise HTTPException(status.HTTP_409_CONFLICT, "Recherche läuft nicht mehr.")
    job.stop.set()
    with job.cond:
        job.cond.notify_all()
    return {"facets_done": job.facetten_fertig,
            "facets_total": job.facetten_gesamt,
            # The material of the finished facets is only put together when the
            # thread reaches the stop; its „gestoppt“ frame has the last word.
            "partial_report_possible": job.found > 0
            or bool(job.material and job.material.get("candidates"))}


@router.post("/deep-research/{job_id}/partial-report")
def deep_research_teilbericht(job_id: str, user: dict = Depends(require_active),
                              ratslotse: Store = Depends(get_store)) -> Ok:
    """Nach einem Stopp: aus den fertigen Facetten doch noch einen Bericht
    schreiben („Teilbericht zeigen"). Zählt nicht gegen das Kontingent — es
    sei denn, beim Stopp waren schon alle Facetten fertig."""
    row = ratslotse.deep_job_get(job_id, user["id"])
    if not row:
        raise HTTPException(status_code=404, detail="Nicht gefunden.")
    job = deepresearch.get_job(job_id)
    if job is not None and job.stop.is_set() and deepresearch.wait_for_stop(job):
        row = ratslotse.deep_job_get(job_id, user["id"]) or row
    if job is None or row["status"] != "gestoppt":
        raise HTTPException(status.HTTP_409_CONFLICT,
                            "Kein Teilbericht möglich — die Recherche ist nicht gestoppt.")
    if not (job.material and job.material.get("candidates")):
        raise HTTPException(status.HTTP_409_CONFLICT,
                            "Kein Material gesichert — bitte neu recherchieren.")
    # War das Material schon vollständig, ist das kein Teil-, sondern der
    # ganze Bericht — er zählt (s. `deepresearch.material_vollstaendig`).
    # Und auch ein echter Teilbericht ist ein Bericht-Lauf: dieselben Deckel
    # für „eine je Konto" und global wie beim Start (F17).
    if deepresearch.material_vollstaendig(job):
        _deep_kontingent_pruefen(ratslotse, user)
    else:
        _partial_reports_check(ratslotse, user)
    _deep_platz_belegen(user)
    try:
        # Status VOR dem Thread-Start zurück auf laeuft — andersherum könnte der
        # (schnelle) Thread sein „teilbericht" schreiben und würde überschrieben.
        ratslotse.deep_job_resume(job_id)
        settings = get_settings()
        deepresearch.teilbericht_starten(job, settings.ratslotse_db, settings.council_db)
    finally:
        deepresearch.platz_freigeben(user["id"])
    return {"ok": True}


@router.post("/deep-research/{job_id}/seen")
def deep_research_gesehen(job_id: str, user: dict = Depends(require_active),
                          ratslotse: Store = Depends(get_store)) -> Ok:
    """Client hat den fertigen Bericht gerendert — nicht erneut einblenden."""
    ratslotse.deep_job_gesehen(job_id, user["id"])
    return {"ok": True}


@router.get("/qa-beispiele")
def qa_beispiele(store: CouncilStore = Depends(get_council_store)) -> QaExamples:
    """Beispielfragen für den Empty State der KI-Frage.

    ``questions`` ist die kuratierte Top 20 (``council/example_questions.py``);
    die Clients zeigen zwei oder drei davon und rücken bei jedem Besuch weiter.

    ``sessions`` gehört nur noch der ausgelieferten App: Sie formuliert daraus
    „Was hat der <Ausschuss> am <Datum> beschlossen?" und „Was wurde zu
    ‚<top_titel>' entschieden?" (5a/I-07). Das Web tut das seit 22.11.2026
    nicht mehr, die Fragen waren zu oft schlecht (s. ``example_questions``).

    Zwei Dinge stellt der Server sicher, damit dabei etwas Brauchbares
    herauskommt — beide gehören hierher und nicht in zwei Clients:

    * **Nur Sitzungen mit Substanz** (``mindest_tops``). Eine Sitzung mit einem
      einzigen Punkt liefert als „wichtigsten Beschluss" Verfahrenskram; am
      10.09.2026 stand so „Was wurde zu ‚Beratung von nichtöffentlichen
      Tagesordnungspunkten im …' entschieden?" auf der leeren Seite.
    * **Der Titel kommt schon als Gegenstand** (``qa.vorschlags_gegenstand``):
      ohne Verfahrensstand hinter dem Gedankenstrich, ohne Antragsteller-
      Klammer, ohne „(Oldb)". Vorher schnitt jeder Client selbst — das Web an
      der Wortgrenze, die App hart bei 69 Zeichen mitten im Wort.
    """
    zeilen: list[QaExampleSession] = [
        {"committee": str(z["committee"]), "session_date": str(z["session_date"]),
         "n": int(z["n"]),
         "top_titel": qa.erster_gegenstand(z.get("top_titel_kandidaten") or z.get("top_titel")) or None}
        for z in store.juengste_sitzungen_mit_beschluessen(
            limit=2, mindest_tops=qa.RUECKFRAGE_MINDEST_TOPS)]
    return {"sessions": zeilen, "questions": list(TOP_QUESTIONS)}


@router.get("/plan-bild/{document_id}", response_class=JpegResponse,
            responses=PLANZEICHNUNG_JPEG)
def plan_bild(document_id: int, thumb: bool = False) -> FileResponse:
    """Gerenderte Planzeichnung einer Anlage (P1) — öffentlich wie die
    Beschluss-Seite selbst; das PDF dahinter ist ohnehin frei abrufbar.
    Dateien schreibt scripts/render_plaene.py nach ``data/plaene/``."""
    from pathlib import Path

    from ..config import get_settings

    name = f"{int(document_id)}{'.thumb' if thumb else ''}.jpg"
    pfad = Path(get_settings().council_db).parent / "plaene" / name
    if not pfad.is_file():
        raise HTTPException(status.HTTP_404_NOT_FOUND, "Kein Bild zu dieser Anlage.")
    # Ein gerendertes Blatt ändert sich nie — aggressiv cachen.
    return FileResponse(pfad, media_type="image/jpeg",
                        headers={"Cache-Control": "public, max-age=2592000, immutable"})


# ---- Seitenbilder: Vorschau an Notiz-Verweisen (council/page_images.py) ----
# Nur mit Konto: Notizen gibt es nur mit Konto, und offen wäre der Server ein
# freier PDF-Renderer. Die Adresse kommt immer aus der eigenen Datenbank.

def _seitenbild_quelle(store: CouncilStore, document_id: int) -> tuple[dict, Path]:
    from ..config import get_settings

    quelle = store.document_source(document_id)
    if not quelle:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "Diese Unterlage kennen wir nicht.")
    return quelle, Path(get_settings().council_db).parent / "page-images"


def _keine_vorschau(exc: page_images.NoPreview) -> HTTPException:
    code, text = {
        "no_page": (status.HTTP_404_NOT_FOUND, "Diese Seite gibt es nicht."),
        "not_ris": (status.HTTP_404_NOT_FOUND, "Für diese Unterlage gibt es keine Vorschau."),
        "too_large": (status.HTTP_413_REQUEST_ENTITY_TOO_LARGE, "Die Unterlage ist für eine Vorschau zu groß."),
        "unavailable": (status.HTTP_503_SERVICE_UNAVAILABLE, "Vorschau gerade nicht verfügbar."),
        "busy": (status.HTTP_503_SERVICE_UNAVAILABLE, "Vorschau gerade ausgelastet — gleich noch einmal."),
    }.get(exc.reason, (status.HTTP_502_BAD_GATEWAY, "Das Ratsinfo hat die Unterlage nicht geliefert."))
    return HTTPException(code, text)


@router.get("/documents/{document_id}/pages")
def document_pages(document_id: int, request: Request, user: dict = Depends(require_active),
                   store: CouncilStore = Depends(get_council_store)) -> DocumentPages:
    """Wie viele Seiten eine Unterlage hat — aus dem Steckbrief, sonst aus dem PDF."""
    quelle, cache = _seitenbild_quelle(store, document_id)
    if quelle.get("n_pages"):
        return {"document_id": quelle["document_id"], "n_pages": int(quelle["n_pages"])}
    page_image_limiter.check(request, subject=user["id"])
    try:
        n = page_images.page_count(cache, quelle["document_id"], quelle["url"])
    except page_images.NoPreview as exc:
        raise _keine_vorschau(exc) from exc
    return {"document_id": quelle["document_id"], "n_pages": n}


@router.get("/documents/{document_id}/page/{page}", response_class=JpegResponse, responses=SEITENBILD_JPEG)
def document_page_image(document_id: int, page: int, request: Request, w: int = 640,
                        user: dict = Depends(require_active),
                        store: CouncilStore = Depends(get_council_store)) -> FileResponse:
    """Eine Seite einer Unterlage als Bild — gerendert einmal, dann aus der Ablage."""
    if w not in page_images.WIDTHS:
        raise HTTPException(status.HTTP_422_UNPROCESSABLE_ENTITY, f"w muss {page_images.WIDTHS} sein.")
    if page < 1:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "Diese Seite gibt es nicht.")
    quelle, cache = _seitenbild_quelle(store, document_id)
    page_image_limiter.check(request, subject=user["id"])
    try:
        pfad = page_images.page_image(cache, quelle["document_id"], quelle["url"], page, w)
    except page_images.NoPreview as exc:
        raise _keine_vorschau(exc) from exc
    # Eine getfile-Kennung nennt ein festes Dokument: Die Seite ändert sich nie.
    return FileResponse(pfad, media_type="image/jpeg",
                        headers={"Cache-Control": "private, max-age=2592000, immutable"})


# ---- Vorgänge verfolgen (Design 28a/W1) ----

def _stations_signature(rows: list[dict]) -> str:
    """Vergleichbarer Fingerabdruck der Beratungsfolge.

    Datum, Gremium und Ergebnis — mehr braucht der Vergleich nicht, und weniger
    wäre zu grob: Eine Station gilt auch dann als neu, wenn nur das Ergebnis
    nachgetragen wurde. Genau das ist die Nachricht, auf die man wartet.
    """
    return json.dumps(
        [f"{r.get('date') or ''}|{r.get('committee') or ''}|{r.get('result') or ''}" for r in rows],
        ensure_ascii=False,
    )


@router.get("/follows")
def list_follows(
    user: dict = Depends(require_active),
    store: CouncilStore = Depends(get_council_store),
    ratslotse: Store = Depends(get_store),
) -> TemplateFollows:
    """Verfolgte Vorgänge mit ihrem aktuellen Stand — die Beratungsfolge liegt
    in der anderen Datenbank, deshalb hier je Follow eine Abfrage (die Zahl
    ist nutzergemacht und klein)."""
    today = date.today().isoformat()
    out = []
    for f in ratslotse.get_vorlage_follows(user["id"]):
        stations = store.get_beratungen(f["kvonr"])
        naechste = next((b for b in stations if b.get("date") and b["date"] > today), None)
        letzte = next((b for b in reversed(stations) if b.get("date") and b["date"] <= today), None)
        entry: TemplateFollow = {
            **f,
            "url": _vorlage_url(f["kvonr"]),
            "n_stationen": len(stations),
            "naechste": naechste,
            "letzte": letzte,
            "matter_title": topic_page.display_title(f.get("title")) or f.get("template_number") or "",
            "last_page": _station_page(store, f, letzte),
            "next_page": _station_page(store, f, naechste),
        }
        out.append(entry)
    return {"follows": out}


def _station_page(store: CouncilStore, follow: dict, stop: dict | None) -> FollowStationPage | None:
    """Where a station of a followed template stands on Ratslotse: its decision
    with the outcome, else the agenda item, else the session. ``None`` without
    a session — a date the calendar has, but no agenda."""
    ksinr = stop.get("ksinr") if stop else None
    if not ksinr:
        return None
    decision_id = store.template_decision_ids(follow.get("template_number") or "", [ksinr]).get(ksinr)
    if decision_id is not None:
        decision = store.get_decision(decision_id)
        return {"ksinr": ksinr, "decision_id": decision_id, "item_number": None,
                "outcome": decision.get("outcome") if decision else None,
                "has_protocol": store.has_protocol(ksinr)}
    item = next((i for i in store.agenda_items(ksinr)
                 if i.get("kvonr") == follow["kvonr"] and i.get("is_public")), None)
    return {"ksinr": ksinr, "decision_id": None, "outcome": None,
            "item_number": item["item_number"] if item else None,
            "has_protocol": store.has_protocol(ksinr)}


@router.post("/template/{kvonr}/follow", status_code=status.HTTP_201_CREATED)
def follow_vorlage(
    kvonr: int,
    request: Request,
    user: dict = Depends(require_active),
    store: CouncilStore = Depends(get_council_store),
    ratslotse: Store = Depends(get_store),
) -> TemplateFollowed:
    v = store.get_vorlage(kvonr)
    if not v:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "Vorlage nicht gefunden.")
    # Den heutigen Stand mitschreiben: Was schon dasteht, ist keine Neuigkeit.
    is_new = ratslotse.follow_vorlage(
        user["id"], kvonr,
        template_number=v.get("template_number") or "", title=v.get("title") or "",
        stations=_stations_signature(store.get_beratungen(kvonr)),
    )
    if is_new:  # a second tap on the same bell is no second follow
        ratslotse.record_activity(user["id"], "template_follow", client_kind(request))
    return {"kvonr": kvonr, "following": True}


@router.delete("/template/{kvonr}/follow")
def unfollow_vorlage(
    kvonr: int,
    user: dict = Depends(require_active),
    ratslotse: Store = Depends(get_store),
) -> TemplateUnfollowed:
    if ratslotse.unfollow_vorlage(user["id"], kvonr):
        ratslotse.take_back_activity(user["id"], "template_follow")
    return {"kvonr": kvonr, "following": False}


@router.get("/analysis", response_model=AnalysisData)
def analysis(request: Request, user: dict = Depends(require_active),
             store: CouncilStore = Depends(get_council_store),
             ratslotse: Store = Depends(get_store)) -> Response:
    """For the iOS app only; the web page reads ``/factions`` since 12/2026.
    Party behaviour: topic heatmap, success rates, contention, alliances —
    plus Erfolgsquoten der eingereichten Fraktions-Anträge (aus den Anlagen)."""
    ratslotse.record_activity(user["id"], "analysis", client_kind(request))  # Admin-Statistik (20a)
    return response_cache.cached_json("council.analysis", [store], AnalysisData,
                                      lambda: _analysis(store))


@router.get("/factions", response_model=FactionOverview)
def factions(request: Request, user: dict = Depends(require_active),
             store: CouncilStore = Depends(get_council_store),
             ratslotse: Store = Depends(get_store)) -> Response:
    """The council faction by faction: seats, motions, where the programmes
    disagree, amendments of the last term (``app/faction_overview.py``)."""
    ratslotse.record_activity(user["id"], "analysis", client_kind(request))
    return response_cache.cached_json("council.factions", [store], FactionOverview,
                                      lambda: faction_overview.build(store))


@router.get("/factions/previous/{key}")
def previous_faction_motions(key: str, user: dict = Depends(require_active),
                             store: CouncilStore = Depends(get_council_store)) -> PreviousMotions:
    """The motions one faction made in the last term — exactly those the table
    in ``/factions`` counts."""
    by_key = response_cache.cached("council.previous_motions", [store],
                                   lambda: faction_overview.previous_motions(store))
    if key not in by_key:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "Fraktion nicht gefunden.")
    return {"motions": by_key[key]}


def _party_analysis(store: CouncilStore) -> dict:
    """``party_analysis()`` einmal je Datenstand — für ``/analysis`` und den
    Parteifilter ``/parties``. CPU-gebunden (gut 1.200 Texte, 16.000
    Regex-Suchen, 20 ms) und für alle gleich. Geteilt: nicht verändern."""
    return response_cache.cached("council.party_analysis", [store],
                                 store.party_analysis)


def _analysis(store: CouncilStore) -> AnalysisData:
    # Ein neues dict: Das Ergebnis von `party_analysis` ist geteilt (s. oben).
    data = {**_party_analysis(store)}
    data["field_labels"] = {k: POLICY_FIELDS[k][0] for k in data["topic_matrix"]["fields"]}
    data["antrag_stats"] = store.antrag_stats()
    return cast(AnalysisData, data)


@router.get("/finance", response_model=Finances)
def finance(_user: dict = Depends(require_active), store: CouncilStore = Depends(get_council_store)) -> Response:
    """Largest € decisions + recognised volume per policy field (excl. accounting reports)."""
    # Einmal je Datenstand und vorserialisiert (app/response_cache.py).
    return response_cache.cached_json("council.finance", [store], Finances,
                                      lambda: _finance(store))


def _finance(store: CouncilStore) -> Finances:
    by_field = store.money_by_field()
    return {
        "decisions": store.largest_financial_decisions(limit=25),
        "by_field": by_field,
        "field_labels": {r["field"]: POLICY_FIELDS[r["field"]][0] for r in by_field},
    }


@router.get("/trends")
def trends(_user: dict = Depends(require_active), store: CouncilStore = Depends(get_council_store)) -> TrendData:
    """Council activity over time: decisions + € volume per quarter by field, emerging tags."""
    data = store.activity_trends()
    data["field_labels"] = {k: POLICY_FIELDS[k][0] for k in data["fields"]}
    return data


@router.get("/trends/overview", response_model=TrendsOverview)
def trends_overview(request: Request, user: dict = Depends(require_active),
                    store: CouncilStore = Depends(get_council_store),
                    ratslotse: Store = Depends(get_store)) -> Response:
    """What comes up more and less often, what stays, where the council is
    divided, how long it sits (``app/trends_page.py``)."""
    ratslotse.record_activity(user["id"], "trends", client_kind(request))
    return response_cache.cached_json("council.trends_overview", [store], TrendsOverview,
                                      lambda: trends_page.build(store))


def _trend_word(q: str, request: Request, user: dict | None) -> Word:
    word = None if person_lock.search_blocked(q) else parse_word(q)
    if word is None:
        raise HTTPException(422, "Gib ein Wort ein, das für ein Thema steht, zum Beispiel „Stadion“.")
    if user:
        trend_word_limiter.check(request, subject=user["id"])
    else:
        trend_word_guest_limiter.check(request)
    return word


@router.get("/trends/words", response_model=TrendWordStart)
def trend_words(store: CouncilStore = Depends(get_council_store)) -> Response:
    """The word search as it opens — public (page ``/analyse``)."""
    return response_cache.cached_json("council.trend_words", [store], TrendWordStart,
                                      lambda: trends_page.word_start(store))


@router.get("/trends/word", response_model=TrendWord)
def trend_word(request: Request, q: str = Query(max_length=80), user: dict | None = Depends(optional_user),
               store: CouncilStore = Depends(get_council_store)) -> Response:
    """One word year by year: on the agendas and in the debates. Public since
    12/2026 (Tim, 28.12.2026), guests are limited per address."""
    word = _trend_word(q, request, user)
    try:
        return response_cache.cached_json("council.trend_word", [store], TrendWord,
                                          lambda: trends_page.word_history(store, word),
                                          key=word.text.lower(), maxsize=64)
    except trends_page.TooCommon:
        raise HTTPException(422, "Dieses Wort steht fast überall. Nimm ein genaueres.") from None


@router.get("/trends/word/items", response_model=TrendWordItems)
def trend_word_items(request: Request, year: int, q: str = Query(max_length=80),
                     source: Literal["agenda", "debate"] = "agenda",
                     user: dict | None = Depends(optional_user),
                     store: CouncilStore = Depends(get_council_store)) -> Response:
    """The agenda items behind one bar of the word search — public."""
    word = _trend_word(q, request, user)
    try:
        return response_cache.cached_json("council.trend_word_items", [store], TrendWordItems,
                                          lambda: trends_page.word_items(store, word, source, year),
                                          key=(word.text.lower(), source, year), maxsize=64)
    except trends_page.TooCommon:
        raise HTTPException(422, "Dieses Wort steht fast überall. Nimm ein genaueres.") from None


@router.get("/field-recaps")
def field_recaps(_user: dict = Depends(require_active), store: CouncilStore = Depends(get_council_store)) -> PolicyFieldRecaps:
    """Auto-generated plain-language recaps per policy field ("Was bewegte den Rat im Bereich X?")."""
    recaps = store.get_field_recaps()
    for r in recaps:
        r["field_label"] = POLICY_FIELDS.get(r["policy_field"], (r["policy_field"],))[0]
    return {"recaps": recaps}


@router.get("/entities")
def entities_list(kind: str = "", _user: dict = Depends(require_active),
                  store: CouncilStore = Depends(get_council_store)) -> Entities:
    """Directory of named entities (projects/places/organizations), most-referenced first."""
    return {"entities": store.list_entities(limit=400, kind=kind)}


@router.get("/entities-map")
def entities_map(request: Request, user: dict = Depends(require_active),
                 store: CouncilStore = Depends(get_council_store),
                 ratslotse: Store = Depends(get_store)) -> EntitiesMap:
    """Geocodierte Themen und belastbare Beschlussorte für die Stadtkarte."""
    ratslotse.record_activity(user["id"], "map", client_kind(request))  # Admin-Statistik (20a)
    return {"entities": store.city_map_points()}


@router.get("/public-stats")
def public_stats(store: CouncilStore = Depends(get_council_store)) -> PublicNumbers:
    """Aggregate headline counts for the public landing page — no auth, no content."""
    return store.public_stats()


# Personen-Lexikon für die Badges im Antwort-Text (Tims Wunsch 12.08.).
# Public wie public-stats: Die geteilten Antwort-Seiten (app/g) brauchen es
# ohne Konto, und der Inhalt sind amtliche RIS-Daten. Bis 11/2026 ein eigener
# Prozess-Cache mit sechs Stunden TTL, an dem der Steckbrief der Beteiligungen
# vorbeirechnete (50 ms je Aufruf); jetzt einmal je Datenstand und Tag für
# beide — das Lexikon rechnet mit „zwölf Monate zurück".
def _personen_lexikon(store: CouncilStore) -> list[dict]:
    """``personen_lexikon()`` einmal je Datenstand. Geteilt: nicht verändern."""
    return response_cache.cached("council.people_directory", [store],
                                 lambda: store.personen_lexikon(_list_members(store)))


def _person_pages(store: CouncilStore) -> dict[str, str]:
    """Slug → name of everybody ``/council/person`` has a page for: a seat or
    an advisory membership, or an office in the administration."""
    return {p["slug"]: p["name"] for p in _personen_lexikon(store)
            if p["art"] in ("council", "advisory") or (p["art"] == "city" and p["role"])}


@router.get("/people-directory", response_model=PeopleDirectory)
def personen_lexikon(store: CouncilStore = Depends(get_council_store),
                     administration: bool = Query(
                         False, description="Nur Verwaltungsleute mit erkanntem Amt "
                         "(art=city mit role) — die Handvoll Einträge, die das "
                         "Personenverzeichnis zeigt, statt des ganzen Lexikons.")) -> Response:
    return response_cache.cached_json(
        "council.people_directory.json",
        [store],
        PeopleDirectory,
        lambda: _people_directory_view({"people": _personen_lexikon(store)}, administration),
        key=administration,
        maxsize=2,
        headers={"Cache-Control": "public, max-age=21600"},
    )


def _people_directory_view(answer: PeopleDirectory, administration: bool) -> PeopleDirectory:
    """Die fertige Lexikon-Antwort, auf Wunsch auf die Verwaltung mit Amt
    eingeschränkt. Das Personenverzeichnis brauchte von 263 KB genau diese
    Einträge (dieselbe Bedingung stand vorher im Browser). Gefiltert wird in
    eine NEUE Liste — die zwischengespeicherte bleibt unangetastet."""
    if not administration:
        return answer
    return {"people": [p for p in answer["people"] or []
                       if p.get("art") == "city" and p.get("role")]}


# ---- Link-Vorschau (Design 29a, P1) ----
# Wortlaut der Ergebnisse für die eine Zeile, die WhatsApp & Co. anzeigen.
_PREVIEW_OUTCOME = {
    "accepted": "angenommen",
    "rejected": "abgelehnt",
    "postponed": "vertagt",
    "noted": "zur Kenntnis genommen",
    "no_decision": "ohne Beschluss",
    "settled": "als behandelt erklärt",
}


def _preview_datum(iso: str | None) -> str:
    """„2026-06-01" → „01.06.2026"; leer bleibt leer."""
    teile = str(iso or "")[:10].split("-")
    return f"{teile[2]}.{teile[1]}.{teile[0]}" if len(teile) == 3 else ""


_MONATE = ("Januar", "Februar", "März", "April", "Mai", "Juni", "Juli", "August",
           "September", "Oktober", "November", "Dezember")


def _datum_lang(iso: str | None) -> str:
    """„2024-06-17" → „17. Juni 2024"; leer bleibt leer.

    For titles and descriptions in search hits: people and AI searches write
    a date out („Ratssitzung 17. Juni 2024"), and another Oldenburg site that
    ChatGPT cited instead of us (12/2026) titles its pages that way. The
    preview card for messengers keeps the short form.
    """
    teile = str(iso or "")[:10].split("-")
    if len(teile) != 3 or not all(x.isdigit() for x in teile) or not 1 <= int(teile[1]) <= 12:
        return ""
    return f"{int(teile[2])}. {_MONATE[int(teile[1]) - 1]} {teile[0]}"


#: The head of the description already names the city.
_STADT_IM_TITEL_RE = re.compile(r"\s*(?:der Stadt Oldenburg\s*)?\(Oldb\)")


def _themen_satz(kopf: str, themen: list[str], grenze: int = 300) -> str:
    """„Rat der Stadt Oldenburg am 17. Juni 2024: A; B; C und 30 weitere
    Punkte." — as many topics as fit, each cut to a readable length."""
    kurz = [_kuerzen(_STADT_IM_TITEL_RE.sub("", t).strip(), 60) for t in themen]
    gezeigt: list[str] = []
    for t in kurz:
        rest = len(kurz) - len(gezeigt) - 1
        schluss = len(f" und {rest} weitere Punkte.") if rest else 1
        if gezeigt and len(f"{kopf}: " + "; ".join([*gezeigt, t])) + schluss > grenze:
            break
        gezeigt.append(t)
    rest = len(kurz) - len(gezeigt)
    satz = f"{kopf}: " + "; ".join(gezeigt)
    if rest:
        satz += f" und {rest} {'weiterer Punkt' if rest == 1 else 'weitere Punkte'}"
    return satz + "."


def _kuerzen(text: str, grenze: int) -> str:
    """Auf Wortgrenze kürzen, mit Auslassungszeichen.

    Beschlusstitel aus dem Ratsinformationssystem werden sehr lang — der volle
    Amtstitel eines Bebauungsplans kommt auf über 250 Zeichen. Messenger und
    Suchmaschinen zeigen aber nur die ersten rund 60–90; ungekürzt sieht die
    Vorschaukarte aus wie ein Fehler.
    """
    text = text.strip()
    if len(text) <= grenze:
        return text
    schnitt = text[:grenze].rsplit(" ", 1)[0].rstrip(" ,;:–-")
    return f"{schnitt or text[:grenze].rstrip()}…"


def _page_title(lead: str, *, committee: str | None = None, date: str = "") -> str:
    """The `<title>` of a public council page, as opposed to the preview card.

    The card title is cut for messengers and says neither where nor when.
    Search engines and the agents behind AI searches pick a hit from a result
    list by its title, so it names the body, the city and the date as well —
    measured 06.12.2026: "…Ausnahmegenehmigungen für Anwohner im… —
    angenommen" carried no "Oldenburg" at all.
    """
    place = f"{committee} der Stadt Oldenburg" if committee else ""
    where = ", ".join(x for x in (place, date) if x)
    return " · ".join(x for x in (lead, where) if x) + " | Ratslotse"


def _decision_search_title(title: str, result: str | None, date: str) -> str:
    """Keep the official subject ahead of attribution and procedural detail.

    A linked street can be incidental. Never replace the subject with the
    first entity (ordered by popularity) or a broad policy category.
    """
    subject = re.sub(r"\s*\([^()]*\bvom \d{1,2}\.\d{1,2}\.\d{4}\)\s*$", "", title) or title
    lead = _kuerzen(" ".join(subject.split()), 65)
    location = "" if "oldenburg" in lead.casefold() else "Oldenburg"
    context = ", ".join(part for part in (location, date) if part)
    return " · ".join(part for part in (lead, result, context) if part) + " | Ratslotse"


@router.get("/preview/{kind}/{key:path}")
def preview(kind: str, key: str, store: CouncilStore = Depends(get_council_store)) -> SharePreview:
    """Titel + Kurzfassung für die Link-Vorschau — **ohne Anmeldung**.

    Teilen ist die Kernhandlung der App, aber bislang zeigte jeder geteilte Link
    denselben Werbetext: In einer Elterngruppe landeten fünf Beschlüsse als fünf
    identische Kacheln. Die Vorschau baut `generateMetadata` im Frontend aus
    den Kartendaten und, falls vorhanden, den separaten Suchtexten.
    Grundlage sind ausschließlich öffentliche Ratsinformationen. Persönliche
    Daten aus Nutzerkonten sind hier nicht erreichbar.
    """
    if kind == "decision":
        d = store.get_decision(int(key)) if key.isdigit() else None
        if not d:
            raise HTTPException(status.HTTP_404_NOT_FOUND, "Beschluss nicht gefunden.")
        title = (d.get("title") or "Beschluss des Oldenburger Stadtrats").strip()
        result = _PREVIEW_OUTCOME.get(d.get("outcome") or "")
        search_title = _decision_search_title(title, result, _preview_datum(d.get("session_date")))
        satz = (d.get("simple_summary") or d.get("summary") or d.get("official_text") or "").strip()
        # Erst kürzen, dann das Ergebnis anhängen: Es ist die wertvollste
        # Information der Karte und darf nie dem Rotstift zum Opfer fallen.
        title = _kuerzen(title, 90)
        # Ohne Beschlusstext blieb hier „Gremium · Datum." stehen — ein Satz,
        # der mitten im Nichts endet. Dann lieber sagen, was die Seite bietet.
        if not satz:
            satz = "Tagesordnungspunkt, Ergebnis und Zusammenhang im Ratslotse."
        card = f"{title} — {result}" if result else title
        datum = _datum_lang(d.get("session_date"))
        ort = d.get("committee") or "Stadt Oldenburg"
        if "oldenburg" not in ort.casefold():
            ort += " der Stadt Oldenburg"
        wann = f"{ort} am {datum}" if datum else ort
        # The outcome is stated only as the council info system records it —
        # no outcome, no claim.
        kopf_lang = f"{wann} – {result}." if result else f"{wann}."
        preview_data: SharePreview = {
            "title": card,
            "page_title": search_title,
            "description": _kuerzen(f"{kopf_lang} {satz}", 220),
        }
        if d.get("seo_title") and d.get("seo_description"):
            preview_data["page_title"] = d["seo_title"]
            preview_data["page_description"] = d["seo_description"]
        return preview_data

    if kind == "punkt":
        # Schlüssel „ksinr|Nummer" — ein Punkt ist nur in seiner Sitzung eindeutig.
        ksinr_roh, _, nummer = key.partition("|")
        punkt = (store.agenda_item_subject(int(ksinr_roh), nummer)
                 if ksinr_roh.isdigit() and nummer else None)
        if not punkt:
            raise HTTPException(status.HTTP_404_NOT_FOUND, "Tagesordnungspunkt nicht gefunden.")
        from council import course as _course  # noqa: PLC0415
        titel = _kuerzen(_course.strip_result(punkt["title"]) or "Tagesordnungspunkt", 90)
        card = f"{punkt['item_number']} · {titel}"
        return {
            "title": card,
            "page_title": _page_title(card, committee=punkt["committee"],
                                      date=_datum_lang(punkt["session_date"])),
            "description": (f"{punkt['committee']} · {_datum_lang(punkt['session_date'])}. "
                            "Worum es geht, die Vorgeschichte und die Unterlagen im Ratslotse.")[:300],
        }

    if kind == "person":
        _not_gone(key)
        return _person_preview(store, key)

    if kind == "ort":
        place = store.resolve_place(key)
        if not place:
            raise HTTPException(status.HTTP_404_NOT_FOUND, "Ort nicht gefunden.")
        n = store.count_decisions(district=place.id)
        card = f"{place.name} – {places.kind_label(place.kind)}"
        return {
            "title": card,
            "page_title": _page_title(card),
            "description": (
                f"{place.description or 'Ort im Ratslotse-Ortskatalog.'} "
                f"{n} {'Beschluss' if n == 1 else 'Beschlüsse'} mit belegtem Ortsbezug."
            )[:300],
        }

    if kind == "thema":
        from council import themenakten as _themenakten
        e = _themenakten.topic_detail(store, key)
        if not e:
            raise HTTPException(status.HTTP_404_NOT_FOUND, "Thema nicht gefunden.")
        if features.an("themenseiten"):
            dossier = _themenakten.dossier_for_page(store, key)
            if dossier is not None:
                title = dossier.title
                page_lead = (
                    title
                    if "oldenburg" in title.casefold()
                    else f"{title} · Oldenburger Stadtrat"
                )
                karte: SharePreview = {
                    "title": title,
                    "page_title": _page_title(page_lead),
                    "description": dossier.public_description or dossier.description,
                }
                if bild := _themenakten.preview_image(dossier):
                    karte["image"] = cast(PreviewImage, bild)
                return karte
        ent = e["entity"]
        n = ent.get("n") or 0
        count = f"{n} {'Beschluss' if n == 1 else 'Beschlüsse'}"
        return {
            "title": f"{ent['name']} — {count}",
            "page_title": _page_title(f"{ent['name']} — {count} im Oldenburger Stadtrat"),
            "description": (
                f"Was der Oldenburger Stadtrat zu „{ent['name']}“ entschieden hat — "
                "alle Beschlüsse auf einer Seite, verständlich zusammengefasst."
            ),
        }

    if kind == "sitzung":
        s = store.get_session(int(key)) if key.isdigit() else None
        if not s:
            raise HTTPException(status.HTTP_404_NOT_FOUND, "Sitzung nicht gefunden.")
        date = _datum_lang(s.get("session_date"))
        kopf = f"{s['committee']} der Stadt Oldenburg" + (f" am {date}" if date else "")
        themen = store.session_topics(int(key))
        return {
            "title": f"{s['committee']} am {date}" if date else s["committee"],
            "page_title": f"{kopf} — Tagesordnung und Beschlüsse | Ratslotse",
            # The topics, not a sentence that fits every session: a search hit
            # for „Bezahlkarte" has to find something to recognise it by.
            "description": (_themen_satz(kopf, themen) if themen else (
                "Tagesordnung und Beschlüsse der Sitzung"
                + (f" am {date}" if date else "")
                + f" ({s['committee']}) — im Ratslotse verständlich aufbereitet.")),
        }

    raise HTTPException(status.HTTP_404_NOT_FOUND, "Unbekannte Vorschau-Art.")


# ---- Sitemap (search engines and AI search agents) ----
# Public on purpose, like `preview`: it lists addresses of pages that anyone
# can read without an account, nothing else. The frontend turns it into
# `/sitemap.xml` (web/frontend/app/sitemap.xml) and caches it for an hour;
# here every answer is built once per data state (app/response_cache.py), so
# a crawler fetching the sitemap a thousand times costs one query each.

#: Years outside this range cannot hold sessions; they get a 404 instead of a
#: query (and a cache entry) per invented year.
_SITEMAP_YEARS = range(2000, 2100)


@router.get("/sitemap")
def sitemap_index(store: CouncilStore = Depends(get_council_store)) -> SitemapIndex:
    """The years with public council pages, each with its page count and the
    date of its newest change."""
    items = features.an("punkt-seite")
    return cast(SitemapIndex, response_cache.cached(
        "council.sitemap", [store],
        lambda: {"years": store.sitemap_years(with_items=items), "items": items},
        key=items, maxsize=2, per_day=False))


def _topics_by_name(store: CouncilStore, query: str, *, limit: int = 6, at_least: int = 1) -> list[dict]:
    """The topic pages a search shows above its hits; a curated page no entity
    stands for comes first — it covers what the single entities are part of."""
    if person_lock.search_blocked(query):
        return []
    from council import themenakten as _themenakten
    own = [{k: p[k] for k in ("slug", "name", "kind", "n")}
           for p in _themenakten.pages_without_entity(store, query)] if query.strip() else []
    return (own + store.topics_by_name(query, limit=limit, at_least=at_least))[:limit]


@router.get("/sitemap/topics")
def sitemap_topics(store: CouncilStore = Depends(get_council_store)) -> SitemapTopics:
    """Topic pages (entities with at least one decision, never people) and the
    curated pages no entity stands for."""
    from council import themenakten as _themenakten

    def pages() -> dict:
        own = [{"slug": p["slug"], "lastmod": p["lastmod"]}
               for p in _themenakten.pages_without_entity(store) if p["lastmod"]]
        return {"topics": sorted(store.sitemap_topics() + own, key=lambda t: t["slug"])}

    return cast(SitemapTopics, response_cache.cached("council.sitemap_topics", [store], pages, per_day=False))


@router.get("/sitemap/people")
def sitemap_people(store: CouncilStore = Depends(get_council_store)) -> SitemapPeople:
    """Person pages of everyone who held a council mandate or an office in the
    administration (``CouncilStore.public_people``)."""
    return cast(SitemapPeople, response_cache.cached(
        "council.sitemap_people", [store], lambda: {"people": store.sitemap_people()}))


@router.get("/sitemap/{year}")
def sitemap_year(year: int, store: CouncilStore = Depends(get_council_store)) -> SitemapYearPages:
    """All public pages of one year (by session date): decisions, sessions
    and — with the flag ``punkt-seite`` — public agenda items."""
    if year not in _SITEMAP_YEARS:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "Kein Jahr mit Sitzungen.")
    items = features.an("punkt-seite")
    return cast(SitemapYearPages, response_cache.cached(
        "council.sitemap_year", [store], lambda: store.sitemap_year(year, with_items=items),
        key=(year, items), maxsize=24, per_day=False))


@router.get("/indexnow-key/{file}", response_class=KeyFileResponse, responses=INDEXNOW_KEY_FILE)
def indexnow_key_file(file: str) -> Response:
    """The key file IndexNow asks for — public, like the sitemap.

    A search engine believes a list of changed addresses only after it has
    read the key at `https://ratslotse.de/<key>.txt`; `next.config.mjs` passes
    exactly that address through to here. Only the right name gets an answer,
    so the address does not give the key away to anyone who does not know it.
    """
    key = indexnow.key()
    if not key or not hmac.compare_digest(file.encode(), f"{key}.txt".encode()):
        raise HTTPException(status.HTTP_404_NOT_FOUND, "Nicht gefunden.")
    return Response(content=key, media_type="text/plain; charset=utf-8",
                    headers={"Cache-Control": "public, max-age=3600"})


# ---- The council archive and the public search (no account) ----
# The ways INTO the public council pages: before 12/2026 a session page was
# reachable only from a decision or the sitemap, and the search needed an
# account. An agent asked "what did Oldenburg decide about X" had nothing to
# fill in. Both stay deliberately plain — the search in the app with its
# filters, topics and the AI question stays behind the sign-in.

#: Results per page of the public search.
PUBLIC_SEARCH_LIMIT = 20


@router.get("/archive")
def archive_index(store: CouncilStore = Depends(get_council_store)) -> ArchiveIndex:
    """Every committee and every year with sessions — public."""
    return cast(ArchiveIndex, response_cache.cached(
        "council.archive", [store],
        lambda: {"committees": store.archive_committees(), "years": store.archive_years(),
                 "closed": committee_page.closed_committees(store),
                 "renamed": sorted(committee_page.RENAMED)},
        per_day=False))


@router.get("/committee")
def committee_detail(
    name: str = Query(..., min_length=1, max_length=200),
    store: CouncilStore = Depends(get_council_store),
) -> CommitteeProfile:
    """Who sits in a committee, what it decided lately and when it meets next —
    public (page `/council/archiv?gremium=…`)."""
    key = name.strip()

    def build() -> CommitteeProfile:
        detail = committee_page.committee_detail(store, key, date.today())
        if detail is None:
            raise HTTPException(status.HTTP_404_NOT_FOUND, "Gremium nicht gefunden.")
        return detail
    return response_cache.cached("council.committee", [store], build, key=(key,), maxsize=64)


@router.get("/feed")
def decision_feed(
    committee: str = Query("", max_length=200),
    store: CouncilStore = Depends(get_council_store),
) -> DecisionFeed:
    """The 50 newest decisions — public, for the Atom feed `/feed.xml`. With
    ``committee`` only that committee's; an unknown committee is a 404, not
    an empty feed a reader would keep polling."""
    name = committee.strip() or None

    def build() -> DecisionFeed:
        if name is not None and name not in {c["name"] for c in store.archive_committees()}:
            raise HTTPException(status.HTTP_404_NOT_FOUND, "Gremium nicht gefunden.")
        entries: list[FeedDecision] = [
            {"id": r["id"], "title": r["title"] or "", "outcome": r["outcome"],
             "outcome_label": _PREVIEW_OUTCOME.get(r["outcome"] or ""), "summary": r["summary"],
             "ksinr": r["ksinr"], "committee": r["committee"] or "", "session_date": r["session_date"],
             "changed_at": r["changed_at"]}
            for r in store.decision_feed(committee=name, limit=50)]
        return {"committee": name, "entries": entries}
    return response_cache.cached("council.decision_feed", [store], build,
                                 key=(name,), maxsize=128, per_day=False)


@router.get("/archive/sessions")
def archive_sessions(
    committee: str = Query("", max_length=200),
    year: int | None = Query(None, ge=2000, le=2099),
    store: CouncilStore = Depends(get_council_store),
) -> ArchiveSessions:
    """The sessions of one committee or one year — public. One of the two is
    required: all 2,400 sessions at once are no page."""
    name = committee.strip() or None
    if name is None and year is None:
        raise HTTPException(status.HTTP_400_BAD_REQUEST, "Gremium oder Jahr angeben.")

    def build() -> dict:
        rows = store.archive_sessions(committee=name, year=year)
        if not rows:
            raise HTTPException(status.HTTP_404_NOT_FOUND, "Keine Sitzungen gefunden.")
        return {"committee": name, "year": year, "sessions": rows}
    return cast(ArchiveSessions, response_cache.cached(
        "council.archive_sessions", [store], build, key=(name, year), maxsize=128, per_day=False))


def _kurz(text: str | None, grenze: int = 300) -> str | None:
    """A summary for a result line: whole sentences up to ``grenze``."""
    text = " ".join((text or "").split())
    if not text:
        return None
    if len(text) <= grenze:
        return text
    cut = text[:grenze]
    end = cut.rfind(". ")
    return cut[:end + 1] if end > grenze // 3 else _kuerzen(text, grenze)


@router.get("/public-search")
def public_search(
    request: Request,
    q: str = Query("", max_length=200),
    offset: int = Query(0, ge=0, le=2000),
    sort: Literal["date_desc", "importance", "preview"] = Query(
        "date_desc", description="`date_desc`: newest first. `importance`: what reaches far first, older ones "
        "losing weight. `preview`: for a list with room for three — the words in the title first, then "
        "by importance; not for paging."),
    group: str = Query("", pattern="^(|matter)$"),
    store: CouncilStore = Depends(get_council_store),
) -> PublicSearch:
    """Keyword search without an account — decisions (newest first, unless
    ``sort`` says otherwise) and topic pages whose name matches. Public,
    rate-limited per address. With ``group=matter`` one entry per matter, see
    ``decisions``."""
    q = " ".join(q.split())
    if len(q) < 2:
        return {"q": q, "searched": q, "total": 0, "offset": offset, "limit": PUBLIC_SEARCH_LIMIT,
                "decisions": [], "topics": [], "topic": None}
    public_search_limiter.check(request)
    # A question becomes its keywords (council/decision_search.py).
    words = keywords_of_question(q)
    searched = store.street_split(words)
    matters_total: int | None = None
    stations: dict[int, list[DecisionStation]] = {}
    preview = sort == "preview"
    if group:
        total, matters_total, rows, stations = _search_by_matter(
            store, lambda: store.matching_decision_ids(words),
            narrowed=False, sort="importance" if preview else sort, limit=PUBLIC_SEARCH_LIMIT, offset=offset)
    else:
        total = store.count_decisions(words, "", "", "", "", "", "", "")
        rows = store.search_decisions(words, "", "", "", "", "", "", "",
                                      sort="importance" if preview else sort,
                                      limit=PUBLIC_SEARCH_LIMIT * (3 if preview and offset == 0 else 1), offset=offset)
        if preview and offset == 0:
            rows = title_hits_first(rows, words)[:PUBLIC_SEARCH_LIMIT]
    decisions: list[PublicSearchDecision] = [{
        "id": r["id"], "title": r.get("title"), "committee": r.get("committee"),
        "session_date": r.get("session_date"), "outcome": r.get("outcome"),
        "item_number": r.get("item_number"), "template_number": r.get("template_number"),
        "ksinr": r.get("ksinr"),
        "summary": _kurz(r.get("simple_summary") or r.get("summary")),
    } for r in rows]
    topics = cast(list[PublicSearchTopic], _topics_by_name(store, searched)) if offset == 0 else []
    out: PublicSearch = {"q": q, "searched": searched, "total": total, "offset": offset,
                         "limit": PUBLIC_SEARCH_LIMIT, "decisions": decisions, "topics": topics,
                         "topic": cast(PublicSearchTopic | None, landing_content.topic_named(store, searched))
                         if offset == 0 else None}
    if matters_total is not None:
        out["matters_total"] = matters_total
        if offset == 0:
            out["topic_page"], out["topics"] = _topic_page_first(store, searched, topics)
        for d in decisions:
            d["stations"] = stations.get(d["id"], [])
    return out


@router.get("/entity/{slug}")
def entity(slug: str, store: CouncilStore = Depends(get_council_store)) -> EntityDetail:
    """An entity ('Themen-') page: all its decisions plus money/parties/field aggregates.

    Ohne Anmeldung lesbar — es ist eine der geteilten Detailseiten, und alles
    hier ist eine Aggregation öffentlicher Ratsdaten (s. `decision_detail`).
    """
    from council import themenakten as _themenakten
    data = _themenakten.topic_detail(store, slug)
    if not data:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "Thema nicht gefunden.")
    data["field_labels"] = {f["field"]: POLICY_FIELDS[f["field"]][0]
                            for f in data["fields"] if f["field"] in POLICY_FIELDS}
    # Verwandte Themen (council.related, vorberechnet). Nach dem kanonischen Slug
    # nachschlagen — bei einem zusammengeführten Alias hängen die Nachbarn am Kanon.
    data["related"] = store.related_entities(data["entity"]["slug"])
    # Ist das Thema eine Schule der Schulstatistik, kommen ihre Zahlen mit
    # (kuratierte Zuordnung `schulstatistik.THEMEN`); sonst bleibt das Feld leer.
    data["school"] = store.school_profile(data["entity"]["slug"])
    rows = data["decisions"]
    data["intro"] = topic_page.intro(data["description"])
    data["matters"] = topic_page.matters(rows, store.matter_by_decision([d["id"] for d in rows]))
    data["highlights"] = topic_page.highlights(rows, data["matters"], data["entity"]["name"], date.today())
    if features.an("themenseiten"):
        data["themenakte"] = _themenakten.dossier_link_for_entity(store, data["entity"]["slug"])
        data["related"] = _themenakten.related_for_page(data["entity"]["slug"], data["related"])
    else:
        data["themenakte"] = None
    return data


@router.get("/landing")
def landing(store: CouncilStore = Depends(get_council_store)) -> LandingContent:
    """The latest matters of the council and the words to search for, for the
    start page (flag ``startseite-suche``). Public: every item has a page
    guests can open. The flag decides in the frontend; the answer is open
    either way."""
    return cast(LandingContent, response_cache.cached(
        "council.landing", [store], lambda: landing_content.landing(store),
        key=features.an("sitzungsbericht")))


@router.get("/topic-pages")
def topic_pages(store: CouncilStore = Depends(get_council_store)) -> TopicPages:
    """The curated topic pages with their title picture. Public like the
    pages themselves."""
    from council import themenakten as _themenakten
    pages = _themenakten.topic_pages(store)
    if not page_images.available():
        pages = [{**p, "image": None} for p in pages]
    return {"pages": cast("list[TopicPageCard]", pages)}


@router.get("/themenakte/{key}")
def themenakte(key: str, store: CouncilStore = Depends(get_council_store)) -> ThemenakteDetail:
    """Public curated topic-page payload for a materialized dossier (flag
    ``themenseiten``). Same guest accessibility as ``/entity/{slug}``.

    Returns 404 when the flag is off, the key is unknown, or the dossier has
    not been materialized in the database (never recomputes on request).
    """
    if not features.an("themenseiten"):
        raise HTTPException(status.HTTP_404_NOT_FOUND, "Themenakte nicht gefunden.")
    from council import themenakten as _themenakten

    dossier = _themenakten.get_dossier(key) or _themenakten.get_dossier_by_page_slug(key)
    if dossier is None:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "Themenakte nicht gefunden.")
    scope = _themenakten.load_dossier(store, dossier.key, allow_compute=False)
    if scope is None:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "Themenakte nicht gefunden.")
    data = _themenakten.public_dossier_view(store, scope)
    # Without the renderer there is no picture to show; the page then starts
    # with its plain title instead of an empty frame.
    if not page_images.available():
        data["bilder"], data["titelbild"], data["bildnachweis"] = [], None, None
    return cast(ThemenakteDetail, data)


@router.get("/themenakte/{key}/debatte")
def themenakte_debatte(key: str, store: CouncilStore = Depends(get_council_store)) -> ThemenakteWortlaute:
    """The wording of the minutes for the speeches under "Stimmen aus dem
    Rat" — the page fetches it when someone opens a speech, so the topic
    payload stays small (23 passages are about 28 KB).

    Public like the page itself: the text comes from the public part of the
    minutes, and only for the one debate curated in
    ``council/themenakten.py`` — no client names a session or a point.
    """
    if not features.an("themenseiten"):
        raise HTTPException(status.HTTP_404_NOT_FOUND, "Themenakte nicht gefunden.")
    from council import themenakten as _themenakten

    dossier = _themenakten.get_dossier(key) or _themenakten.get_dossier_by_page_slug(key)
    if dossier is None:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "Themenakte nicht gefunden.")
    return {"beitraege": cast("list[ThemenakteWortlaut]", _themenakten.debate_passages(store, dossier))}


@router.get("/themenakte/{key}/grundlage")
def themenakte_grundlage(key: str, store: CouncilStore = Depends(get_council_store)) -> ThemenakteGrundlageListen:
    """Every debate and every attachment a topic page was written from, with
    what was said and what stands where — the page fetches it when someone
    opens one of the two lists at its foot (the Stadion register is about
    450 KB).

    Public like the page: only attachments of templates that stand on the
    page and debates with public minutes; the summaries are generated and
    marked as such there.
    """
    if not features.an("themenseiten"):
        raise HTTPException(status.HTTP_404_NOT_FOUND, "Themenakte nicht gefunden.")
    from council import themenakten as _themenakten

    dossier = _themenakten.get_dossier(key) or _themenakten.get_dossier_by_page_slug(key)
    scope = _themenakten.load_dossier(store, dossier.key, allow_compute=False) if dossier else None
    if scope is None:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "Themenakte nicht gefunden.")
    return cast(ThemenakteGrundlageListen, _themenakten.grundlage_lists(store, scope))


@router.get("/themenakte/{key}/stimmen")
def themenakte_stimmen(key: str, store: CouncilStore = Depends(get_council_store)) -> ThemenakteStimmen:
    """Every position of every party and group on a topic page, across all
    debates of its reading register — the page carries the three newest per
    party and fetches the rest when someone unfolds one (the Stadion has
    about 500 lines).

    Public like the page: only debates with public minutes. The lines are
    generated summaries and marked as such there.
    """
    if not features.an("themenseiten"):
        raise HTTPException(status.HTTP_404_NOT_FOUND, "Themenakte nicht gefunden.")
    from council import themenakten as _themenakten

    dossier = _themenakten.get_dossier(key) or _themenakten.get_dossier_by_page_slug(key)
    scope = _themenakten.load_dossier(store, dossier.key, allow_compute=False) if dossier else None
    if scope is None:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "Themenakte nicht gefunden.")
    return cast(ThemenakteStimmen, {"gruppen": _themenakten.party_lines(store, scope)})


#: Widths of a topic picture: 400 for a tile (title pictures only), 640 for a
#: phone and the small views, 1280 for the title picture.
_THEMENBILD_WIDTHS = (400, 640, 1280)


@router.get("/themenakte/{key}/bild/{nr}", response_class=JpegResponse, responses=THEMENBILD_JPEG)
def themenakte_bild(key: str, nr: int, w: int = 1280,
                    store: CouncilStore = Depends(get_council_store)) -> FileResponse:
    """A curated picture of a topic page: one page of a public Ratsinfo
    attachment, rendered once and kept (``council/page_images.py``) — or a
    freely licensed photo from ``council/themenbilder/``.

    Public like the page itself. No client names a document: ``nr`` counts
    the pictures curated in ``council/themenakten.py``, so this renders a
    handful of fixed pages and nothing else. They live in a folder of their
    own, outside the ceiling of the note previews.
    """
    if not features.an("themenseiten"):
        raise HTTPException(status.HTTP_404_NOT_FOUND, "Kein Bild zu diesem Thema.")
    if w not in _THEMENBILD_WIDTHS:
        raise HTTPException(status.HTTP_422_UNPROCESSABLE_ENTITY, f"w muss {_THEMENBILD_WIDTHS} sein.")
    from council import themenakten as _themenakten
    from ..config import get_settings

    dossier = _themenakten.get_dossier(key) or _themenakten.get_dossier_by_page_slug(key)
    bilder = _themenakten.pictures(dossier) if dossier else ()
    if not 1 <= nr <= len(bilder):
        raise HTTPException(status.HTTP_404_NOT_FOUND, "Kein Bild zu diesem Thema.")
    bild = bilder[nr - 1]
    if bild.file:
        # A freely licensed photo from the repo, stored in these widths.
        datei = Path(_themenakten.__file__).parent / "themenbilder" / f"{bild.file}-{w}.jpg"
        if not datei.is_file():
            raise HTTPException(status.HTTP_404_NOT_FOUND, "Kein Bild zu diesem Thema.")
        return FileResponse(datei, media_type="image/jpeg",
                            headers={"Cache-Control": "public, max-age=2592000, immutable"})
    quelle = store.document_source(bild.document_id)
    if not quelle:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "Kein Bild zu diesem Thema.")
    cache = Path(get_settings().council_db).parent / "themenbilder"
    try:
        pfad = page_images.page_image(cache, quelle["document_id"], quelle["url"], bild.page, w,
                                      clip=bild.clip)
    except page_images.NoPreview as exc:
        raise _keine_vorschau(exc) from exc
    return FileResponse(pfad, media_type="image/jpeg",
                        headers={"Cache-Control": "public, max-age=2592000, immutable"})


@router.get("/members")
def members(_user: dict = Depends(require_active),
            store: CouncilStore = Depends(get_council_store)) -> CouncilMembers:
    """Directory of council members (from attendance): party, sessions, committees."""
    # `list_members` fasst die ganzen Anwesenheitslisten in Python zusammen
    # (45 ms) — einmal je Datenstand, geteilt mit dem gewählten Rat.
    return {"members": _list_members(store)}


def _list_members(store: CouncilStore) -> list[dict]:
    """``list_members()`` einmal je Datenstand. Geteilt: nicht verändern."""
    return response_cache.cached("council.list_members", [store], store.list_members)


@router.get("/member-directory")
def member_directory(response: Response,
                     store: CouncilStore = Depends(get_council_store)) -> MemberDirectory:
    """Who sits in the council, who sat in it, and the administration with an
    office — the public directory (page `/council/person` without a slug).

    Only people in a public function: advisory committee members
    (associations, advisory boards, experts) stay out, like in the sitemap.
    The app's directory with attendance and filters (`/members`) stays behind
    the sign-in."""
    response.headers["Cache-Control"] = "public, max-age=21600"
    return response_cache.cached("council.member_directory", [store],
                                 lambda: _member_directory(store))


@router.get("/roster", response_model=Roster)
def roster(request: Request, user: dict = Depends(require_active),
           store: CouncilStore = Depends(get_council_store),
           ratslotse: Store = Depends(get_store)) -> Response:
    """Today's council as name plates to regroup, and everybody else with a
    page (``app/roster_page.py``). Behind the sign-in like ``/members``: the
    list also names advisory committee members."""
    ratslotse.record_activity(user["id"], "roster", client_kind(request))
    return response_cache.cached_json("council.roster", [store], Roster, lambda: roster_page.build(
        store, _elected(store), _member_directory(store), _list_members(store), date.today()))


@router.get("/roster/topic/{key}")
def roster_topic(key: str, _user: dict = Depends(require_active),
                 store: CouncilStore = Depends(get_council_store)) -> RosterTopic:
    """Who of today's council last said what about a topic, per the minutes."""
    today = date.today()
    council = _elected(store)
    seated = council["members"] if council and council["term_start"] <= today.isoformat() else []
    sayings = response_cache.cached("council.roster_sayings", [store], lambda: roster_page.sayings(
        store, [(m["slug"], m["name"]) for m in seated], roster_page.factions(store, seated), today))
    found = roster_page.topic(key, sayings, today)
    if found is None:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "Unbekanntes Thema.")
    return found


def _years(first: object, last: object) -> str | None:
    a, b = str(first or "")[:4], str(last or "")[:4]
    if not a or not b:
        return None
    return a if a == b else f"{a}–{b}"


def _member_directory(store: CouncilStore) -> MemberDirectory:
    members = [m for m in _list_members(store) if m.get("art") == "council"]
    elected = _elected(store)
    today = date.today().isoformat()
    term_start = elected["term_start"] if elected and elected["term_start"] <= today else None
    current: list[DirectoryPerson]
    if term_start and elected:
        # The elected council is the current one from the start of its term:
        # list and constituency from the election, even before a protocol
        # names someone.
        current = [{"slug": e["slug"], "name": e["name"], "party": e["list_short"],
                    "area": e["area_name"], "years": None,
                    "affiliation": (e.get("affiliation") or {}).get("label"),
                    "color": e["color"], "color_dark": e["color_dark"]}
                   for e in elected["members"]]
        former_until = term_start
    else:
        # Without an election in force: whoever attended within a year.
        former_until = (date.today() - timedelta(days=365)).isoformat()
        current = [{"slug": m["slug"], "name": m["name"], "party": m.get("party"),
                    "area": None, "years": _years(m.get("first"), m.get("last")),
                    "affiliation": None, "color": None, "color_dark": None}
                   for m in members if str(m.get("last") or "") >= former_until]
    # Re-elected and not yet in a protocol of the new term: current, not
    # former — the election names some people differently than the
    # attendance lists, hence the canonical slug.
    kanon = dict(store.personen_kanon())
    seated = {kanon.get(c["slug"], c["slug"]) for c in current}
    former: list[DirectoryPerson] = [
        {"slug": m["slug"], "name": m["name"], "party": m.get("party"), "area": None,
         "years": _years(m.get("first"), m.get("last")), "affiliation": None,
         "color": None, "color_dark": None}
        for m in members if m.get("last") and str(m["last"]) < former_until
        and kanon.get(m["slug"], m["slug"]) not in seated]
    administration: list[DirectoryOfficial] = [
        {"slug": p["slug"], "name": p["name"], "role": p["role"], "active": bool(p.get("aktiv")),
         "years": _years(p.get("von"), p.get("bis"))}
        for p in _personen_lexikon(store) if p.get("art") == "city" and p.get("role")]
    return {"term_start": term_start, "current": current, "former": former,
            "administration": administration}


def _elected(store: CouncilStore) -> ElectedCouncil | None:
    """Der gewählte Rat, einmal je Datenstand: Verzeichnis plus der Abgleich
    jeder Namensform mit jeder gewählten Person (zusammen rund 70 ms). Die
    Wahldateien selbst liest ``elected_mod`` ohnehin nur einmal je Prozess."""
    return response_cache.cached("council.elected", [store], lambda: _elected_build(store))


def _elected_build(store: CouncilStore) -> ElectedCouncil | None:
    known = {m["slug"]: m.get("art") or "council" for m in _list_members(store)}
    return elected_mod.council(store.person_slug, store.council_history, known)


def _person_preview(store: CouncilStore, slug: str) -> SharePreview:
    canon, elected = _elected_lookup(store)
    seat = elected.get(canon.get(slug, slug))
    try:
        p: dict | None = dict(person(slug, store))
    except HTTPException:
        # Elected and in no protocol yet: the page exists, so does its title.
        if not seat:
            raise
        p = None
    if p and p["type"] == "administration":
        return person_preview.administration_preview(p)
    if p and p["kind"] != "council" and not seat:
        return person_preview.advisory_preview(p)
    council = _elected(store)
    return person_preview.council_preview(
        (p or seat or {})["name"], person=p, seat=seat,
        term_start=person_preview.in_force(council["term_start"] if council else None))


def _elected_lookup(store: CouncilStore) -> tuple[dict[str, str], dict[str, ElectedMember]]:
    """Namensform → kanonischer Slug und Slug → gewählte Person, je Datenstand.

    ``/elected/{slug}`` baute bis 11/2026 für 0,4 KB Antwort den ganzen Rat
    und die Kanon-Karte neu (70 ms); die Personen-Seite wartet darauf."""
    def bauen() -> tuple[dict[str, str], dict[str, ElectedMember]]:
        nach_slug: dict[str, ElectedMember] = {}
        for m in (_elected(store) or {}).get("members", []):
            nach_slug.setdefault(m["slug"], m)   # wie `next(…)`: der erste gewinnt
        return dict(store.personen_kanon()), nach_slug
    return response_cache.cached("council.elected_lookup", [store], bauen)


@router.get("/elected")
def elected_council(response: Response,
                    store: CouncilStore = Depends(get_council_store)) -> ElectedCouncil:
    """Der gewählte Rat nach der letzten Ratswahl, bevor er in den Protokollen
    steht: wer ab dem 1. November einen Sitz hat, mit Liste, Wahlbereich und
    Personenstimmen.

    Ohne Anmeldung lesbar: Es ist das bekannt gemachte Wahlergebnis, und die
    Angaben (Name, Beruf, Jahrgang) stammen aus der amtlichen Bekanntmachung
    der Wahlvorschläge.
    """
    data = _elected(store)
    if data is None:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "Kein gewählter Rat vorhanden.")
    response.headers["Cache-Control"] = "public, max-age=3600"
    return data


def _not_gone(slug: str) -> None:
    """410 for the page of a person who objected to it (``kern/person_lock.py``).
    Neither the answer nor the log says more than that there is no page."""
    if person_lock.slug_locked(slug):
        raise HTTPException(status.HTTP_410_GONE, "Diese Seite gibt es nicht mehr.")


@router.get("/person/{slug}/gone")
def person_gone(slug: str) -> PersonGone:
    """Is the page of this person gone for good? For the website's proxy, which
    has to know before it renders: a page cannot set status 410 itself."""
    return {"gone": person_lock.slug_locked(slug)}


@router.get("/elected/{slug}")
def elected_member(slug: str, store: CouncilStore = Depends(get_council_store)) -> ElectedMember:
    """Eine Person aus dem gewählten Rat — für die Personen-Seite, auch wenn
    es aus den Protokollen noch kein Profil gibt. Öffentlich wie ``/elected``."""
    _not_gone(slug)
    kanon, nach_slug = _elected_lookup(store)
    hit = nach_slug.get(kanon.get(slug, slug))
    if hit is None:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "Nicht im gewählten Rat.")
    return hit


@router.get("/person/{slug}")
def person(slug: str, store: CouncilStore = Depends(get_council_store)) -> PersonDetail:
    """Das Profil einer Person — Ratsmitglied oder Verwaltung mit erkanntem
    Amt (Tims Wunsch 19.08.): party/sessions/committees/Gantt bei einem
    Mandat, ein schmaler Steckbrief (Amt + Erwähnungszeitraum) bei einem Amt.
    `type` im Ergebnis unterscheidet ("council" | "administration") — das Frontend
    rendert danach zwei verschiedene Ansichten.

    Ohne Anmeldung lesbar (s. `decision_detail`). Es geht ausschließlich um
    Mandatsträger:innen bzw. Amtsträger:innen in ihrer öffentlichen Funktion,
    und die Angaben stammen aus den Anwesenheitslisten der amtlichen
    Protokolle — keine Privatperson wird hier auffindbar, die es nicht
    ohnehin schon ist.
    """
    _not_gone(slug)
    # Je Slug einmal je Datenstand (app/response_cache.py): `member_detail`
    # kostet rund 30 ms, ein Verwaltungs-Steckbrief über das Lexikon 50 ms
    # mehr. Ein unbekannter Slug (404) wird nicht gespeichert.
    return response_cache.cached("council.person", [store],
                                 lambda: _person(store, slug), key=slug, maxsize=128)


def _person(store: CouncilStore, slug: str) -> PersonDetail:
    data = store.member_detail(slug)
    if data:
        data["type"] = "council"
        return data
    data = store.verwaltung_detail(slug, _personen_lexikon(store))
    if data:
        return data
    raise HTTPException(status.HTTP_404_NOT_FOUND, "Person nicht gefunden.")


def _person_statement(slug: str, store: CouncilStore, accounts: Store) -> dict | None:
    statements = accounts.person_statements()
    if not statements:
        return None
    # Both sides folded: the canonical spelling of a name can change with a
    # new protocol, the text must not vanish with it.
    kanon = _elected_lookup(store)[0]
    ziel = kanon.get(slug, slug)
    return next((s for k, s in statements.items() if kanon.get(k, k) == ziel), None)


@router.get("/person/{slug}/statement")
def person_statement(slug: str, store: CouncilStore = Depends(get_council_store),
                     accounts: Store = Depends(get_store)) -> PersonStatementAnswer:
    """What the person wrote about themselves for this page. Public like the
    page: they sent it in to be shown here (``scripts/person_statement.py``).

    A route of its own instead of a field of ``/person/{slug}``: that answer
    is cached per state of the council data and does not exist for someone
    elected who is in no protocol yet. An unknown slug gets ``None``, not 404
    — the page around it already says when there is nobody.
    """
    _not_gone(slug)
    s = _person_statement(slug, store, accounts)
    if s is None:
        return {"statement": None}
    return {"statement": {
        "text": s["text"], "updated_at": s["updated_at"],
        "links": [c["value"] for c in s["contacts"] if c["kind"] == "web"],
        "contact": [k for k in ("email", "phone") if any(c["kind"] == k for c in s["contacts"])],
    }}


@router.post("/person/{slug}/contact")
def person_contact(slug: str, request: Request, response: Response,
                   _own: None = Depends(kein_fremder_aufruf),
                   store: CouncilStore = Depends(get_council_store),
                   accounts: Store = Depends(get_store)) -> PersonContacts:
    """E-mail and phone of a person who wants to be reached — on a click.

    Kept out of the page so nobody harvests them by reading HTML: not in the
    server-rendered text, not in ``/statement``, only by POST (crawlers send
    none), few per connection, and none for programs that say what they are.
    Someone who drives a real browser still gets them one by one; that is
    the price of being reachable at all.
    """
    if is_automated(request.headers.get("user-agent")):
        raise HTTPException(status.HTTP_403_FORBIDDEN, "Kontaktdaten gibt es nur auf der Seite selbst.")
    person_contact_limiter.check(request)
    _not_gone(slug)
    response.headers["Cache-Control"] = "no-store"
    response.headers["X-Robots-Tag"] = "noindex"
    s = _person_statement(slug, store, accounts)
    return cast(PersonContacts, {"contacts": [c for c in (s or {}).get("contacts", []) if c["kind"] != "web"]})


@router.get("/person/{slug}/speeches")
def person_wortbeitraege(slug: str, committee: str | None = None,
                         offset: int = Query(default=0, ge=0),
                         limit: int = Query(default=20, ge=1, le=100),
                         store: CouncilStore = Depends(get_council_store)) -> Speeches:
    """Wortbeiträge einer Person, seitenweise und nach Gremium filterbar.

    Öffentlich wie die Personen-Seite selbst — es ist derselbe Bestand, nur
    vollständig statt auf die jüngsten zehn gekürzt. Gilt für Ratsmitglieder
    UND Verwaltung mit Steckbrief.
    """
    _not_gone(slug)
    name = store.member_name(slug) or store.verwaltung_name(slug)
    if not name:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "Person nicht gefunden.")
    return store.wortbeitraege_person(name, committee=committee, offset=offset, limit=limit)


_EMPTY_GOAL = {"advances": 0, "hinders": 0, "neutral": 0, "total": 0}


@router.get("/goals")
def goals(_user: dict = Depends(require_active), store: CouncilStore = Depends(get_council_store)) -> Goals:
    """City goals with how many decisions advance / hinder / are neutral toward them."""
    summary = store.goal_summary()
    out = [{"key": key, "label": g["label"], "description": g["description"],
            **summary.get(key, _EMPTY_GOAL)} for key, g in GOALS.items()]
    return {"goals": out}


@router.get("/goal/{key}")
def goal_detail(key: str, _user: dict = Depends(require_active),
                store: CouncilStore = Depends(get_council_store)) -> GoalDetail:
    g = GOALS.get(key)
    if not g:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "Ziel nicht gefunden.")
    return {
        "key": key, "label": g["label"], "description": g["description"],
        "summary": store.goal_summary().get(key, _EMPTY_GOAL),
        "decisions": store.goal_detail(key),
    }


#: Was Lottis Fenster melden darf — und wie es im Zähler heißt. Eine
#: Positivliste, damit die Tabelle nicht mit erfundenen Namen wächst.
#: Heute nur das Öffnen des Fensters — es ruft sonst keinen Endpunkt auf, und
#: ohne diesen Zähler ließe sich „wird überhaupt draufgeklickt?" nicht
#: beantworten. Der Anstupser trägt seine drei Ereignisse selbst ein, wenn er
#: gebaut wird: Ein Zähler, den niemand schreibt, steht dauerhaft auf 0 und
#: sieht aus wie ein Ausfall (tests/test_ereignisse.py hält beide Richtungen).
ASSISTANT_EVENTS: dict[str, str] = {
    "open": "assistant_open",
    # Der Anstupser: gezeigt, angenommen, weggeklickt. Die drei zusammen
    # beantworten die einzige Frage, die über ihn zu stellen ist — bringt er
    # etwas, oder stört er nur?
    "nudge_shown": "assistant_nudge_shown",
    "nudge_accepted": "assistant_nudge_accepted",
    "nudge_dismissed": "assistant_nudge_dismissed",
}


class ExplainElement(BaseModel):
    """Das angeklickte Element — Schlüssel, Überschrift und sein Text.

    Der Text wird aus dem DOM geerntet (``innerText`` des Elements mit dem
    ``data-erklaer``-Anker). Er ist damit **Fremdtext**: Auf Beschluss-Seiten
    steht darin, was jemand in eine Ratsvorlage geschrieben hat. Behandelt
    wird er ausschließlich als Daten, siehe ``council/assistant.py``.
    """
    key: str | None = Field(default=None, max_length=lotti.ELEMENT_KEY_MAX)
    title: str = Field(default="", max_length=lotti.ELEMENT_TITLE_MAX)
    text: str = Field(default="", max_length=lotti.ELEMENT_TEXT_MAX)


class ExplainRefs(BaseModel):
    """Die Kennungen aus der Adresszeile — nie Inhalte.

    Ohne sie müsste das Backend erraten, welchen Beschluss die Seite zeigt;
    mit ihnen schlägt es ihn nach. Die Query selbst kommt NICHT mit (dieselbe
    Regel wie bei den Seitenaufrufen): Der Client zerlegt sie und schickt nur
    die Felder, die hier stehen.
    """
    decision_id: int | None = Field(default=None, ge=1)
    ksinr: int | None = Field(default=None, ge=1)
    slug: str | None = Field(default=None, max_length=120)
    place_id: str | None = Field(default=None, max_length=120)
    year: int | None = Field(default=None, ge=1990, le=2100)
    area: str | None = Field(default=None, max_length=120)
    # Der Punkt einer Sitzung (mit ``ksinr``), wenn die Frage von seiner Seite
    # kommt — sonst wäre er unter 40 Punkten nicht eindeutig. Optional und am
    # Ende: Die ausgelieferte App schickt das Feld nicht.
    item_number: str | None = Field(default=None, max_length=20)
    # Eine Stelle in einer Unterlage (getfile-Kennung, Seite), wenn die Frage
    # von einem Verweis in der eigenen Notiz kommt („Im Chat fragen“). Nur die
    # Kennung reist mit, nie der Notiztext: Der geht an kein Modell.
    document_id: int | None = Field(default=None, ge=1)
    page: int | None = Field(default=None, ge=1, le=5000)


class ExplainBody(BaseModel):
    """Was Lotti zu sehen bekommt."""
    route: str = Field(max_length=200)
    page_title: str = Field(default="", max_length=200)
    heading: str = Field(default="", max_length=lotti.HEADING_MAX)
    element: ExplainElement | None = None
    selection: str = Field(default="", max_length=lotti.SELECTION_MAX)
    question: str = Field(default="", max_length=lotti.QUESTION_MAX)
    refs: ExplainRefs = Field(default_factory=ExplainRefs)
    #: Die Überschriften der erklärbaren Bausteine dieser Seite, von oben nach
    #: unten — die „Landkarte", mit der Lotti auf „Wo steht …?" den Baustein
    #: beim Namen nennen kann. Kein Seiteninhalt: Diese Titel stehen als
    #: Zeichenkette in unseren eigenen Komponenten (``useErklaerAnker``).
    #: Gedeckelt wie alles aus dem Browser — 20 Titel à 80 Zeichen, längeres
    #: wird mit 422 abgewiesen statt still gekürzt.
    anchors: list[Annotated[str, Field(max_length=lotti.ANKER_TITEL_MAX)]] = Field(
        default_factory=list, max_length=lotti.ANKER_MAX)
    history: list[AskTurn] = Field(default_factory=list, max_length=3)
    # Wie bei ``/ask``: das laufende Gespräch, an das die Runde gehängt wird —
    # nur wirksam mit ``saves_conversations = 1``. Ein Client, der das Feld
    # gar nicht schickt, speichert nichts (``model_fields_set``).
    conversation_id: int | None = Field(default=None, ge=1)


def _lotti_turn_speichern(ratslotse: Store, user: dict, body: ExplainBody,
                          screen: lotti.Screen, frage: str, antwort: str,
                          modus: str, weiter: str | None,
                          glossar: list[str],
                          belege: list[dict] | None = None) -> int | None:
    """Lottis Runde ins Konto — **nur mit derselben Einwilligung wie „Frag den
    Rat"** (``web_users.saves_conversations``).

    **Was im Snapshot steht und was nicht.** Gespeichert wird, wo die Frage
    gestellt wurde (Route, Element-Schlüssel und -Titel), wie geantwortet
    wurde (``mode``, ``next``) und welche Fachwörter im Kontext standen. Der
    **Element-TEXT steht nicht darin**, und die Markierung nur gekürzt: Beide
    sind Seiteninhalt, den man auf der Seite nachlesen kann — sie im Konto zu
    verdoppeln brächte nichts und legte Fremdtext ab, den niemand dort sucht.

    Wirft nie: Speichern ist Zusatz, kein Blocker.
    """
    try:
        if "conversation_id" not in body.model_fields_set:
            return None
        if not antwort.strip() or ratslotse.get_qa_speichern(user["id"]) != 1:
            return None
        conversation_id = body.conversation_id
        neu = conversation_id is None
        if neu:
            # Der Titel ist die Seite, nicht die Frage: „Was sehe ich hier?"
            # wäre als Name jedes zweiten Gesprächs unbrauchbar.
            titel = screen.heading or knowledge.PAGES[screen.route].title
            conversation_id = ratslotse.qa_gespraech_start(user["id"], titel, kind="lotti")
            if conversation_id is None:
                return None
        quellen_json = json.dumps({
            "route": screen.route,
            "element_key": screen.element_key,
            "element_title": screen.element_title,
            "selection": screen.selection[:200],
            "mode": modus,
            "next": weiter,
            "glossary": glossar,
            # Die Papiere, die im Prompt standen. Sie gehören in den
            # Schnappschuss, weil sie die Antwort tragen: Ein geladenes
            # Gespräch, das die Zahlen zeigt und die Quellen verschweigt,
            # wäre die schlechtere Hälfte davon. Kein Seiteninhalt — Titel
            # und Adresse eines öffentlichen Dokuments.
            "evidence": belege or [],
        }, ensure_ascii=False)
        frage_text = frage or (screen.element_title
                               and f"Erklär mir: {screen.element_title}") or "Was sehe ich hier?"
        if not ratslotse.qa_turn_speichern(conversation_id, user["id"],
                                           frage_text, antwort, quellen_json):
            if neu:
                ratslotse.qa_gespraech_loeschen(conversation_id, user["id"])
            return None
        return conversation_id
    except Exception:  # noqa: BLE001 — Speichern ist Zusatz, nie Blocker
        return None


def _selbstpruefung_nachlauf(nachlauf: dict) -> None:
    """Die stille Stichprobe: prüfen und ablegen, nachdem die Antwort raus ist.

    **Eigener Store**, nicht der aus dem Request: Dessen Verbindung gehört
    der Anfrage, und die ist hier vorbei. Was immer gespeichert wird und was
    nur mit Einwilligung, entscheidet ``Store.assistant_check_speichern``
    (Frage und Antwort nur mit ``saves_conversations = 1``).

    Wirft nie — eine Prüfung ist Zusatz, und ein Fehler hier träfe niemanden,
    der ihn sehen könnte, außer dem Log.
    """
    if not nachlauf:
        return
    try:
        t0 = time.perf_counter()
        v = self_check.check(nachlauf["frage"], nachlauf["context"], nachlauf["text"],
                             skip_judge=nachlauf["skip_judge"])
        store = Store(get_settings().ratslotse_db, einmal=True)
        try:
            store.assistant_check_speichern(
                nachlauf["user_id"], route=nachlauf["route"], verdict=v.verdict,
                stage=v.stage, categories=v.categories, reasons=v.reasons, model=v.model,
                duration_ms=round((time.perf_counter() - t0) * 1000), cost_usd=v.cost_usd,
                question=nachlauf["frage"] or None, answer=nachlauf["text"])
        finally:
            store.close()
    except Exception:  # noqa: BLE001 — Zusatz, nie Blocker
        _log.warning("Lottis Selbstprüfung (Stichprobe) fehlgeschlagen", exc_info=True)


def _lotti_anderswo(store: CouncilStore, screen: lotti.Screen) -> list[dict]:
    """Was die Beschluss-Seite unter „In anderen Städten“ zeigt — für Lotti.

    **Derselbe Weg wie die Seite** (``decision_elsewhere``), nicht ein
    zweiter: Welche Treffer dort stehen, entscheiden Schwelle und Filter des
    Endpunkts, und Lotti soll genau die kennen, die man sieht. Nur mit dem
    Schalter ``andere-staedte`` — ohne ihn gibt es den Block auf der Seite
    nicht, also auch nichts zu erklären.

    Der Städte-Speicher wird NUR hier geöffnet, nur auf einer Beschluss-Seite
    und nur auf dem Weg mit Modell. Ein Fehler darin kostet die Zeilen, nie
    die Erklärung.
    """
    did = (screen.refs or {}).get("decision_id")
    if not did or not features.an("andere-staedte"):
        return []
    cities = None
    try:
        cities = CitiesStore(get_settings().cities_db)
        return [dict(i) for i in decision_elsewhere(int(did), store=store, cities=cities)["items"]]
    except Exception:  # noqa: BLE001 — Zusatz, nie Blocker
        _log.warning("Lotti: „In anderen Städten“ nicht lesbar", exc_info=True)
        return []
    finally:
        if cities is not None:
            cities.close()


def _lotti_nachlauf(nachlauf: dict, meldungen: list) -> None:
    """Was nach Lottis Strom läuft: die Stichprobe und die Fehlermeldungen."""
    _selbstpruefung_nachlauf(nachlauf)
    for melden in meldungen:
        try:
            melden()
        except Exception:  # noqa: BLE001 — Zusatz, nie Blocker
            _log.warning("Fehlermeldung an die Admins ging nicht raus", exc_info=True)


class AssistantEventBody(BaseModel):
    """Ein Ereignis aus Lottis Fenster, das sonst keinen Endpunkt hätte.

    Das Öffnen des Fensters ruft nichts auf — ohne diesen Zähler ließe sich
    „wird es überhaupt angeklickt?" nicht beantworten. Gebaut wie
    ``POST /onboarding/tour``: ein Zähler, kein Zustand.
    """
    kind: str = Field(max_length=40)


@router.post("/assistant/event", status_code=status.HTTP_204_NO_CONTENT)
def assistant_event(body: AssistantEventBody, request: Request,
                    user: dict = Depends(require_active),
                    ratslotse: Store = Depends(get_store)) -> None:
    """Ein Ereignis zählen — je Konto und Tag, wie jeder andere Funktionszähler.

    **Was NICHT mitgeht:** kein Zeitpunkt, keine Seite, keine Frage. Nur
    welche Handlung es war.
    """
    zaehler = ASSISTANT_EVENTS.get(body.kind)
    if not zaehler:
        # Ein unbekannter Name wird abgewiesen statt stillschweigend gezählt:
        # Sonst entstünde aus einem Tippfehler eine eigene Zeile, die in
        # keiner Auswertung auftaucht und trotzdem wie ein Wert aussieht.
        raise HTTPException(status.HTTP_422_UNPROCESSABLE_ENTITY,
                            f"Unbekanntes Ereignis: {body.kind!r}")
    assistant_event_limiter.check(request, subject=user["id"])
    ratslotse.record_activity(user["id"], zaehler, client_kind(request))


@router.get("/assistant/starters")
def assistant_starters(
    route: Annotated[str, Query(max_length=200)] = "",
    user: dict = Depends(require_active),
) -> AssistantStarters:
    """Die zwei kuratierten Startfragen fürs leere Lotti-Fenster dieser Seite.

    **Kein Modellaufruf, keine Datenbank** — die Fragen stehen als Code in
    ``kern/knowledge.py``; dieser Endpunkt normalisiert nur die Route wie
    ``/explain`` und liefert sie route-genau aus. Der Client holt ihn einmal
    je Route (React Query, wie ``ThemenBruecke`` in ``council-qa.tsx``) und
    fragt ihn danach nicht mehr an, solange das Fenster offen bleibt.

    **Ohne das Recht der Seite: leere Liste, kein 403.** Anders als bei
    ``/explain`` steckt hier kein geschützter Inhalt hinter dem Riegel — die
    beiden Fragen sind derselbe kuratierte Text, der in diesem Modul im
    öffentlichen Repo steht, keine Haushaltszahl. Ein 403 wäre außerdem eine
    Fehlermeldung für einen Aufruf, den niemand ausgelöst hat: Das Fenster
    holt die Startfragen VON SELBST beim Öffnen, nicht auf einen Klick, und
    ein Konto ohne `budget` sieht den Haushalts-Knopf ohnehin nie. Eine leere
    Liste lässt den Client einfach bei „Was sehe ich hier?" — dieselbe
    Oberfläche wie auf einer Seite, die dieses Modul gar nicht kennt.
    """
    if not features.an("lotti-assistentin"):
        raise HTTPException(status.HTTP_404_NOT_FOUND, "Nicht gefunden.")
    normalisiert = seitenaufrufe.normalisieren(route)
    wissen = knowledge.fuer_route(normalisiert)
    if wissen is None or knowledge.OHNE_ERKLAERUNG.get(normalisiert):
        return {"starters": []}
    rechte = rollen.permissions_for(user.get("roles"))
    if wissen.requires and wissen.requires not in rechte:
        return {"starters": []}
    return {"starters": list(wissen.starters)}


@router.post("/explain", response_class=EventStreamResponse, responses=SSE_ERKLAERUNG)
def explain(body: ExplainBody, request: Request, user: dict = Depends(require_active),
            store: CouncilStore = Depends(get_council_store),
            ratslotse: Store = Depends(get_store)) -> StreamingResponse:
    """Erklärt, was gerade auf dem Bildschirm steht — als SSE-Strom.

    Der Unterschied zu ``/ask``: **keine Suche**. Der Gegenstand steht auf der
    Seite, die Person zeigt selbst darauf; gesucht werden muss nichts. Drei
    Wege kommen ohne Modell aus (Glossar, Beschluss-Kurzfassung,
    Seiten-Wissen) und antworten in wenigen Millisekunden.

    **Gespeichert wird hier nichts** außer zwei Zählern: Markierung,
    Element-Text und Frage stehen auf der Seite und bleiben dort.
    """
    # Der Schalter gilt HIER und nicht nur in der Oberfläche: Jeder Aufruf
    # kostet ein Sprachmodell. Ein Endpunkt, der vor der Freigabe antwortet,
    # ist kein halbfertiges Feature, sondern eine offene Rechnung.
    if not features.an("lotti-assistentin"):
        raise HTTPException(status.HTTP_404_NOT_FOUND, "Nicht gefunden.")
    route = seitenaufrufe.normalisieren(body.route)
    grund = knowledge.OHNE_ERKLAERUNG.get(route)
    if grund:
        raise HTTPException(status.HTTP_400_BAD_REQUEST, grund)
    wissen = knowledge.fuer_route(route)
    if wissen is None:
        # Öffentliche Seite, Sammelzeile oder Tippfehler: Ohne Wissen über die
        # Seite bliebe nur der Element-Text, und daraus eine Erklärung zu
        # bauen hieße raten.
        raise HTTPException(status.HTTP_400_BAD_REQUEST,
                            "Zu dieser Seite kann ich nichts sagen.")
    # **Die Seite gehört zu einem Recht — dann auch ihre Erklärung.** Der
    # Knopf erscheint auf einer gesperrten Seite gar nicht, aber der Knopf ist
    # Höflichkeit, nicht die Sperre: Ein Konto ohne `budget` konnte bis hier
    # `route=/haushalt/schulden` schicken und bekam das Seiten-Wissen samt der
    # Haushaltszahlen (bis 12/2026, seither ist der Haushalt öffentlich; heute
    # trifft die Regel die Werkzeuge, `council_tools`). Dieselbe Regel wie für die Seite selbst
    # (`require_permission`), nur an der Stelle, an der der Text entsteht.
    # **Rechte kommen aus den Rollen, nicht aus einem Feld `permissions`.**
    # Das Konto-Dict trägt `roles`; ein `permissions`-Schlüssel steht nur in
    # der Antwort von `/auth/me`. Die erste Fassung las das Feld hier trotzdem
    # — es war immer leer, der Riegel sperrte damit den Haushalts-Bereich für
    # JEDES Konto, und der Konto-Block sagte jedem „kein Zugang". Der Test
    # hatte es verdeckt, weil seine Attrappe das Feld einfach mitbrachte.
    rechte = rollen.permissions_for(user.get("roles"))
    if wissen.requires and wissen.requires not in rechte:
        raise HTTPException(status.HTTP_403_FORBIDDEN,
                            "Diese Seite steht deinem Konto nicht offen.")
    if not user.get("limits_unlocked"):
        assistant_limiter.check(request, subject=user["id"])
        # Das Tageskontingent (`lotti.TAGES_KONTINGENT`, dort begründet). Der
        # Satz ist für Menschen geschrieben — Web und App zeigen `detail`.
        heute = ratslotse.aktivitaet_heute(user["id"], lotti.KONTINGENT_MERKMAL) or 0
        if heute >= lotti.TAGES_KONTINGENT:
            raise HTTPException(
                status.HTTP_429_TOO_MANY_REQUESTS,
                f"Für heute hast du mich schon {lotti.TAGES_KONTINGENT}-mal gefragt — "
                "ab morgen erkläre ich wieder. Fachwörter und die Seiten selbst "
                "bleiben natürlich lesbar.")

    # **Der Anzeigename fällt hier heraus, nicht erst im Prompt.** Auf
    # `/dashboard` ist die `h1` „Moin, <Name>!" — der Client streicht den Namen
    # inzwischen selbst, aber der Client ist Höflichkeit und diese Zeile die
    # Sperre (dieselbe Aufteilung wie beim Rechte-Gate). Gestrichen, nicht
    # maskiert: ein „[NAME]" im Prompt wäre neuer Text, den das Modell
    # vorlesen kann. Ab hier trägt `screen` den Namen nirgends mehr — weder im
    # Prompt (`_screen_block`) noch im Titel des gespeicherten Gesprächs.
    name = user.get("display_name")
    screen = lotti.Screen(
        route=route,
        page_title=person_lock.mask(lotti.ohne_namen(body.page_title, name)),
        heading=person_lock.mask(lotti.ueberschrift_ohne_konto(body.heading, name)),
        element_key=(body.element.key if body.element else None),
        element_title=person_lock.mask(body.element.title if body.element else ""),
        element_text=person_lock.mask(body.element.text if body.element else ""),
        selection=person_lock.mask(body.selection),
        refs={k: v for k, v in body.refs.model_dump().items() if v is not None},
        anchors=tuple(body.anchors),
    )
    frage = body.question.strip()
    runden = [r.model_dump() for r in body.history]
    about_person = person_gate.blocked(store, frage, runden, marked=body.selection)
    verlauf = person_lock.clean_history(runden)
    #: Was die stille Stichprobe nach dem Strom prüft — leer, wenn nichts.
    nachlauf: dict = {}
    #: Fehlermeldungen an die Admins, die nach dem Strom rausgehen.
    meldungen: list = []

    def gen():
        try:
            t0 = time.perf_counter()
            zeiten: dict = {}
            if about_person:
                yield from person_gate.reply(mode="deterministic", kind="other", next=None,
                                             next_page=None, evidence=[], glossary=[], timings={})
                return
            # **Gehört die Frage ins Archiv, geht Lotti dorthin — sofort.**
            # Bis 22.09.2026 schrieb sie erst eine Erklärung („Wer wie
            # gestimmt hat, kann nur das Archiv sagen") und stellte darunter
            # einen Knopf „Den Rat fragen"; Tim: „warum passiert das nicht
            # automatisch, wenn das sinnvoll ist?". Der Vorab-Absatz war ein
            # leerer Absatz vor der eigentlichen Antwort — er kostete einen
            # Modellaufruf (0,07 Cent) und rund eine Sekunde, und die
            # Entscheidung, welchen Weg die Frage nimmt, ist unsere, nicht die
            # der fragenden Person.
            #
            # **Die Regel bleibt an EINER Stelle.** Der Client könnte dieselbe
            # Regex spiegeln und sich den Roundtrip sparen — dann gäbe es sie
            # zweimal, und zwei Fassungen laufen auseinander (dieselbe
            # Begründung wie bei `falte`/`ortsfrage`). Der Roundtrip kostet
            # kein Modell: gemessen lokal am 22.09.2026 rund 25 ms.
            #
            # **Vor `deterministic_answer`**, weil eine Archivfrage keiner der
            # drei Wege ohne Modell ist: Die verlangen eine generische Frage
            # („Was sehe ich hier?") oder eine Vokabelfrage, und keine davon
            # trifft `archiv_sofort` (tests/test_assistant.py hält beides).
            # Dazu die Preisfrage nach einem Vorhaben („Kann sich die Stadt das
            # neue Stadion leisten?"), die im Haushalt keine Antwort hat, im
            # Archiv aber Beschlüsse mit Betrag — am Bestand geprüft, nicht
            # am Wortlaut allein (s. `lotti.projekt_ins_archiv`).
            if lotti.archiv_sofort(frage) or lotti.projekt_ins_archiv(store, screen, frage):
                yield _sse({"type": "step", "step": "archiv"})
                ratslotse.record_activity(user["id"], "assistant_to_ask_auto",
                                          client_kind(request))
                # **Kein `conversation_id` im Rahmen.** Es gibt nichts zu
                # speichern (keine Antwort), und ein `null` hieße für das
                # Fenster „vergiss das laufende Gespräch" — die nächste Frage
                # eröffnete dann ein zweites zur selben Sache.
                yield _sse({"type": "done", "mode": "handoff", "kind": "archiv",
                            "next": "ratsfrage", "next_page": None,
                            "glossary": [],
                            # Kein Text, keine Zahlen, keine Grundlage. Das
                            # Feld reist trotzdem mit: Ein `done`, dem es
                            # fehlt, unterscheidet sich für den Client nicht
                            # von einem, bei dem die Quellen verlorengingen.
                            "evidence": [],
                            "timings": {"total_ms": round(
                                (time.perf_counter() - t0) * 1000)}})
                return
            # Erst die Wege ohne Modell. Sie sind der häufigste Klick, und die
            # geprüfte Antwort liegt bereits im Haus — ein Modell darauf
            # kostet Geld und kann sie nur verschlechtern.
            fertig = lotti.deterministic_answer(store, screen, frage)
            if fertig:
                text, art = fertig
                zeiten["total_ms"] = round((time.perf_counter() - t0) * 1000)
                yield _sse({"type": "token", "text": text})
                ratslotse.record_activity(user["id"], "assistant_deterministic",
                                          client_kind(request))
                conversation_id = _lotti_turn_speichern(
                    ratslotse, user, body, screen, frage, text, "deterministic", None, [])
                yield _sse({"type": "done", "mode": "deterministic", "kind": art,
                            "next": None, "next_page": None,
                            # Geprüfter Text aus dem Haus (Glossar,
                            # Seitenwissen, „Lotti erklärt's einfach") — er
                            # ruht auf keiner Haushaltszahl, also steht auch
                            # keine Grundlage darunter.
                            "evidence": [],
                            "glossary": [], "timings": zeiten,
                            "conversation_id": conversation_id})
                return

            yield _sse({"type": "step", "step": "context"})
            # Das Konto geht als RECHTE und — nur bei „mein…" — als Themen
            # mit; nie als Name, Adresse oder Rollenwort.
            ctx = lotti.screen_context(store, screen, frage,
                                       permissions=rechte,
                                       ratslotse=ratslotse, user_id=user["id"],
                                       anderswo=_lotti_anderswo(store, screen))
            zeiten["context_ms"] = round((time.perf_counter() - t0) * 1000)
            yield _sse({"type": "step", "step": "answer"})

            buf = ""
            sent = 0
            marker = lotti.NEXT_MARKER
            try:
                werkzeuge = features.an("lotti-werkzeuge")
                for delta in lotti.explain_stream(store, screen, frage, ctx=ctx,
                                                  verlauf=verlauf, permissions=rechte,
                                                  werkzeuge=werkzeuge):
                    if isinstance(delta, lotti.Schritt):
                        # Lotti schlägt nach (Schalter `lotti-werkzeuge`) — ein
                        # Zwischenstand fürs Fenster, kein Antworttext.
                        yield _sse({"type": "step", "step": "lookup", "text": delta.text})
                        continue
                    if not buf and delta:
                        zeiten["ttft_ms"] = round((time.perf_counter() - t0) * 1000)
                    buf += delta
                    cut = buf.find(marker)
                    # Vor der Marke: senden. Ab der Marke: nur noch sammeln —
                    # „WEITER: ratsfrage" ist eine Anweisung an den Client,
                    # kein Satz für Leser*innen.
                    limit = cut if cut != -1 else max(0, len(buf) - len(marker))
                    if limit > sent:
                        yield _sse({"type": "token", "text": buf[sent:limit]})
                        sent = limit
                if marker not in buf and len(buf) > sent:
                    yield _sse({"type": "token", "text": buf[sent:]})
                    sent = len(buf)
            except Exception:  # noqa: BLE001 — Strom riss mitten in der Erklärung
                # Dasselbe Verhalten wie bei der KI-Frage: einmal komplett neu
                # erzeugen und den Torso ersetzen, statt ihn stehen zu lassen.
                _log.warning("explain_stream brach nach %d Zeichen ab — one-shot Ersatz",
                             len(buf), exc_info=True)
                ans = lotti.explain_question(store, screen, frage, ctx=ctx, verlauf=verlauf,
                                             permissions=rechte,
                                             werkzeuge=features.an("lotti-werkzeuge"))
                buf = ans
                yield _sse({"type": "replace",
                            "text": lotti.split_next(ans, rechte, route)[0]})

            text, weiter, zielseite = lotti.split_next(buf, rechte, route)
            # Die Weiterreichung bleibt dem Modell überlassen — die
            # deterministische Ergänzung steht jetzt GANZ OBEN und hat den
            # Aufruf dann gar nicht erst gemacht. Setzt das Modell die Marke
            # trotzdem (die Regex hat nicht gegriffen), geht das Fenster von
            # selbst ins Archiv: als zweiter Schritt derselben Runde, unter
            # der Erklärung, die stehen bleibt.
            if weiter == "ratsfrage":
                ratslotse.record_activity(user["id"], "assistant_to_ask_auto",
                                          client_kind(request))
            # `seite` ist kein Wert für das Feld `next`: Dort steht, ob die
            # Frage ins Archiv gehört — der Seiten-Verweis reist in
            # `next_page`. Zwei Bedeutungen in einem Feld hätten den Client
            # (und das gespeicherte Gespräch) „Den Rat fragen" anbieten
            # lassen, wo auf eine Haushalts-Seite verwiesen wurde.
            if weiter == "seite":
                weiter = None
            zeiten["total_ms"] = round((time.perf_counter() - t0) * 1000)
            _log.info("assistant_timings route=%s element=%s %s", route,
                      screen.element_key or "-",
                      " ".join(f"{k}={v}" for k, v in sorted(zeiten.items())))
            ratslotse.record_activity(user["id"], "assistant_explain", client_kind(request))
            begriffe = [b["begriff"] for b in ctx.get("glossary") or []]
            # **Aus dem KONTEXT, nicht aus dem Antworttext.** Welche Zeile das
            # Modell benutzt hat, weiß niemand — was ihm vorlag, schon. Die
            # Liste kommt deshalb aus derselben Auswahl, die den Prompt
            # gefüllt hat (`qa.geld_auswahl`), und die Beschriftung im Fenster
            # sagt genau das: „Grundlage:".
            # Die Antwort ist hier fertig: Sie ordnet die Belege (genannte
            # Vorlagen zuerst, die markierte Zeile zählt als genannt), die
            # Quellen selbst kommen weiter nur aus dem Kontext.
            belege = lotti.kontext_belege(ctx, text, screen.selection)
            conversation_id = _lotti_turn_speichern(
                ratslotse, user, body, screen, frage, text, "explain", weiter, begriffe,
                belege)
            # **Die stille Stichprobe** (Schalter `lotti-selbstpruefung`,
            # council/self_check.py): Für einen Anteil der Antworten prüft der
            # Server NACH dem `done`-Rahmen — als Hintergrund-Aufgabe der
            # Antwort, die erst läuft, wenn der Strom beim Client ist. Hier
            # wird nur vorgemerkt; der Prompt ist derselbe, den Lotti bekam.
            if features.an("lotti-selbstpruefung") and text.strip() and self_check.gezogen():
                messages, _extra = lotti.explain_messages(screen, frage, ctx, verlauf)
                nachlauf.update(user_id=user["id"], route=route, frage=frage, text=text,
                                context=messages[0]["content"],
                                skip_judge=(weiter == "ratsfrage"))
            yield _sse({"type": "done", "mode": "explain", "kind": "model",
                        "next": weiter,
                        # Der Verweis auf eine andere Haushalts-Seite, als Ziel
                        # für den Chip „Weiter zu: …". Route und Titel kommen
                        # aus `kern/knowledge.py`, nicht aus dem Antworttext:
                        # Das Modell darf die Seite VORSCHLAGEN, gelten lässt
                        # sie `split_next` (in PAGES, im Haushalt, erreichbar).
                        "next_page": ({"route": zielseite.route, "title": zielseite.title}
                                      if zielseite else None),
                        # Die Fachwörter, die im Kontext standen — das Fenster
                        # macht daraus Verweise aufs Glossar.
                        "glossary": begriffe,
                        # Die Papiere hinter den Zahlen im Prompt, höchstens
                        # drei (`assistant.BELEGE_MAX`), genannte zuerst.
                        "evidence": belege,
                        "timings": zeiten,
                        "conversation_id": conversation_id})
        except Exception as exc:  # noqa: BLE001 — Fehler beim Client sichtbar machen
            _log.exception("Lottis Erklärung fehlgeschlagen")
            # **Auch in die Fehlerliste** (Admin-Panel *Fehler*, Mail bei der
            # ersten Begegnung). Der Strom hat schon mit 200 geantwortet, der
            # 500er-Handler in `main.py` sieht diese Ausnahme also nie — bis
            # 03.10.2026 stand sie nur im Log. Gespeichert wird, was
            # `kern.fehler.aufbereiten` durchlässt: keine Frage, kein
            # Seiteninhalt, die Route als Vorlage.
            melden = fehlersammler.sammeln(
                exc, request.method, getattr(request.scope.get("route"), "path", None),
                request.url.path)
            if melden:
                meldungen.append(melden)
            yield _sse({"type": "error", "message": "Erklärung fehlgeschlagen."})

    return StreamingResponse(
        person_gate.masked(gen(), frage), media_type="text/event-stream",
        # `no-transform`: Ohne das komprimiert die Next-Weiterleitung den
        # Strom und hält kleine Antworten zurück, bis sie fertig sind —
        # Lotti „schrieb" dann nichts und alles kam auf einmal (FS-11).
        headers={"Cache-Control": "no-cache, no-transform", "X-Accel-Buffering": "no"},
        # Läuft erst, wenn der Strom ausgeliefert ist — niemand wartet darauf.
        background=BackgroundTask(_lotti_nachlauf, nachlauf, meldungen))


class ScreenContext(BaseModel):
    """Was die Person vor sich hatte, als sie die Ratsfrage gestellt hat.

    **Wozu.** Eine Frage aus Lottis Fenster trägt ihren Gegenstand oft nicht
    im Wortlaut: „Und wer hat das beantragt?" steht neben einer Tabellenzeile,
    die das „das" benennt. Ohne den Bildschirm sucht das Archiv nach nichts.

    **Kürzer gedeckelt als bei ``/explain``** (600 statt 1.200 Zeichen): Dort
    TRÄGT der Element-Text die Antwort, hier ist er Beiwerk — die Antwort
    kommt aus den Beschlüssen, und ein langer Baustein verdrängte sie nur.
    """
    route: str = Field(max_length=200)
    heading: str = Field(default="", max_length=200)
    element_title: str = Field(default="", max_length=200)
    element_text: str = Field(default="", max_length=qa.SCREEN_ELEMENT_MAX)
    selection: str = Field(default="", max_length=qa.SCREEN_SELECTION_MAX)
    # Die Kennungen aus der Adresszeile — dieselbe Form wie bei ``/explain``.
    # **Ohne sie verliert der Weg ins Archiv seinen Gegenstand:** Auf der Seite
    # des Beschlusses „Weitenmesser im Marschwegstadion" (Nr. 2982) beantwortete
    # „Wer hat dagegen gestimmt?" am 21.09.2026 eine Frage zu den
    # Stadion-Richtlinien von 2025 — der Text allein reicht zur Ähnlichkeit,
    # nicht zur Identität. Optional mit leerem Default: Die ausgelieferte
    # iOS-App schickt das Feld nicht (ios/CLAUDE.md).
    refs: ExplainRefs = Field(default_factory=ExplainRefs)
    # **Wer fragt: Lottis Fenster oder die Seite selbst?** Bis 11/2026 schickte
    # nur Lottis Fenster einen Bildschirm mit, und „hat `screen`" hieß deshalb
    # „Lotti-Gespräch". Seitdem fragen auch die Punkt-Seite (über die
    # Fragen-Seite) und der Chat direkt auf Punkt- und Beschluss-Seite mit
    # ihrem Gegenstand — deren Gespräche gehören auf die Fragen-Seite, nicht in
    # Lottis Fenster. Vorgabe ``lotti``: So bleibt Lotti, die das Feld nicht
    # kennt, wie sie war.
    surface: Literal["lotti", "page"] = "lotti"


class AskBody(BaseModel):
    # Zwei Grenzen, aus zwei Prüfungen (Rückmerge 10/2026):
    # - **Abgewiesen über 2.000 Zeichen** (zweite Sicherheitsprüfung, F2):
    #   Ohne Obergrenze liefen Orts-, Sitzungs- und Glossarsuche als Regex über
    #   Megabytes und hielten den GIL des einzigen API-Prozesses. 2.000, weil
    #   die Clients die Eingabe nicht kürzen — eine lang getippte Frage soll
    #   keinen 422 bekommen.
    # - **Gekappt auf 300 darunter** (Review 05.10.2026): Suche, Analyse und
    #   Rerank laufen über den ganzen Text; der Prompt nimmt ohnehin nur die
    #   ersten 300 Zeichen (``question[:300]``). `mode="after"`, damit die
    #   Längenprüfung VOR dem Kappen greift.
    question: str = Field(min_length=1, max_length=2000)

    @field_validator("question", mode="after")
    @classmethod
    def _frage_kappen(cls, v: str) -> str:
        return v[:QA_FRAGE_MAX]
    # Chat-Modus (Paket A): die letzten Runden erlauben Anschlussfragen wie
    # „Und was kostet das?" — die Analyse kondensiert daraus eine eigenständige
    # Suchfrage. Ohne Verlauf verhält sich /ask exakt wie bisher.
    history: list[AskTurn] = Field(default_factory=list, max_length=4)
    # „Meine Gespräche" (6a): laufendes Gespräch, an das der Turn gehängt wird —
    # nur wirksam, wenn das Konto saves_conversations = 1 gesetzt hat.
    conversation_id: int | None = Field(default=None, ge=1)
    # „Einfacher erklären": die zuletzt angezeigte Antwort im VOLLTEXT — genau
    # die soll umgeschrieben werden. Der `verlauf` taugt dafür nicht, dort ist
    # jede Antwort auf 600 Zeichen gekappt (er dient dem Auflösen von
    # Rückbezügen, nicht dem Zitieren). Wird nur benutzt, wenn die Frage
    # tatsächlich um eine einfachere Fassung bittet; alte App-Versionen senden
    # das Feld nicht und bekommen die einfache Fassung aus den Beschlüssen.
    previous_answer: str = Field(default="", max_length=8000)
    # Kam die Frage aus einem Vorschlags-Chip oder wurde sie getippt? Der
    # Client weiß es genau; der Server könnte es nur raten, indem er den Text
    # gegen die Chip-Vorlagen hält — und läge falsch, sobald jemand dieselbe
    # Frage selbst tippt. Gemessen am 08.09.2026 kam ein Viertel aller Fragen
    # wörtlich aus einem Chip; ob das an guten Vorschlägen liegt oder daran,
    # dass niemand ins Feld tippt, ist die Frage dahinter.
    from_suggestion: bool = False
    # Kam die Frage aus Lottis Fenster? Dann reist der Bildschirm mit — und
    # ANS ENDE, optional und nullbar: Die ausgelieferte iOS-App schickt das
    # Feld nicht, und ein Pflichtfeld hier bräche sie (ios/CLAUDE.md).
    screen: ScreenContext | None = None
    # Zeichnet der Client Markdown-Tabellen (Schalter ``antwort-tabellen``)?
    # Das Web immer; die App sagt es selbst, ab dem Stand, der sie zeichnet —
    # ausgelieferte Stände schicken das Feld nicht und bekämen sonst rohe
    # Striche.
    tables: bool = False


# Q&A sizing: show up to QA_TOP_K reranked decisions as sources, feed the most
# relevant QA_ANSWER_N to the LLM for a focused, cited answer. QA_MIN_SCORE drops
# the near-irrelevant tail from the displayed sources (sigmoid relevance).
QA_TOP_K = 40
QA_ANSWER_N = 20
#: So many leading search hits stay in the prompt even where a curated file
#: would drop them as routine decisions of its matter.
QA_AKTE_SUCHKOPF = 10
QA_MIN_SCORE = 0.2
# Sitzungs-Fragetyp: der Antwort-Kontext trägt die GANZE Sitzung — der Deckel
# schützt nur vor Ausreißern (größte Rats-Tagesordnung im Bestand: 47 TOPs).
QA_SITZUNG_N = 60
# jina-reranker-v2 logits are negative-centred (a clearly relevant match still scores
# below 0), so a raw sigmoid under-sells good hits (~50 % for the top result). Shift by
# a fixed bias so a relevant decision reads as a high-but-honest relevance.
QA_RERANK_BIAS = 1.5


def _qa_retrieve(store: CouncilStore, q: str, expanded: str,
                 timings: dict | None = None,
                 varianten: list[str] | None = None,
                 place_ids: list[int] | None = None,
                 hinweis_ids: list[int] | None = None,
                 allowed_ids: list[int] | None = None) -> tuple[list[dict], str]:
    """Hybrid retrieval + cross-encoder rerank → candidates in relevance order, each
    with an *absolute* relevance score: the sigmoid of the reranker logit, NOT a
    min-max normalisation (which forced the weakest hit to a misleading 0 %). Falls
    back to keyword retrieval when embeddings/the reranker are unavailable.

    ``place_ids`` are the newest decisions of the asked place (anchors);
    ``allowed_ids`` is everything the place holds (the filter). Without it the
    filter is ``place_ids``, as before."""
    if allowed_ids is None:
        allowed_ids = place_ids
    try:
        from council import embeddings as emb
        # Akkuratheits-Paket: deterministische Signale neben der Semantik —
        # Entitäts-Anker (benannte Objekte der Frage) in den Rerank-Pool,
        # Frische-Bonus bei Sachstands-Formulierungen.
        entity_anchors = qa.anker_ids_fuer(store, q, [expanded, *(varianten or [])])
        # `hinweis_ids`: Beschlüsse eines von der Analyse GEWÄHLTEN Ortes —
        # Anker wie die Entitäten, aber kein Filter (`allowed_ids` bleibt aus).
        anchors = list(dict.fromkeys([*entity_anchors, *(place_ids or []),
                                      *(hinweis_ids or [])]))
        hits = emb.hybrid_search(store, q, expanded, top_k=QA_TOP_K, pool=55, timings=timings,
                                 varianten=varianten,
                                 anker_ids=anchors,
                                 allowed_ids=allowed_ids,
                                 recency=qa.recency_intent(q))
        if hits:
            candidates = store.get_decisions_by_ids([h[0] for h in hits])  # preserves order
            score = {h[0]: h[1] for h in hits}
            for c in candidates:
                logit = score.get(c["id"])
                c["score"] = round(1.0 / (1.0 + math.exp(-(logit + QA_RERANK_BIAS))), 3) if logit is not None else None
            # „Ältere Station"-Marker: überholte Zwischenstände derselben
            # Vorlage werden im Kontext als solche ausgewiesen.
            qa.markiere_veraltete(store, candidates)
            return [c for c in candidates if (c.get("score") or 0) >= QA_MIN_SCORE] or candidates, "semantisch"
    except Exception:  # noqa: BLE001 — fastembed missing/any failure → keyword fallback
        pass
    cands = store.get_goal_candidates(qa.extract_keywords(q), limit=QA_TOP_K)
    ids = [c["id"] for c in cands]
    if allowed_ids is not None:
        allowed = set(allowed_ids)
        ids = [decision_id for decision_id in ids if decision_id in allowed]
        if not ids:
            ids = (place_ids or allowed_ids)[:QA_TOP_K]
    return store.get_decisions_by_ids(ids), "keyword"


def _sse(obj: dict) -> str:
    return f"data: {json.dumps(obj, ensure_ascii=False)}\n\n"


def _qa_source(c: dict) -> dict:
    # amount_eur + factions tragen die Fragetyp-Bausteine des Ratsgesprächs
    # (Geld-Betrag, Antragsteller-Tag) — deterministisch aus den Quellen,
    # nie vom Sprachmodell (Design RG-04/RG-05).
    return {
        "id": c["id"], "title": c.get("title"), "summary": c.get("summary"),
        "policy_field": c.get("policy_field"), "outcome": c.get("outcome"),
        "session_date": c.get("session_date"), "committee": c.get("committee"),
        "score": c.get("score"), "amount_eur": c.get("amount_eur"),
        # Kostenentwicklung (10.08.26): Familien-Erkennung (gleiche Vorlage)
        # für das ehrliche Delta im Geld-Baustein — nur dort ist „gestiegen
        # von X auf Y" belegbar, alles andere wäre ein Äpfel/Birnen-Vergleich.
        "template_number": c.get("template_number"),
        "factions": qa._factions_of(c),
        # Bei einem expliziten Ortsfilter: exakte Zuordnung samt Fundstelle.
        # So bleibt im UI prüfbar, weshalb dieser Beschluss zum Ort gehört.
        "location_matches": c.get("location_matches") or [],
        # 5a/I-10: verortete Entität für die Mini-Karte unter der Antwort.
        "ort_name": c.get("ort_name"), "lat": c.get("lat"), "lon": c.get("lon"),
    }


def _presse_kompakt(rows: list[dict]) -> list[dict]:
    """Anzeige-Form der Presse-Treffer — identisch im sources-Event und im
    Gesprächs-Snapshot, damit ein geladenes Gespräch nichts verliert."""
    return [{"title": p.get("title"), "url": p.get("url"),
             "date": p.get("date"),
             # Der Anriss stand längst in der Abfrage (``presse_by_ids`` kürzt
             # den Volltext auf 600 Zeichen), fiel hier aber wieder raus: Die
             # Karte trug nur einen Titel und einen Link auf die Stadt-Seite,
             # die Meldung selbst musste man auswärts lesen (Tims Befund
             # 01.09.2026).
             "excerpt": (p.get("auszug") or "")[:600]} for p in rows]


def _sitzungen_kompakt(sitzungen: list[dict]) -> list[dict]:
    """Anzeige-Form der aufgelösten Sitzungen (Sitzungs-Fragetyp) für den
    Tagesordnungs-Baustein im Chat — identisch im sources-Event und im
    Gesprächs-Snapshot, damit ein geladenes Gespräch nichts verliert. Die
    Tagesordnung wird auf wenige TOPs angerissen; ``n_agenda`` trägt die
    Gesamtzahl für die „+ n weitere"-Zeile."""
    out = []
    for s in sitzungen:
        agenda = s.get("agenda") or []
        # Der Anriss zeigt INHALTE, keine Formalien: Beschlussfähigkeit,
        # Protokoll-Genehmigung & Co. stehen in jeder Sitzung vorn und füllten
        # alle sechs Plätze der Rats-Karte (dev-Probe 26.08.). Derselbe Filter
        # wie in der Wochenvorschau; nur wenn NUR Formalien da sind, bleiben
        # sie als ehrlicher Rest stehen.
        inhalt = [a for a in agenda
                  if not CouncilStore._FORMALIE_RE.search(a.get("title") or "")]
        out.append({
            "ksinr": s.get("ksinr"), "committee": s.get("committee"),
            "session_date": s.get("session_date"),
            "session_time": s.get("session_time"), "location": s.get("location"),
            "kuenftig": bool(s.get("kuenftig")),
            "n_beschluesse": len(s.get("decision_ids") or []),
            "agenda": [{"item_number": a.get("item_number"),
                        "title": a.get("title")} for a in (inhalt or agenda)[:6]],
            "n_agenda": len(agenda),
        })
    return out


def _debatten_kompakt(rows: list[dict]) -> list[dict]:
    # `kind`, nicht `art`: Die Spalte heißt seit dem Englisch-Umbau so. Hier
    # stand bis 30.09.2026 d.get("art") — immer None, und im Baustein fehlten
    # „Rede“/„Anfrage“ und das Abzeichen „Zusage der Verwaltung“.
    return [{"id": d.get("id"), "speaker": d.get("speaker"), "party": d.get("party"),
             "kind": d.get("kind") or d.get("art"), "agenda_item": d.get("top"),
             "excerpt": (d.get("text") or "")[:2000],
             "committee": d.get("committee"),
             "date": d.get("session_date"),
             "minutes_url": d.get("minutes_url"),
             # PDF-Seite der Fundstelle (Sprecher-Anker); None = Link ohne #page.
             "minutes_page": d.get("page")} for d in rows]


def _anlagen_kompakt(rows: list[dict]) -> list[dict]:
    """Anzeige- und Snapshot-Form der gefundenen Gutachten/Anlagen.

    ``nr`` verbindet den Marker [A1] im Antworttext stabil mit der Karte. Der
    längere Fundstellen-Text bleibt nur im Modellkontext; die Oberfläche zeigt
    einen kurzen, prüfbaren Anriss und verlinkt auf das Originaldokument.

    Die Nummer steht unter beiden Namen: Das Web liest ``number``, die
    ausgelieferte iOS-App nur ``nr``.
    """
    return [{"number": a.get("nr"), "nr": a.get("nr"),
             "label": a.get("label"), "url": a.get("url"),
             "template_number": a.get("template_number"),
             "template_title": a.get("template_title"),
             "excerpt": (a.get("citation") or "")[:220],
             # A document of the item the question was asked at.
             **({"own": True} if a.get("own") else {})} for a in rows]


def _attachments_with_nr(attachments: list | None) -> list:
    """Attachments of a saved answer, readable for the iOS app.

    The app finds the document behind [A1] by ``nr``. Answers saved before
    22.12.2026 only carry ``number``; without this the marker in them opens
    nothing.
    """
    return [{**a, "nr": a["number"]}
            if isinstance(a, dict) and a.get("nr") is None and a.get("number") is not None
            else a for a in attachments or []]


def _share_quelle(c: dict) -> dict:
    """Die Form eines Beschlusses in einer geteilten Antwort — dieselbe wie im
    Gespräch (``_qa_source``): Betrag, Fraktionen und Ort tragen die Bausteine
    unter der Antwort (Geld, Parteien, Karte). Bis 12/2026 nur Titel, Datum,
    Gremium und Ergebnis — die geteilte Antwort zeigte deshalb weniger als die
    im Gespräch."""
    return {**_qa_source(c), "title": (c.get("title") or "")[:300]}


#: Was unter einer Antwort steht, außer Belegen und Grafik — eine Liste, damit
#: Gespräch und geteilte Antwort dieselben Felder festhalten. ``qtype`` trägt
#: den Fragetyp-Baustein (Verlauf, Geld, Partei).
ANTWORT_BEILAGEN = ("qtype", "evidence_level", "planning_procedures", "sessions",
                    "records_state", "timeline", "key_facts", "steckbriefe")


def _antwort_festhalten(ratslotse: Store, user: dict, frage: str, answer_text: str,
                        candidates: list[dict], cited: list[int], *,
                        presse_rows: list[dict] | None = None,
                        debatten_rows: list[dict] | None = None,
                        anlagen_rows: list[dict] | None = None,
                        grafik: dict | None = None,
                        rules: dict | None = None,
                        beilagen: dict | None = None) -> str | None:
    """Die Antwort so festhalten, wie der Server sie geliefert hat.

    **Die ganze Antwort, nicht nur ihr Text** (Tim, 08.12.2026: „die ganze
    Antwort sollte geteilt werden"): neben Beschlüssen, Debatten, Presse,
    Anlagen, Grafik und Geschäftsordnung auch ``beilagen`` — Fragetyp,
    Ausblick, Tagesordnung, Alter der Belege, Verlauf, Eckdaten und
    Steckbriefe (``ANTWORT_BEILAGEN``) — und die übrigen Treffer
    (``more_sources``). Die Lesehilfen der Tabellen rechnet das Lesen der
    geteilten Antwort aus dem Text (``qa_share_lesen``).

    Geteilt wird ab 10/2026 nur noch diese Kopie (``qa_share_anlegen``). Bis
    dahin schickte der Client Antwort, Zitate und Parteipositionen selbst — und
    der Server veröffentlichte unter ratslotse.de, was immer darin stand,
    beschriftet als automatische Antwort (zweite Sicherheitsprüfung, F3).
    Nie ein Blocker: Scheitert das Festhalten, fehlt nur das Teilen.
    """
    if not answer_text.strip():
        return None
    try:
        nach_id = {c["id"]: c for c in candidates}
        zitiert = set(cited)
        return ratslotse.qa_answer_record_save(
            int(user["id"]), frage.strip(), answer_text,
            [_share_quelle(nach_id[i]) for i in cited if i in nach_id][:40],
            {**{k: v for k, v in (beilagen or {}).items() if k in ANTWORT_BEILAGEN and v},
             # Die übrigen Treffer — im Gespräch „N weitere" unter den zitierten.
             "more_sources": [_share_quelle(c) for c in candidates
                              if c["id"] not in zitiert][:30],
             "debates": _debatten_kompakt(debatten_rows or [])[:20],
             "press_releases": _links_pruefen(_presse_kompakt(presse_rows or []))[:10],
             # Zitierte zuerst: Was beim Nachschlagen dazukam, steht hinten —
             # hinter den ersten zehn fehlte sonst der Beleg zum Marker.
             "attachments": _links_pruefen(_anlagen_kompakt(sorted(
                 anlagen_rows or [], key=lambda a: f"[A{a.get('nr')}]" not in answer_text)))[:10],
             "chart": _grafik_pruefen(grafik),
             # Die Karte „Aus der Geschäftsordnung": Bei Verfahrensfragen oft
             # der einzige Beleg. Sie stammt aus DIESEM Server
             # (council/rules_of_procedure.card) — dieselbe Herkunft wie alles
             # andere in dieser Kopie (Rückmerge 10/2026: auf dev reichte bis
             # dahin der Client die Karte zurück).
             "rules_of_procedure": rules})
    except Exception:  # noqa: BLE001 — Teilen ist Zusatz, nie Blocker
        _log.exception("Antwort ließ sich nicht festhalten")
        return None


def _turn_speichern(ratslotse: Store, user: dict, body: AskBody, q_suche: str,
                    answer_text: str, candidates: list[dict],
                    cited: list[int],
                    answer_id: str | None = None,
                    presse_rows: list[dict] | None = None,
                    debatten_rows: list[dict] | None = None,
                    anlagen_rows: list[dict] | None = None,
                    planungen: list[dict] | None = None,
                    grafik: dict | None = None,
                    sitzungen: list[dict] | None = None,
                    stand: dict | None = None,
                    unclear: bool = False,
                    zeitleiste: dict | None = None,
                    eckdaten: dict | None = None,
                    rules: dict | None = None,
                    tabellen: list | None = None,
                    beilagen: dict | None = None) -> int | None:
    """„Meine Gespräche" (6a): Turn ins laufende Gespräch hängen (oder eines
    eröffnen) — nur mit ausdrücklicher Einwilligung, nie als Blocker.

    Nur wenn der Client das Feld ``conversation_id`` überhaupt kennt: Alte
    App-Versionen senden es nie und können die zurückgegebene id nicht
    weiterreichen — jede Frage würde sonst ein 1-Turn-Fragment eröffnen und
    die Gespräche-Liste fluten (Review-Befund B5). Ein frisch eröffnetes
    Gespräch wird wieder gelöscht, wenn der Turn-Insert scheitert — sonst
    bliebe ein leerer Eintrag in der Liste zurück (Befund B2)."""
    try:
        if "conversation_id" not in body.model_fields_set:
            return None
        if not answer_text.strip() or ratslotse.get_qa_speichern(user["id"]) != 1:
            return None
        conversation_id = body.conversation_id
        neu = conversation_id is None
        if neu:
            # **Kam die Frage aus Lottis Fenster, ist es ein Lotti-Gespräch.**
            # Nur dort reist ein `screen` mit (die Fragen-Seite und die App
            # schicken keinen). Bis 22.09.2026 entstand hier immer ein
            # `ask`-Gespräch — solange der Weg ins Archiv an einem Knopf hing,
            # war das ein Randfall; seit Lotti von selbst hingeht, ist es der
            # Normalfall: Die ERSTE Frage im Fenster legte dann ein Gespräch
            # der falschen Art an, und die nächste Erklärung landete nicht
            # darin (gemessen am 22.09.2026: Gespräch 51, kind=ask).
            conversation_id = ratslotse.qa_gespraech_start(
                user["id"], q_suche or body.question,
                kind="lotti" if body.screen and body.screen.surface == "lotti" else "ask")
            if conversation_id is None:
                return None
        zitiert = set(cited)
        # Presse + Debatten gehören MIT in den Snapshot: Ohne sie öffnete ein
        # gespeichertes Gespräch ohne den „Aktuelles von der Stadt"-Block und
        # ohne Debatten — und damit auch ohne den Parteien-Baustein, der am
        # Debatten-Gate hängt (Tims Befund 10.08.).
        quellen_json = json.dumps(
            {"sources": [_qa_source(c) for c in candidates if c["id"] in zitiert],
             "cited": cited,
             # Die KONDENSIERTE Frage mit in den Snapshot: „Und was kostet
             # das?" wird beim Antworten zu einer eigenständigen Frage
             # verdichtet, und Bausteine, die danach nachladen (der
             # Parteien-Baustein), schlüsseln darauf. Ohne sie baute ein
             # wiederhergestelltes Gespräch den Turn mit der Originalfrage auf
             # — anderer Schlüssel, also lud der Baustein beim Zurückwechseln
             # auf den Fragen-Tab komplett neu und fragte dabei mit der
             # kontextlosen Frage (Tims Befund 21.08.2026).
             "context": q_suche,
             # Damit ein wieder geöffnetes Gespräch noch geteilt werden kann.
             **({"answer_id": answer_id} if answer_id else {}),
             "press_releases": _presse_kompakt(presse_rows or []),
             "debates": _debatten_kompakt(debatten_rows or []),
             "attachments": _anlagen_kompakt(anlagen_rows or []),
             # Der Ausblick gehört wie Presse und Debatten in den Snapshot,
             # sonst öffnet ein gespeichertes Gespräch ohne „Wie es weitergeht".
             "planning_procedures": planungen or [],
             # Und die Grafik aus demselben Grund: Ein gespeichertes Gespräch
             # soll aussehen wie das Gespräch, aus dem es stammt.
             "chart": grafik,
             # Der Tagesordnungs-Baustein ebenso (Sitzungs-Fragetyp).
             "sessions": _sitzungen_kompakt(sitzungen or []),
             # Und das Alter der Belege: Ein gespeichertes Gespräch zeigte
             # sonst dieselbe Antwort ohne den Hinweis „Ältere Aktenlage".
             "records_state": stand or None,
             # Und der Verlauf des Vorgangs (Akte), aus demselben Grund.
             **({"timeline": zeitleiste} if zeitleiste else {}),
             **({"key_facts": eckdaten} if eckdaten else {}),
             # Und die Karte „Aus der Geschäftsordnung", aus demselben Grund.
             **({"rules_of_procedure": rules} if rules else {}),
             # Und die Lesehilfen der Tabellen (report_table.analyse_answer).
             **({"table_analysis": tabellen} if tabellen else {}),
             # Und Fragetyp und Steckbriefe: Ohne sie öffnete ein Gespräch
             # ohne den Fragetyp-Baustein und ohne „Worum es geht".
             **({"qtype": beilagen["qtype"]} if beilagen and beilagen.get("qtype") else {}),
             **({"steckbriefe": beilagen["steckbriefe"]}
                if beilagen and beilagen.get("steckbriefe") else {}),
             # Und die Marke der Rückfrage: Ohne sie sähe der Turn beim
             # Wiederöffnen aus wie eine Antwort ohne Treffer.
             **({"unclear": True} if unclear else {})}, ensure_ascii=False)
        if not ratslotse.qa_turn_speichern(conversation_id, user["id"],
                                     body.question, answer_text, quellen_json):
            if neu:
                ratslotse.qa_gespraech_loeschen(conversation_id, user["id"])
            return None
        return conversation_id
    except Exception:  # noqa: BLE001 — Speichern ist Zusatz, nie Blocker
        return None


@router.post("/ask", response_class=EventStreamResponse, responses=SSE_FRAGE)
def ask(body: AskBody, request: Request, user: dict = Depends(require_active),
        store: CouncilStore = Depends(get_council_store),
        cities: CitiesStore = Depends(get_cities_store),
        ratslotse: Store = Depends(get_store)) -> StreamingResponse:
    """Answer a free-text question from the decisions, streamed as Server-Sent Events:
    progress steps → the ranked source decisions (the moment retrieval+rerank finish)
    → the answer token-by-token → a final event with the cited ids. Streaming makes
    the wait feel far shorter (sources show in ~2 s) and degrades gracefully if a
    proxy buffers it (the client then renders the same final state at once)."""
    if not user.get("limits_unlocked"):  # Admin kann Konten befreien (web_users.limits_unlocked)
        # Mobilfunkanbieter bündeln viele Geräte hinter derselben öffentlichen
        # Adresse. Das Konto ist hier bereits sicher authentifiziert und damit
        # der faire, stabile Schlüssel für das Kosten-Limit.
        qa_limiter.check(request, subject=user["id"])
        # Das Tageskontingent (`qa.TAGES_KONTINGENT`, dort begründet). Der
        # Fenster-Zähler oben allein ließ 1.440 Fragen am Tag zu. Der Satz ist
        # für Menschen geschrieben: Web und App zeigen `detail` — die
        # ausgelieferte App zeigt bei jedem Fehler genau diesen Text.
        if ratslotse.aktivitaet_heute(user["id"], qa.KONTINGENT_MERKMAL) >= qa.TAGES_KONTINGENT:
            raise HTTPException(status.HTTP_429_TOO_MANY_REQUESTS, qa.KONTINGENT_TEXT)
    ratslotse.record_activity(user["id"], "ai_question", client_kind(request))  # Admin-Statistik (20a)
    # Tabellen in der Antwort (Schalter ``antwort-tabellen``): im Web und in
    # App-Ständen, die sie zeichnen (``AskBody.tables``).
    tabellen = features.an("antwort-tabellen") and (client_kind(request) == "web" or body.tables)
    # Kam die Frage aus Lottis Fenster? Eigener Zähler — „wie oft führt eine
    # Erklärung ins Archiv?" ist die Frage, an der hängt, ob der zweite
    # Antwortweg etwas bringt.
    q = body.question.strip()
    if len(q) < 4:
        raise HTTPException(status.HTTP_400_BAD_REQUEST, "Bitte eine etwas längere Frage stellen.")
    bildschirm = person_lock.mask_tree(body.screen.model_dump()) if body.screen else None
    pinned_dossier: str | None = None
    # The question block of a topic page ("Frag den Rat zu diesem Thema") — not
    # Lotti's window on that page, which answers anything. Only here a question
    # about another subject is sent on to the open question page.
    page_block = False
    other_topic = False
    #: Asked in the box on the page of an agenda item or a decision.
    item_page = False
    if bildschirm:
        # Derselbe Riegel wie bei `/explain`: Die Überschrift der Seite kann
        # den Anzeigenamen tragen („Moin, <Name>!" auf `/dashboard`), und von
        # hier geht sie in `qa.screen_block` — also in den Prompt.
        bildschirm["heading"] = lotti.ueberschrift_ohne_konto(
            bildschirm.get("heading") or "", user.get("display_name"))
        # Nur Lottis Fenster: Fragt die Seite selbst (`surface: "page"`), ist
        # niemand aus einer Erklärung ins Archiv gegangen.
        if bildschirm.get("surface") != "page":
            ratslotse.record_activity(user["id"], "assistant_to_ask", client_kind(request))
        # Von der Seite eines Tagesordnungspunkts: den Punkt nachschlagen, nie
        # raten. Hat er einen Beschluss, ist DER der Gegenstand (wie auf der
        # Beschluss-Seite); sonst nennt der Prompt den Punkt beim Namen.
        refs = bildschirm.get("refs") or {}
        item_page = (bildschirm.get("surface") == "page"
                     and str(bildschirm.get("route") or "").rstrip("/") in ("/council/punkt", "/council/decision"))
        if item_page:
            ratslotse.record_activity(user["id"], "item_question", client_kind(request))
        if refs.get("ksinr") and refs.get("item_number") and not refs.get("decision_id"):
            punkt = store.agenda_item_subject(int(refs["ksinr"]), str(refs["item_number"]))
            if punkt and punkt.get("decision_id"):
                bildschirm["refs"] = {**refs, "decision_id": punkt["decision_id"]}
            elif punkt:
                # Das belegte Dossier als fester Kontext (Plan Vorlagen § 6.5):
                # Erst damit stimmt „An Bord · N Unterlagen".
                if features.an("aus-den-unterlagen"):
                    punkt["dossier_lines"] = store.dossier_lines(int(refs["ksinr"]), str(refs["item_number"]))
                punkt["ksinr"] = int(refs["ksinr"])
                try:
                    # Until the minutes are here, as on the page of the item.
                    if not store.has_protocol(punkt["ksinr"]):
                        punkt["preliminary_result"] = store.preliminary_result(punkt["ksinr"], punkt["item_number"])
                        if features.an("sitzungsbericht"):
                            punkt["report_text"] = session_report.item_text(
                                store.get_session_report(punkt["ksinr"]), punkt["item_number"])
                except Exception:  # noqa: BLE001 — an extra, never a blocker
                    _log.exception("Vorläufiges Ergebnis fehlgeschlagen für %s", punkt["ksinr"])
                try:
                    punkt["own_state"] = item_stations.own_state(
                        store, punkt["ksinr"], punkt["item_number"], punkt["title"])
                except Exception:  # noqa: BLE001 — an extra, never a blocker
                    _log.exception("Ergebnis der Sitzung fehlgeschlagen für %s", punkt["ksinr"])
                bildschirm["agenda_item"] = punkt
        # Eine Stelle in einer Unterlage (Verweis aus der Notiz): Ihr Text geht
        # als fester Kontext mit — nachgeschlagen an der Kennung, nie vom
        # Client geliefert.
        if refs.get("document_id"):
            stelle = store.document_page(int(refs["document_id"]), refs.get("page"))
            if stelle:
                bildschirm["document_ref"] = stelle
        # Curated topic page (`/council/thema?slug=<page_slug>`, flag
        # `themenseiten`): pin the materialized dossier as fixed Lotti context
        # (unless the question matches `is_excluded_query`). Requires existing
        # `themenakten` and `akten-suche` flags to stay enabled as well.
        on_topic_page = (str(bildschirm.get("route") or "").rstrip("/") == "/council/thema"
                         and bool(refs.get("slug")))
        curated = False
        if (on_topic_page
                and features.an("themenseiten")
                and features.an("themenakten")
                and features.an("akten-suche")):
            from council import themenakten as _themenakten
            _dossier = _themenakten.get_dossier_by_page_slug(str(refs["slug"]))
            curated = _dossier is not None
            page_block = _dossier is not None and bildschirm.get("surface") == "page"
            if _dossier is not None and not _themenakten.is_excluded_query(_dossier, q):
                _scope = _themenakten.load_dossier(store, _dossier.key, allow_compute=False)
                if _scope is not None:
                    pinned_dossier = _dossier.key
                    bildschirm["themenakte"] = _themenakten.screen_summary(store, _scope)
                    ratslotse.record_activity(user["id"], "themenakte_question", client_kind(request))
            elif page_block:
                # A hard exclusion of the dossier (Marschwegstadion on the page
                # of the new stadium): another subject, known without a model.
                # Counted as a question from the page all the same — the
                # counter of turned-away questions is read as a share of it.
                other_topic = True
                ratslotse.record_activity(user["id"], "themenakte_question", client_kind(request))
        # A topic page without a dossier: its name is the subject, so that
        # "Was wurde hier beschlossen?" does not come back as unclear.
        if on_topic_page and not curated:
            topic_name = store.entity_name(str(refs["slug"]))
            if topic_name:
                bildschirm["topic"] = {"name": topic_name}
    # ZUSÄTZLICH, nicht statt: `ai_question` bleibt die Gesamtzahl, sonst
    # verlören alle bestehenden Auswertungen die Chip-Fragen.
    if body.from_suggestion:
        ratslotse.record_activity(user["id"], "ai_question_chip", client_kind(request))

    def anderes_thema():
        """Asked in the question block of a topic page, about another subject:
        no search and no answer here. The page shows the sentence and the way
        to the open question page (`other_topic`); nothing is stored, and
        without `conversation_id` the page keeps its conversation."""
        ratslotse.record_activity(user["id"], "themenakte_question_other", client_kind(request))
        yield _sse({"type": "token", "text": qa.OTHER_TOPIC_TEXT})
        yield _sse({"type": "done", "cited": [], "other_topic": True})

    def gen():
        try:
            # Latenz je Schritt (ms) — geloggt und im done-Event mitgeschickt,
            # damit Prod-Fragen dieselben Kennzahlen liefern wie eval/run_qa.py.
            # (expand_ms misst seit dem Fragetyp-Routing den EINEN Analyse-Call
            # — Begriffe + Typ —, der Schlüssel bleibt für Vergleichbarkeit.)
            zeiten: dict = {}
            if other_topic:
                yield from anderes_thema()
                return
            runden = [r.model_dump() for r in body.history]
            if person_gate.blocked(store, q, runden, marked=body.screen.selection if body.screen else None):
                yield from person_gate.reply()
                return
            # Eine Runde mit DERSELBEN Frage ist keine Vorgeschichte, sondern
            # eine Dublette — sie machte aus der Weiterreichung aus Lottis
            # Fenster eine leere Anschlussfrage (`qa.verlauf_ohne_dieselbe_frage`).
            verlauf = person_lock.clean_history(qa.verlauf_ohne_dieselbe_frage(runden, q))
            # Der Suchweg (council/search_trail.py): jeder Schritt mit Text, sein
            # Ergebnis als zweiter Rahmen. Ältere Clients lesen nur `step`.
            yield _sse(trail.start("expand", "Frage einordnen"))
            t0 = time.perf_counter()
            # Findet der Wortlaut keinen Katalogort, wählt die Analyse aus der
            # Liste (`qa._ortsblock`) — kostet keinen zusätzlichen Aufruf.
            orte = qa.ortsliste(store) if qa.braucht_ortsliste(qa.finde_ort(q, store)) else None
            # Themen ohne wörtlichen Namen (Schalter `suche-ausbau`): die Analyse
            # wählt aus Kandidaten nach Wortanfang (`qa.themen_kandidaten`).
            suche_ausbau = features.an("suche-ausbau")
            themen = qa.themen_kandidaten(store, q) if suche_ausbau else None
            # Ohne Verlauf ist die Seite der Verlauf: Ihr Gegenstand geht als
            # erste Runde voraus, damit „Und was kostet das?“ ihn meint
            # (qa.seiten_gegenstand sagt, warum). Nur für die Analyse — das
            # gespeicherte Gespräch bekommt keine erfundene Runde.
            seite = qa.seiten_gegenstand(store, bildschirm) if bildschirm else None
            verlauf_analyse = verlauf or ([{"question": f"Ich bin auf der Seite zu: {seite}", "answer": ""}]
                                          if seite else [])
            # From the question block of a topic page the documents are fixed:
            # a short analysis that also says whether the question means the
            # topic at all (`qa.analyse_topic_question`, measured there). If
            # it fails, the general one takes over.
            analyse = None
            if page_block and pinned_dossier and bildschirm:
                _ta = bildschirm.get("themenakte") or {}
                analyse = qa.analyse_topic_question(
                    q, topic=" — ".join(t for t in (_ta.get("title"), _ta.get("description")) if t),
                    parts=_ta.get("teile"), verlauf=verlauf)
                zeiten["themenseite"] = analyse is not None
                if analyse is not None:
                    zeiten["analyse_weg"] = analyse.get("weg")
            if analyse is None:
                analyse = qa.analyse_query(q, verlauf=verlauf_analyse, orte=orte, themen=themen)
            expanded, typ = analyse["terms"], analyse["kind"]
            # Punktfrage (Datum/Zahl/Name)? Dann antwortet das Modell knapp —
            # der Befund kam aus einer echten Nutzer-Frage, der nach dem
            # gesuchten Datum noch fünf Redebeiträge folgten (12.08.).
            eng = bool(analyse.get("eng"))
            # „Einfacher erklären" (Befund Build 11): Der Wunsch nach einfacher
            # Sprache ist KEINE neue Frage — er verlangt dieselbe Auskunft in
            # anderer Sprache. Deshalb ein eigener Prompt statt einer weiteren
            # Zeile im Antwort-Prompt, wo er gegen zwei Dutzend Präzisions-
            # Regeln verlor. Erkennung am ROHEN Fragetext: die kondensierte
            # Fassung aus der Analyse hat den Wunsch schon wegübersetzt.
            einfach = qa.will_vereinfachung(q)
            if einfach:
                eng = False  # „kurz und knapp" und „einfach" sind zwei Register
            # Retrieval + Reranker arbeiten mit der EIGENSTÄNDIGEN Fassung der
            # Frage — „Und was kostet das?" sucht sonst nach nichts.
            q_suche = analyse["question"]
            zeiten["expand_ms"] = round((time.perf_counter() - t0) * 1000)
            # A follow-up only says whom it means once it is resolved.
            if q_suche != q and person_gate.blocked(store, q_suche):
                yield from person_gate.reply()
                return
            # Re-check excluded queries against the resolved search question
            # (e.g. a follow-up that pivots to Marschwegstadion or LzO).
            active_dossier = pinned_dossier
            if active_dossier:
                from council import themenakten as _themenakten
                _pd = _themenakten.get_dossier(active_dossier)
                _fremd = _pd is not None and _themenakten.is_excluded_query(_pd, q_suche)
                # Another subject, asked in the page's question block: no
                # answer here. Not for a greeting — that gets the query back.
                if page_block and not analyse.get("unklar") and (
                        _fremd or analyse.get("on_topic") is False):
                    yield from anderes_thema()
                    return
                if _fremd:
                    active_dossier = None
                    if bildschirm:
                        bildschirm.pop("themenakte", None)
            # Verfahrensfragen („Wie lange darf ein Ratsmitglied reden?") an
            # der Geschäftsordnung — deterministisch am Wortlaut, roh UND
            # kondensiert (council/rules_of_procedure.py). Nicht beim
            # Vereinfachen: Der Knopf schreibt die vorige Antwort um.
            rules_sel = (rules_of_procedure.Selection() if einfach
                          else rules_of_procedure.find(q, q_suche))
            # Wahlergebnisse („Wie ist die Sitzverteilung nach der Ratswahl?") —
            # ebenfalls am Wortlaut, roh UND kondensiert. Der Baustein kommt aus
            # dem eingefrorenen Wahlstand (election/answer_context.py).
            election_block = ""
            if not einfach and qa.wahlfrage(q, q_suche):
                try:
                    election_block = election_answer.prompt_block()
                except Exception:  # noqa: BLE001 — Zusatz, nie Blocker
                    _log.exception("Wahl-Baustein nicht gebaut")
            # Spielplatz-Bewertungen der Stadt (Anhang zur Spielleitplanung): am
            # Wortlaut erkannt, aus der eingecheckten, geprüften Tabelle
            # (council/spielplaetze.py) — kein Beschluss kennt Größe oder Punkte.
            spiel_block = ""
            if not einfach:
                try:
                    spiel_block = spielplaetze.prompt_block(q, q_suche)
                except Exception:  # noqa: BLE001 — Zusatz, nie Blocker
                    _log.exception("Spielplatz-Baustein nicht gebaut")
            # Personen-Fragetyp (10.08.26): nennt die Frage eine Ratsperson,
            # antworten wir aus DEREN Wortbeiträgen — deterministisch erkannt,
            # schlägt thema/verlauf (nicht aber partei/geld). Auch nicht bei
            # Vor- UND Nachname samt Partei: Das war am 16.10.2026 kurz so
            # (#1700) und kostete „Was hat Paul Behrens (SPD) … zum
            # Baumschutz gesagt und beantragt?“ drei Gold-Läufe in Folge
            # 18 % statt 35–47 % — der Partei-Weg trägt die Reden der Person
            # schon, dazu die Beschlüsse, nach denen „beantragt“ fragt.
            person = qa.finde_person(store, q_suche)
            if person and typ not in ("party", "money"):
                typ = "person"
            # Orts-Fragetyp: dieselbe deterministische Stammdaten-Erkennung wie
            # bei Personen. Ein Alias wie „Donnerschwee-Kaserne“ wird dabei auf
            # die stabile Orts-ID ``neu-donnerschwee`` aufgelöst.
            ort = qa.finde_ort(q_suche, store) or qa.finde_ort(q, store)
            # Aus Lottis Fenster auf der Karte: „hier" meint das Viertel dort.
            if not ort:
                ort = qa.screen_ort(store, bildschirm, q, unklar=bool(analyse.get("unklar")))
            # Der Ort, den die Analyse aus dem Katalog GEWÄHLT hat, ist nur ein
            # Hinweis, kein Filter: Seine Beschlüsse kommen zusätzlich in den
            # Rerank-Pool, mehr nicht. Als harter Filter (#1702) ordnete die
            # Analyse auch Gebäude und Plätze ihrem Stadtteil zu — „Weser-Ems-
            # Hallen“ → Innenstadt — und der Filter warf alles andere weg:
            # Gold 17.10.2026, Weser-Ems 56 → 19 Beschlüsse (0,56 → 0,00),
            # Schlossplatz 46 → 14, Heidbrook 40 → 6.
            ort_hinweis = qa.ort_hinweis(ort, analyse.get("ort_id"), store)
            # Der Ort ist grundsätzlich ein Filter, kein exklusiver Fragetyp:
            # Geld-, Partei-, Verlaufs-, Personen- und Sitzungsfragen behalten
            # ihre Spezialregeln. Nur eine allgemeine Themenfrage wird zur
            # reinen Ortsfrage.
            if ort and typ == "topic" and not person:
                typ = "place"
            # Sitzungs-Fragetyp (25.08.26): Nennt die Frage ein konkretes
            # Sitzungsdatum oder die letzte/nächste Sitzung eines Gremiums,
            # wird die Sitzung deterministisch aufgelöst und ihre Beschlüsse
            # kommen VOLLSTÄNDIG in den Kontext. Die Ähnlichkeitssuche allein
            # ließ beim Rückblick auf den Jugendhilfeausschuss vom 17.06.2026
            # drei der sechs TOPs weg, darunter einen echten Beschluss (echte
            # Nutzerfrage 25.08.). partei/geld/person behalten Vorrang.
            # Erkennung auf der kondensierten UND der rohen Frage: Die Analyse
            # schreibt „im Bauausschuss morgen" gern zu „am morgigen Tag" um —
            # was die Kondensierung an Signalwörtern verschluckt, trägt die
            # Original-Frage noch (Tims Befund 26.08., zweiter Anlauf).
            sitzungen = [] if person else qa.sessions_of_question(
                store, q, q_suche, page_subject=bool(
                    bildschirm and (bildschirm.get("agenda_item") or qa.screen_decision(store, bildschirm))))
            # Eine Regelfrage nennt oft „Rat" und „Tagesordnung" — für die
            # Erkennung heißt das „die nächste Sitzung". „Kann der Rat über
            # etwas abstimmen, das nicht auf der Tagesordnung steht?" begann
            # deshalb mit dem Termin der nächsten Ratssitzung (Messung
            # 03.10.2026). Die Sitzung bleibt nur, wenn die Frage selbst eine
            # nennt („für die nächste Ratssitzung") — und auch dann wird die
            # Frage keine Sitzungsfrage: Sie fragt nach der Frist, nicht nach
            # jedem Punkt der Tagesordnung.
            if rules_sel and not qa.nennt_sitzung(q_suche, q):
                sitzungen = []
            sitzung_ids = [i for s in sitzungen for i in s.get("decision_ids") or []]
            if sitzungen and typ not in ("party", "money") and not rules_sel:
                typ = "session"
            # Nennt die Frage überhaupt einen Gegenstand? Wenn nicht, wird hier
            # ZURÜCKGEFRAGT statt geantwortet — warum, steht bei
            # `qa.RUECKFRAGE_TEXT`, und die Regel selbst bei
            # `qa.rueckfrage_noetig` (dieselbe nimmt die gründliche Recherche).
            #
            # Die Stelle ist bewusst diese: nach den drei deterministischen
            # Erkennungen, die das Modell überstimmen, und VOR der Suche —
            # danach ist nichts mehr zu holen. Retrieval, Reranker,
            # Haushalts-Bausteine und Antwort-Modell kosten zusammen ein
            # Vielfaches des einen Analyse-Calls, der das Urteil ohnehin schon
            # mitgebracht hat.
            direkte = [] if einfach else qa.direkte_vorlagen(store, q, q_suche)
            if qa.rueckfrage_noetig(analyse, einfach=einfach, person=person,
                                    ort=ort, sitzungen=sitzungen,
                                    procedure=bool(rules_sel), seite=bool(seite),
                                    vorlagen=direkte):
                yield _sse({"type": "token", "text": qa.RUECKFRAGE_TEXT})
                try:
                    vorschlaege = qa.rueckfrage_vorschlaege(store, q)
                except Exception:  # noqa: BLE001 — ein Ausweg darf nie die Rückfrage brechen
                    vorschlaege = []
                if vorschlaege:
                    yield _sse({"type": "suggestions", "questions": vorschlaege})
                conversation_id = _turn_speichern(ratslotse, user, body, q_suche,
                                                  qa.RUECKFRAGE_TEXT, [], [],
                                                  unclear=True)
                # Eigener Zähler, NICHT `ai_answer_empty`: Dort geht es um
                # Fragen, die nichts gefunden haben. Hier wurde gar nicht erst
                # gesucht — die beiden zusammenzuzählen verdürbe beide Zahlen.
                ratslotse.record_activity(user["id"], "ai_question_unclear",
                                          client_kind(request))
                # `unclear` sagt den Clients, dass hier NICHT gesucht wurde.
                # Ohne die Marke sähe die Rückfrage aus wie eine Antwort ohne
                # Treffer — und bekäme deren Angebote: „Als Thema anlegen" mit
                # „Was hast du?" als Themennamen und darunter den Vermerk
                # „Automatische Antwort aus den gefundenen Beschlüssen".
                yield _sse({"type": "done", "cited": [], "unclear": True,
                            "conversation_id": conversation_id})
                return
            # NICHT an `typ == "place"` hängen: Der Fragetyp kommt aus einem
            # Sprachmodell, „zuletzt" aus einer Regex. „Was ist in
            # Donnerschwee zuletzt beschlossen worden?" wurde am 21.09.2026 als
            # `history` eingeordnet — vertretbar, die Frage ist beides —, und
            # damit fiel sie aus dem deterministischen Weg heraus: Die freie
            # Antwort führte mit dem Stadionneubau und nannte den Ort nie.
            # Ausgenommen bleiben die Typen, für die das Datum NICHT die
            # Antwort ist: „Was wurde zuletzt für X ausgegeben?" braucht die
            # Beträge, eine Personen- oder Fraktionsfrage ihre Belege.
            latest_place = bool(
                ort and typ not in ("money", "person", "party", "session")
                and (qa.latest_intent(q_suche) or qa.latest_intent(q))
                and qa.latest_without_subject(ort, q_suche, q))
            # Überblick über einen Ort („Was plant die Stadt für die
            # Innenstadt?“): Die Frage nennt außer dem Ort kein Thema, und der
            # Reranker zog dann die Titel nach vorn, die den Ortsnamen tragen —
            # das Sofortprogramm von 2021 statt der Sanierungsgebiete von 2025/26
            # (Prod, 23.11.2026). Ausgewählt wird stattdessen nach Vorgang,
            # Wichtigkeit und Frische (qa.select_place_overview).
            overview = bool(
                ort and not latest_place and not person and not sitzungen
                and typ not in ("money", "person", "party", "session")
                and (qa.place_overview_question(q_suche, ort["name"])
                     or qa.place_overview_question(q, ort["name"])))
            shadow_plan = qa.research_plan_with_mandatory(
                analyse.get("rechercheplan") or {}, typ=typ, question=q_suche,
                person=bool(person), place=bool(ort), sessions=bool(sitzungen),
                latest_decision=latest_place, eng=eng)
            eingeordnet = trail.analysis_detail(
                terms=expanded, question=q_suche, place=ort, person=person,
                sessions=sitzungen, party=analyse.get("party") if typ == "party" else None,
                procedure=bool(rules_sel))
            if eingeordnet:
                yield _sse(trail.result("expand", eingeordnet))
            yield _sse(trail.start("search", trail.search_text(
                latest_place=latest_place, overview=overview, place=ort)))
            t0 = time.perf_counter()
            place_ids = (store.decision_ids_for_place(ort["id"], limit=120)
                         if ort else None)
            if ort and suche_ausbau:
                # Ein Ort heißt oft wie ein Thema (Heidbrook): Beschlüsse, die am
                # gleichnamigen Thema hängen, aber nicht als Ort verortet sind,
                # fielen sonst durch den Filter — „Schutzgebietsausweisung“ und
                # „Heuschreckengutachten“ zum Heidbrook (Gold 18.10.2026).
                gleichnamig = [e["id"] for e in qa.finde_entitaeten(store, ort["name"], max_n=3)
                               if qa._falte(e["name"]) == qa._falte(ort["name"])]
                if gleichnamig:
                    schon = set(place_ids or [])
                    place_ids = (place_ids or []) + [
                        i for i in store.decision_ids_for_entities(gleichnamig, je=60)
                        if i not in schon]
                # … und Beschlüsse, die einen einwortigen Ort wörtlich nennen,
                # ohne ihm zugeordnet zu sein („Schutzgebietsausweisung“ zum
                # Heidbrook). Mehrwortige Namen nicht: Die Volltextsuche
                # verknüpft Wörter mit ODER, „Alter Stadthafen“ träfe jedes „alter“.
                if len(ort["name"].split()) == 1:
                    schon = set(place_ids or [])
                    place_ids = (place_ids or []) + [
                        i for i, _s, _snip in store.search_decisions_fts(ort["name"], limit=40)
                        if i not in schon]
            # The filter is the whole place, not its newest 120 decisions:
            # ``place_ids`` stays the short list for anchors, the chronological
            # answer and the overview. As the filter it hid every older decision
            # of a large place — the Fliegerhorst holds 610, the Innenstadt
            # 1,108. "Wurde das Sanierungsgebiet am Fliegerhorst mal vergrößert?"
            # (decided in 2022) searched 120 decisions from 2025 and 2026 (loop
            # ``dez19-pipeline``, 19.12.2026: five gold cases).
            place_filter = (list(dict.fromkeys([*(place_ids or []),
                                                *store.decision_ids_for_place(ort["id"])]))
                            if ort else None)
            allowed_place_ids = set(place_filter or []) if ort else None
            # Bei einem kleinen Ort kommt ohnehin alles in die Auswahl.
            overview = overview and len(place_ids or []) >= qa.OVERVIEW_MIN_DECISIONS
            if latest_place:
                # Bei einer reinen Ortsfrage nach dem „zuletzt“ ist das Datum
                # die Antwort. Der Reranker schob in der Produktionsprobe einen
                # Beschluss von Dezember 2025 vor einen angenommenen Beschluss
                # von April 2026. Die Orts-IDs sind bereits neueste zuerst und
                # exakt belegt — hier braucht es keine Semantik.
                candidates = store.get_decisions_by_ids((place_ids or [])[:QA_TOP_K])
                mode = "chronologisch"
            elif overview and ort:
                ueberblick_ids = qa.place_overview_ids(store, place_ids or [], ort["name"])
                candidates = store.get_decisions_by_ids(ueberblick_ids[:QA_TOP_K])
                mode = "ueberblick"
                zeiten["ueberblick"] = len(ueberblick_ids)
            else:
                candidates, mode = _qa_retrieve(store, q_suche, expanded, timings=zeiten,
                                                varianten=analyse.get("variants"),
                                                place_ids=place_ids,
                                                allowed_ids=place_filter,
                                                hinweis_ids=(
                                                    (store.decision_ids_for_place(
                                                        ort_hinweis["id"], limit=40)
                                                     if ort_hinweis else [])
                                                    + (store.decision_ids_for_entities(
                                                        analyse["themen_ids"])
                                                       if analyse.get("themen_ids") else []))
                                                or None)
                if analyse.get("themen_ids"):
                    zeiten["themen_hinweis"] = analyse["themen_ids"]
                if ort_hinweis:
                    zeiten["ort_hinweis"] = ort_hinweis["id"]
            yield _sse(trail.result("search", trail.found_detail(candidates)))
            # Nachrecherche (Schalter `nachrecherche`): Ein kleines Modell sieht
            # die Titel der Treffer und nennt, wenn etwas Gefragtes fehlt, bis
            # zu drei Anfragen in Verwaltungssprache; deren Funde werden gegen
            # die Frage gerankt und einsortiert (`qa.nachrecherche_anfragen`).
            # Nicht bei Sitzungsfragen (die Sitzung ist aufgelöst, nicht
            # gesucht), nicht beim reinen „zuletzt an Ort X“ (chronologisch)
            # und nicht beim Vereinfachen (schreibt die vorige Antwort um).
            # Auch nicht, wenn das Nachschlagen folgt: Dann hält das
            # Antwort-Modell selbst die Frage gegen die Treffer, mit mehr
            # Material und mehr Werkzeugen. Beides zusammen kostete vor jeder
            # Antwort gut 2,5 s (22.12.2026).
            ausserhalb_hinweis = qa.ausserhalb_block(q, q_suche)
            nachschlagen_an = qa_agent.active(simplify=einfach, latest_place=latest_place,
                                              outside=bool(ausserhalb_hinweis))
            if (features.an("nachrecherche") and not nachschlagen_an and not latest_place
                    and typ != "session" and not einfach and mode == "semantisch"):
                yield _sse(trail.start("search", "Treffer auf Lücken prüfen"))
                t_nach = time.perf_counter()
                anfragen = qa.nachrecherche_anfragen(q_suche, candidates)
                neue: list[dict] = []
                if anfragen:
                    from council import embeddings as emb
                    ranked = emb.nachsuche(store, q_suche, anfragen,
                                           {c["id"] for c in candidates}, place_filter)
                    neue = store.get_decisions_by_ids([i for i, _ in ranked])
                    logit = dict(ranked)
                    for c in neue:
                        c["score"] = round(1.0 / (1.0 + math.exp(-(logit[c["id"]] + QA_RERANK_BIAS))), 3)
                    neue = [c for c in neue if c["score"] >= QA_MIN_SCORE]
                    candidates = qa.nachrecherche_einfuegen(candidates, neue)
                    # Stationen-Vermerk über die vereinte Liste: Eine neue
                    # Station kann eine alte überholen und umgekehrt.
                    qa.markiere_veraltete(store, candidates)
                    zeiten["nachrecherche"] = {"anfragen": anfragen, "neu": len(neue)}
                zeiten["nachrecherche_ms"] = round((time.perf_counter() - t_nach) * 1000)
                yield _sse(trail.result("search", trail.follow_up_detail(anfragen or [], len(neue))))
            partei_ids: set[int] = set()
            if typ == "party" and analyse.get("party"):
                # Anträge der gefragten Fraktion zum Thema in den Pool — die
                # semantische Suche kennt den Antragsteller-Filter nicht.
                try:
                    extra_ids = store.antrag_decision_ids(analyse["party"], expanded)
                    if allowed_place_ids is not None:
                        extra_ids = [i for i in extra_ids if i in allowed_place_ids]
                    partei_ids = set(extra_ids)
                    have = {c["id"] for c in candidates}
                    candidates += store.get_decisions_by_ids([i for i in extra_ids if i not in have])
                except Exception:  # noqa: BLE001 — Anreicherung ist best-effort
                    pass
            nur_tagesordnung = False
            if sitzung_ids:
                # Die aufgelöste Sitzung VOLLSTÄNDIG in den Kandidatenpool —
                # beim Sitzungs-Fragetyp in Tagesordnungs-Reihenfolge nach
                # vorn, denn daran hängen das Aussprache-Nachladen
                # (candidates[:8]) und der Antwort-Kontext.
                have = {c["id"] for c in candidates}
                effective_sitzung_ids = ([i for i in sitzung_ids if i in allowed_place_ids]
                                         if allowed_place_ids is not None else sitzung_ids)
                nachgeladen = store.get_decisions_by_ids(
                    [i for i in effective_sitzung_ids if i not in have])
                if typ == "session":
                    pos = {i: n for n, i in enumerate(effective_sitzung_ids)}
                    eigene = sorted(
                        [c for c in candidates if c["id"] in pos] + nachgeladen,
                        key=lambda c: pos[c["id"]])
                    candidates = eigene + [c for c in candidates if c["id"] not in pos]
                else:
                    candidates += nachgeladen
            elif typ == "session":
                # Noch kein Protokoll: Die Antwort steht in der Tagesordnung.
                # Von den ähnlichsten Beschlüssen bleiben nur frühere Stationen
                # der Vorlagen, um die es dort ging — „Was war im Schulausschuss
                # los?" begann sonst mit einem Budgetbericht von 2023 (24.12.2026).
                agenda_nrs = {(a.get("template_number") or "").strip()
                              for s in sitzungen for a in s.get("agenda") or []} - {""}
                nur_tagesordnung = bool(candidates) and any(s.get("agenda") for s in sitzungen)
                candidates = [c for c in candidates
                              if (c.get("template_number") or "").strip() in agenda_nrs]
            # Letzte harte Schranke nach allen Anreicherungen: Kein später
            # nachgeladener Partei- oder Sitzungsbeschluss darf den expliziten
            # Ortsfilter umgehen.
            if allowed_place_ids is not None:
                candidates = [c for c in candidates if c["id"] in allowed_place_ids]
            # Explizit genannte Vorlagennummern („22/0730/1“, „22/0257“) immer
            # direkt nach vorn in die Kandidaten — genau diese Vorlage hat die
            # Person verlangt.
            direkte_ids: list[int] = [i for d in direkte for i in d.get("decision_ids") or []]
            if direkte_ids:
                have = {c["id"] for c in candidates}
                nachgeladen = store.get_decisions_by_ids(
                    [i for i in dict.fromkeys(direkte_ids) if i not in have])
                by_id = {c["id"]: c for c in candidates + nachgeladen}
                vorn = []
                for did in dict.fromkeys(direkte_ids):
                    if did in by_id:
                        row = by_id[did]
                        row["score"] = max(float(row.get("score") or 0.0), 1.0)
                        vorn.append(row)
                vorn_set = {c["id"] for c in vorn}
                candidates = vorn + [c for c in candidates if c["id"] not in vorn_set]
            direkte_ohne_beschluss = [d for d in direkte if not d.get("decision_ids")]
            # Seltene Eigennamen aus Vorlagen-Volltexten (z. B. Gutachterbüros
            # wie „Schwerdhelm“, die in keinem Beschlusstitel vorkommen):
            # verknüpfte Beschlüsse und unbeschlossene Vorlagen nachziehen.
            if (not direkte and not einfach and typ != "session"
                    and not latest_place and not overview and allowed_place_ids is None):
                seltene_vorl = qa.seltene_vorlagen_fuer(store, q_suche)
                if seltene_vorl:
                    seltene_ids = [i for d in seltene_vorl for i in d.get("decision_ids") or []]
                    if seltene_ids:
                        have = {c["id"] for c in candidates}
                        nachgeladen = store.get_decisions_by_ids(
                            [i for i in dict.fromkeys(seltene_ids) if i not in have])
                        for row in nachgeladen:
                            row["score"] = max(float(row.get("score") or 0.0), 0.72)
                        candidates = nachgeladen + candidates
                    schon_nr = {d.get("template_number") for d in direkte_ohne_beschluss}
                    direkte_ohne_beschluss += [
                        d for d in seltene_vorl
                        if not d.get("decision_ids") and d.get("template_number") not in schon_nr
                    ]
                    direkte = direkte + [d for d in seltene_vorl if d.get("decision_ids")]
            # Der Gegenstand der Seite reist mit — NACH dem Ortsfilter, denn er
            # ist kein nachgeladener Fund, sondern das, was die Person
            # nachweislich vor sich hat. Ihn hier zu streichen, hieße genau den
            # Fehler zu wiederholen, für den dieser Block gebaut ist (B1).
            # The decision a start question of the empty question page was built
            # from (``council/topic_questions.py``).
            asked_decision: dict | None = None
            later_ids: list[int] = []
            if bildschirm:
                gegenstand = qa.screen_decision(store, bildschirm)
                if gegenstand:
                    have = {c["id"] for c in candidates}
                    if gegenstand["id"] not in have:
                        candidates.append(gegenstand)
                    # Zuerst — außer wenn die Frage ausdrücklich das NEUESTE
                    # will: Dort liest `qa.latest_real_decision` den ersten
                    # echten Beschluss der Liste als Antwort, und ein
                    # vorangestellter Seiten-Beschluss von 2020 wäre eine
                    # falsche Tatsachenbehauptung im Prompt.
                    # Anders bei einer Frage, die aus dem Beschluss gebildet
                    # ist: Da IST er der jüngste, die Zeile nennt sein Datum.
                    if qa.question_from_decision(bildschirm):
                        asked_decision = gegenstand
                    if asked_decision or not (qa.latest_intent(q_suche) or qa.latest_intent(q)):
                        candidates = qa.mit_gegenstand_zuerst(candidates, gegenstand)
                    # Der Titel gehört in den Prompt-Block: „das" und „dieser
                    # Beschluss" sollen ihn meinen, nicht den ähnlichsten Fund.
                    bildschirm["decision_id"] = gegenstand["id"]
                    bildschirm["decision_title"] = gegenstand.get("title") or ""
                    bildschirm["decision_when"] = ", ".join(
                        str(gegenstand[k]) for k in ("committee", "session_date") if gegenstand.get(k))
                    bildschirm["decision_outcome"] = gegenstand.get("outcome") or ""
                    bildschirm["decision_amended"] = qa.amended_state(store, gegenstand)
                elif not allowed_place_ids:
                    # Sitzungsseite: die ganze Tagesordnung sicher in den Pool,
                    # aber ohne Vorrang (qa.screen_session_ids sagt, warum).
                    have = {c["id"] for c in candidates}
                    candidates += store.get_decisions_by_ids(
                        [i for i in qa.screen_session_ids(store, bildschirm)
                         if i not in have])
                # What later sessions made of the same template: the council may
                # have decided otherwise, or changed the figures.
                if subject := bildschirm.get("agenda_item") or gegenstand:
                    try:
                        stations = item_stations.later(
                            store, subject.get("template_number"), subject["ksinr"],
                            reports=features.an("sitzungsbericht"))
                        bildschirm["later_stations"] = qa.later_stations_block(store, subject, stations)
                        later_ids = [s["decision_id"] for s in stations if s["decision_id"]]
                        have = {c["id"] for c in candidates}
                        candidates += store.get_decisions_by_ids([i for i in later_ids if i not in have])
                    except Exception:  # noqa: BLE001 — an extra, never a blocker
                        _log.exception("Spätere Stationen fehlgeschlagen für %s", subject.get("ksinr"))
            # The documents of the item the person has in front of them: the
            # first sources of the answer (council/item_documents.py). Not for
            # a start question of the empty question page — nobody sees them
            # there. When simplifying they only keep their markers readable.
            own_documents: list[dict] = []
            own_sources: list[dict] = []
            if bildschirm and not asked_decision and (bildschirm.get("agenda_item") or gegenstand):
                yield _sse(trail.start("search", "Unterlagen dieses Punkts lesen"))
                try:
                    item = bildschirm.get("agenda_item") or gegenstand or {}
                    if bildschirm.get("agenda_item"):
                        own_documents = item_documents.for_item(
                            store, item["ksinr"], item["item_number"], q_suche, expanded, q)
                    elif gegenstand:
                        own_documents = item_documents.of_decision(store, gegenstand, q_suche, expanded, q)
                    own_sources = item_documents.as_sources(
                        own_documents, item.get("template_number"), item.get("title"))
                    if not einfach:
                        bildschirm["own_documents"] = own_documents
                except Exception:  # noqa: BLE001 — an extra, never a blocker
                    _log.exception("Unterlagen des Punkts nicht geladen")
                yield _sse(trail.result("search", trail.count(len(own_documents), "Unterlage", "Unterlagen")))
            # Steht im Archiv eine NEUERE Geschäftsordnung als die gespeicherte
            # (der neue Rat beschließt seine in der ersten Sitzung), kommt der
            # Beschluss nach vorn — die Antwort sagt dann, dass der Wortlaut
            # überholt sein kann, und zitiert ihn. Nicht unter einem
            # Ortsfilter: Eine Geschäftsordnung hat keinen Ort.
            rules_newer: list[dict] = []
            if rules_sel:
                rules_newer = rules_of_procedure.newer_adoptions(store)
                if rules_newer and allowed_place_ids is None:
                    have = {c["id"] for c in candidates}
                    if rules_newer[0]["id"] not in have:
                        candidates = store.get_decisions_by_ids([rules_newer[0]["id"]]) + candidates
            # Beim Vereinfachen zählen die Belege der VORIGEN Antwort: Ihre ids
            # müssen im Kandidatenset stehen, sonst streicht resolve_citations
            # genau die Fußnoten weg, die die einfache Fassung übernehmen soll —
            # die Antwort verlöre beim Vereinfachen ihre Quellen.
            vorher_ids: list[int] = []
            if einfach and body.previous_answer.strip():
                try:
                    zitiert = qa.zitierte_ids(body.previous_answer)
                    have = {c["id"] for c in candidates}
                    fehlend = [i for i in zitiert if i not in have]
                    if fehlend:
                        candidates += store.get_decisions_by_ids(fehlend)
                        have = {c["id"] for c in candidates}
                    vorher_ids = [i for i in zitiert if i in have]
                except Exception:  # noqa: BLE001 — Nachladen ist Zusatz, nie Blocker
                    vorher_ids = []
            anlagen_rows: list[dict] = []
            # Vorlagenauszüge gab es schon vor dem Planer und bleiben bei
            # Providerfehlern als sicherer Fallback erhalten. Die deutlich
            # teurere Anlagenmatrix ist neu und läuft ohne validen Plan nicht.
            documents_enabled = qa.research_channel_enabled(shadow_plan, "documents")
            anlagen_enabled = qa.research_channel_enabled(
                shadow_plan, "documents", fallback=False)
            if anlagen_enabled and not einfach:
                yield _sse(trail.start("search", "Anlagen durchsuchen"))
                try:
                    # Fachliche Details stecken oft nicht im Beschluss, sondern
                    # in Gutachten, Konzepten und Stellungnahmen. Die schnelle
                    # Frage nutzt dafür jetzt denselben semantischen Kanal wie
                    # die gründliche Recherche — aber nur bei dokumentiertem
                    # Bedarf im validierten Rechercheplan.
                    from council import embeddings as emb
                    hits_a = emb.search_anlagen(store, q_suche, expanded, top_k=4)
                    anlagen_rows = store.anlagen_by_ids([did for did, _, _ in hits_a])
                    fundstellen = {did: fs for did, _, fs in hits_a}
                    eigene = {d["document_id"] for d in own_documents}
                    anlagen_rows = [a for a in anlagen_rows if a["document_id"] not in eigene]
                    for i, a in enumerate(anlagen_rows):
                        a["citation"] = fundstellen.get(a["document_id"], "")
                        a["nr"] = len(own_documents) + i + 1

                    # Ein Anlagenfund bekommt seinen entscheidungsbezogenen
                    # Quellenanker dazu. Bei explizitem Ortsfilter darf auch
                    # dieser Nachladeweg den belegten Ort nicht umgehen.
                    by_vorlage = store.decision_ids_for_vorlagen(
                        [a.get("template_number") for a in anlagen_rows])
                    if allowed_place_ids is not None:
                        erlaubte_nrn = {nr for nr, ids in by_vorlage.items()
                                       if any(i in allowed_place_ids for i in ids)}
                        anlagen_rows = [a for a in anlagen_rows
                                        if a.get("template_number") in erlaubte_nrn]
                    related_ids: list[int] = []
                    for a in anlagen_rows:
                        ids = by_vorlage.get(a.get("template_number") or "", [])
                        if allowed_place_ids is not None:
                            ids = [i for i in ids if i in allowed_place_ids]
                        related_ids.extend(ids[:2])
                    have = {c["id"] for c in candidates}
                    candidates += store.get_decisions_by_ids(
                        [i for i in dict.fromkeys(related_ids) if i not in have])
                except Exception:  # noqa: BLE001 — Dokumente sind Zusatz, nie Blocker
                    anlagen_rows = []
                yield _sse(trail.result("search", trail.count(
                    len(anlagen_rows), "Anlage", "Anlagen")))
            presse_rows: list[dict] = []
            press_enabled = qa.research_channel_enabled(shadow_plan, "press")
            if press_enabled:
                yield _sse(trail.start("search", "Pressemitteilungen der Stadt durchsuchen"))
                try:
                    # Eigener Kanal neben den Beschlüssen: „Aktuelles von der
                    # Stadt" (Pressemitteilungen) — nur wenn der validierte
                    # Rechercheplan einen offiziellen aktuellen Stand braucht.
                    from council import embeddings as emb
                    hits_p = emb.search_presse(
                        store, q_suche, expanded,
                        top_k=(qa.ASK_PRESSE_TOP_STAND if qa.stand_or_recency(q_suche)
                               else qa.ASK_PRESSE_TOP),
                        kandidaten=qa.ASK_PRESSE_KANDIDATEN,
                        titel_ids=qa.press_title_ids(store, q_suche))
                    presse_rows = store.presse_by_ids([pid for pid, _ in hits_p])
                except Exception:  # noqa: BLE001 — Presse ist Zusatz, nie Blocker
                    pass
                yield _sse(trail.result("search", trail.count(
                    len(presse_rows), "Pressemitteilung", "Pressemitteilungen")))
            # Eine Meldung, deren Titel die Sache der Frage nennt, gehört immer
            # dazu, mit ihrem Text und unabhängig vom Rechercheplan: Beim
            # Gelben Sack ließ der Plan die Presse aus, und die Antwort begann
            # mit „keine aktuelle Änderung gefunden“ (22.12.2026).
            press_named: list[dict] = []
            if not einfach:
                try:
                    press_named = qa.press_naming(store, q_suche)
                except Exception:  # noqa: BLE001 — Presse ist Zusatz, nie Blocker
                    _log.warning("press_naming failed", exc_info=True)
                named_ids = {p["id"] for p in press_named}
                presse_rows = press_named + [p for p in presse_rows if p["id"] not in named_ids]
            # „Wie machen das andere Städte?" — nur wenn der Plan danach fragt.
            # Hinter dem Schalter `andere-staedte`, wie der Block auf der
            # Beschluss-Seite: Ohne aufgebauten Städte-Speicher gibt es hier
            # nichts, und eine leere Liste ist besser als ein Fehler.
            staedte_rows: list[dict] = []
            if (qa.research_channel_enabled(shadow_plan, "other_cities",
                                            fallback=False)
                    and features.an("andere-staedte")):
                yield _sse(trail.start("search", "Andere Städte durchsuchen"))
                try:
                    staedte_rows = cities.search_ideas(
                        q_suche, EMBED_MODEL_FUER_SUCHE, limit=6)
                except Exception:  # noqa: BLE001 — Zusatz, nie Blocker
                    staedte_rows = []
                yield _sse(trail.result("search", trail.count(
                    len(staedte_rows), "Fund", "Funde")))

            debatten_rows: list[dict] = []
            newest_speech_ids: set[int] = set()
            # Kommende oder protokolllose Sitzung: Es KANN noch keine Debatte
            # dieser Sitzung geben — die Ähnlichkeitssuche fände nur Beiträge
            # aus ALTEN Sitzungen, und die stünden als „Aus den Ratsdebatten"
            # irreführend neben der Zukunfts-Antwort; am Debatten-Gate hinge
            # obendrein der Parteien-Baustein (Tims Befund 26.08.). Fragen zur
            # „letzten Sitzung" behalten ihre Debatten: Dort ist die Sitzung
            # MIT Beschlüssen mit aufgelöst (sitzung_ids gefüllt).
            # Erster kontrolliert aktivierter Rechercheplan-Kanal: Debatten
            # nur suchen, wenn der validierte und konsistent vervollständigte
            # Plan sie braucht. 24 klare Produktionsfragen trennten damit
            # argumentativ/personenbezogen von Fakten/Terminen 24/24 korrekt.
            # Bei einem ungültigen Plan gilt als sicherer Fallback weiterhin
            # das alte Verhalten. Enge neueste Ortsfragen bleiben unabhängig
            # davon deterministisch ohne Debatten.
            debates_enabled = qa.research_channel_enabled(shadow_plan, "debates")
            debatten_gesucht = bool(not latest_place and debates_enabled
                                    and (typ != "session" or sitzung_ids))
            if debatten_gesucht:
                yield _sse(trail.start("search", (
                    f"Wortbeiträge von {person['name']} lesen" if person and person.get("name")
                    else "Wortbeiträge aus den Protokollen lesen")))
                try:
                    # Task 16: Wortbeiträge aus den Protokollen (Reden, Anfragen,
                    # Einwohnerfragen, Zusagen) — die Substanz, die nicht in den
                    # Beschlusstexten steht. Strenge Schwelle, oft leer. Beim
                    # Personen-Fragetyp stattdessen die Beiträge DIESER Person.
                    from council import embeddings as emb
                    if person and ort:
                        # Personen-Suche und Ortsfilter müssen über denselben
                        # Beschlussanker laufen. Die freie Personen-Suche trägt
                        # kein ``zu_beschluss``-Feld und wurde vom Orts-Guard
                        # deshalb bisher vollständig entfernt — selbst wenn es
                        # belegte Beiträge gab (Produktionsprobe Ellberg).
                        # Nicht nur die semantisch gerankten Beschlüsse prüfen:
                        # Der Personenname steht typischerweise ausschließlich
                        # im Protokoll, nicht im Beschlusstitel. Deshalb dienen
                        # ALLE Ortsbeschlüsse (gedeckelt durch ``place_ids``)
                        # als Anker; tatsächlich verknüpfte Beschlüsse werden
                        # anschließend in den sichtbaren Quellen nachgeladen.
                        orts_candidates = store.get_decisions_by_ids(place_ids or [])
                        debatten_rows = store.wortbeitraege_zu_beschluessen(
                            orts_candidates, max_gesamt=10, max_je_top=4,
                            speaker=person["nachname"], person=person["name"])
                        linked_ids = list(dict.fromkeys(
                            row["zu_beschluss"] for row in debatten_rows))
                        have = {c["id"] for c in candidates}
                        linked_by_id = {c["id"]: c for c in orts_candidates}
                        linked = [linked_by_id[i] for i in linked_ids
                                  if i not in have and i in linked_by_id]
                        if linked:
                            candidates = linked + candidates
                    elif person:
                        debatten_rows = emb.search_wortbeitraege_von_person(
                            store, q_suche, person["nachname"],
                            top_k=qa.PERSON_SPEECHES_TOP, name=person["name"])
                    else:
                        hits_w = emb.search_wortbeitraege(
                            store, q_suche, expanded, top_k=qa.ASK_WORTBEITRAG_TOP,
                            kandidaten=qa.ASK_WORTBEITRAG_KANDIDATEN,
                            pair_max=qa.ASK_WORTBEITRAG_PAIR_MAX,
                            text_ids=qa.speech_text_ids(store, q_suche),
                            neueste_zuerst=qa.stand_or_recency(q_suche),
                            alt_vor=qa.alte_reden_grenze(q_suche))
                        debatten_rows = store.wortbeitraege_by_ids([wid for wid, _ in hits_w])
                        # Fragt die Frage nach DEN Fraktionen, kommen die Reden
                        # je Fraktion dazu — dieselbe Auswahl wie im Baustein
                        # „Das sagen die Parteien“, nur VOR der Antwort
                        # (`qa.fraktionsfrage`). Vorn, damit sie nicht hinter
                        # dem Wortfeld der Frage verschwinden.
                        if qa.fraktionsfrage(analyse):
                            hits_f = emb.search_wortbeitraege_je_fraktion(store, q_suche, expanded)
                            schon = {d["id"] for d in debatten_rows}
                            debatten_rows = [r for r in store.wortbeitraege_by_ids(
                                [wid for wid, _ in hits_f]) if r["id"] not in schon] + debatten_rows
                        # … plus die Aussprache ZU den gefundenen Beschlüssen:
                        # Fachsprache (Vinylchlorid, Messpunkte) liegt außerhalb
                        # des Frage-Wortfelds und fällt durch die Ähnlichkeits-
                        # suche — Zugehörigkeit trägt hier weiter (Befund 10.08.).
                        have = {d["id"] for d in debatten_rows}
                        # Mit der Kontext-Diät mehr Aussprache zur Sache: Bis
                        # 10/2026 kamen zu den acht besten Beschlüssen höchstens
                        # SECHS zugehörige Beiträge, der Baustein unter der
                        # Antwort nimmt sechzig. Im Gold-Set fehlten vor allem
                        # Wortbeiträge (87 von 184 fehlenden Belegen, 17.10.2026).
                        # Die Diät stellt sie nach vorn und deckelt den Prompt.
                        anker_max = (qa.ANKER_AUSSPRACHE_MAX if features.an("kontext-diaet")
                                     else 6)
                        debatten_rows += [w for w in store.wortbeitraege_zu_beschluessen(
                            candidates[:qa.DEBATTE_ANKER_KOPF], max_gesamt=anker_max)
                            if w["id"] not in have]
                        # … und zu weiter hinten gerankten Beschlüssen, die die
                        # Frage im Titel tragen (qa.title_match_decisions).
                        extra = qa.title_match_decisions(store, q_suche, candidates)
                        if extra:
                            have = {d["id"] for d in debatten_rows}
                            debatten_rows += [w for w in store.wortbeitraege_zu_beschluessen(
                                extra, max_gesamt=qa.DEBATTE_TITEL_EXTRA * 2)
                                if w["id"] not in have]
                    # Zusagen der Verwaltung als EIGENER Kanal: Im allgemeinen
                    # Debatten-Ranking gingen sie unter (1 von 19 Belegen; selbst
                    # auf „Was hat die Verwaltung zugesagt?" kam keine), weil sie
                    # kurz und nüchtern formuliert sind. Dabei sind sie der
                    # besondere Stoff — eine Selbstverpflichtung mit Datum.
                    if not person:
                        try:
                            hits_z = emb.search_zusagen(store, q_suche, expanded)
                            schon = {r["id"] for r in debatten_rows}
                            debatten_rows += [r for r in store.wortbeitraege_by_ids(
                                [wid for wid, _ in hits_z]) if r["id"] not in schon]
                        except Exception:  # noqa: BLE001 — Zusatz, nie Blocker
                            pass
                    # FDP/Volt-Beiträge in die Einzel-Partei auflösen (Stammdaten).
                    qa.parteien_aufloesen(store, debatten_rows)
                except Exception:  # noqa: BLE001 — Debatten sind Zusatz, nie Blocker
                    pass
            if ort and debatten_rows:
                # Wortbeiträge besitzen selbst noch keinen belastbaren
                # Ortskatalog. Bei einer Ortsfrage zeigen wir deshalb nur die,
                # die deterministisch an einen gefilterten Beschluss gekoppelt
                # sind — ODER die den Ort selbst nennen. Freie semantische
                # Treffer könnten sonst aus einem ganz anderen Stadtgebiet
                # stammen; ein Beitrag, der „Schlossplatz“ sagt, tut das nicht.
                # Ohne die zweite Hälfte fiel die Begründung der Verwaltung zum
                # Schlossplatz-Spielplatz (16.04.2026, TOP Spielleitplanung —
                # ein stadtweiter Beschluss ohne Ort) aus jeder Antwort.
                candidate_ids = {c["id"] for c in candidates}
                debatten_rows = [d for d in debatten_rows
                                  if d.get("zu_beschluss") in candidate_ids
                                  or qa.nennt_ort(d, ort, store)]
            if debatten_gesucht:
                yield _sse(trail.result("search", trail.count(
                    len(debatten_rows), "Wortbeitrag", "Wortbeiträge")))
            # Plan „Akte“, Phase 3 (Schalter `akten-suche`): Die besten Treffer
            # bestimmen die Akte des Vorgangs, und aus ihr kommt zusätzlich,
            # was ähnlich klingende Suche nicht findet — die neuesten
            # Beschlüsse, die passenden Wortbeiträge samt jüngster Aussagen der
            # Verwaltung, die neuesten Pressemitteilungen (council/akte_suche.py).
            # Die Akten-Beschlüsse halten den Ortsfilter ein wie alles andere.
            # Nicht bei Sitzungsfragen und nicht, wenn die Frage eine
            # Ratsperson nennt: Die fragen nach einer Sitzung bzw. nach den
            # Beiträgen EINER Person, nicht nach einem Vorgang. Bei „Was hat
            # Paul Behrens (SPD) zum Baumschutz gesagt?“ erzählte die Antwort
            # mit Akte den Vorgang statt seiner Beiträge: Abdeckung 0,53 in
            # 1 von 5 Läufen, ohne Akte in 4 von 6 (Rest 0,12–0,29; Gold-Lauf
            # lokal, 02.10.2026). Bewusst `person`, nicht der Fragetyp: Die
            # Partei in Klammern macht daraus `party`.
            akte_beschluesse: list[dict] = []
            akte: dict | None = None
            # Und nicht bei einer Verfahrensfrage: Die Geschäftsordnung ist
            # kein Vorgang, und die Akte baute sich aus den Treffern davor —
            # bei „Wie lange darf man reden?" aus irgendeinem
            # „Geschäftsordnungsantrag auf Vertagung".
            # Und nicht beim Ortsüberblick oder einer breiten Plural-/Übersichtsfrage
            # („Welche Bauprojekte sind demnächst geplant?"): Die Akte vertieft
            # EINEN Vorgang, der Überblick braucht die Breite über viele. Mit
            # expliziter Vorlagennummer (`direkte`) bleibt die Akte an; geprüft
            # an `q_suche`, damit aufgelöste Anschlussfragen ihren Anker behalten.
            sammlung = not direkte and akte_suche.sammlungsfrage(q_suche)
            if (features.an("akten-suche") and not einfach and typ != "session" and not person
                    and not rules_sel and not overview and not sammlung
                    and (candidates or active_dossier)):
                yield _sse(trail.start("search", "Den Vorgang zusammenstellen"))
                try:
                    # The keyword only travels when a topic page pinned its
                    # dossier — every other question calls exactly as before.
                    akte = akte_suche.material(
                        store, q_suche, candidates,
                        **({"dossier_key": active_dossier} if active_dossier else {}),
                    )
                    if akte.get("curated"):
                        # Vorab geladene Suchkanäle (v. a. `press_title_ids`:
                        # Stadionsingen, DFB-Pokal Marschwegstadion) gegen die
                        # harten Ausschlüsse der aktiven Themenakte bereinigen.
                        from council import themenakten as _themenakten

                        d_key = str((akte.get("akte") or {}).get("curated_dossier") or "")
                        presse_rows, candidates, debatten_rows = _themenakten.filter_foreign_context(
                            d_key, q_suche,
                            press=presse_rows,
                            decisions=candidates,
                            speeches=debatten_rows,
                            keep_decision_ids=set(akte.get("all_decision_ids") or ()),
                            keep_press_ids={int(p["id"]) for p in akte["press"]},
                            keep_speech_ids={int(w["id"]) for w in akte["speeches"]},
                        )
                    have = {c["id"] for c in candidates}
                    # OHNE Ortsfilter: Die Akte hängt an einem Einstieg, der
                    # ihn schon bestanden hat. Ein zweites Mal gefiltert, warf
                    # er bei „Bahnübergang Am Stadtrand in Ofenerdiek“ genau
                    # die jüngsten Stationen weg — Interimslösungen, Rat vom
                    # 29.06., Sicherheitsaudit —, weil sie nicht als Ofenerdiek
                    # verortet sind (Gold-Lauf 03.10.2026: +5 Belege).
                    akte_beschluesse = [
                        d for d in akte["decisions"] if d["id"] not in have
                    ][:akte_suche.BESCHLUESSE]
                    candidates += akte_beschluesse
                    schon = {d["id"] for d in debatten_rows}
                    neu = [w for w in akte["speeches"] if w["id"] not in schon]
                    qa.parteien_aufloesen(store, neu)
                    debatten_rows += neu
                    kurat_auszug = {
                        p["id"]: p["auszug_kuratiert"]
                        for p in akte["press"] if p.get("auszug_kuratiert")
                    }
                    if kurat_auszug:
                        for p in presse_rows:
                            if p["id"] in kurat_auszug:
                                p["auszug_kuratiert"] = kurat_auszug[p["id"]]
                    schon = {p["id"] for p in presse_rows}
                    presse_rows += [p for p in akte["press"] if p["id"] not in schon]
                    zeiten["akte"] = akte["akte"]
                    yield _sse(trail.result("search", trail.dossier_detail(
                        len(akte_beschluesse), len(neu))))
                except Exception:  # noqa: BLE001 — die Akte ist Zusatz, nie Blocker
                    _log.exception("Akte nicht geladen")
            # Aussprache zu den Beschlüssen im Prompt, die JÜNGER sind als die
            # ersten acht (qa.newest_beyond_head). Erst hier, nach der Akte: Der
            # jüngste Stand kommt oft über sie herein. Ihre Beiträge hält die
            # Diät fest wie die der Akte.
            #
            # Und die ZUSAGEN der Verwaltung zu den ersten acht und den jüngsten
            # — auch wenn der Rechercheplan die Debatten abschaltet. Er tut das
            # bei Termin- und Faktenfragen, und genau deren Antwort steht oft in
            # einer Protokollnotiz: „Wann kommen öffentliche Trinkwasserspender?“
            # — „Klärung 2027 mit Abschluss des KLAK“ (16.04.2026). Der Bericht
            # stand auf Rang 7, seine Zusage trotzdem nie im Prompt (Gold dev
            # 09.11.2026, nach #1803). Eine Zusage ist keine Debatte, sondern
            # eine datierte Tatsache der Verwaltung.
            if not latest_place and typ != "session" and not person:
                head = candidates[:QA_ANSWER_N]
                in_head = {c["id"] for c in head}
                pool = head + [d for d in akte_beschluesse if d["id"] not in in_head]
                newest = qa.newest_beyond_head(pool, limit=len(pool))
                try:
                    have = {d["id"] for d in debatten_rows}
                    if debates_enabled:
                        extra_rows = [w for w in store.wortbeitraege_zu_beschluessen(
                            newest, max_gesamt=qa.DEBATTE_NEUESTE_MAX,
                            max_je_top=qa.DEBATTE_NEUESTE_JE_TOP)
                            if w["id"] not in have] if newest else []
                    else:
                        extra_rows = [w for w in store.wortbeitraege_zu_beschluessen(
                            candidates[:qa.DEBATTE_ANKER_KOPF] + newest,
                            max_gesamt=qa.ZUSAGEN_POOL, max_je_top=qa.ZUSAGEN_POOL)
                            if w["id"] not in have and w.get("kind") == "pledge"
                        ][:qa.ZUSAGEN_MAX]
                    if extra_rows:
                        qa.parteien_aufloesen(store, extra_rows)
                        debatten_rows += extra_rows
                        newest_speech_ids = {w["id"] for w in extra_rows}
                        zeiten["aussprache_neueste" if debates_enabled
                               else "zusagen_ohne_debatten"] = len(extra_rows)
                except Exception:  # noqa: BLE001 — Zusatz, nie Blocker
                    _log.exception("Aussprache der jüngsten Beschlüsse nicht geladen")
            # Alte Reden (vor acht Jahren) bei Fragen ohne Rückblick nach hinten
            # und gedeckelt — über alle Kanäle (qa.alte_reden_hinten). Wenn eine
            # kuratierte Themenakte ausdrücklich das Teilthema „vorgeschichte“
            # gewählt hat, bleiben ihre ausgewählten historischen Reden erhalten.
            if not (akte and akte.get("curated")
                    and "vorgeschichte" in ((akte.get("akte") or {}).get("subtopics") or ())):
                debatten_rows = qa.alte_reden_hinten(debatten_rows, qa.alte_reden_grenze(q_suche))
            # Beleg nachlesbar machen: jeder Beitrag bekommt die PDF-URL
            # seines Protokolls (Tims Wunsch 18.08.).
            qa.protokolle_verlinken(store, debatten_rows)
            # 5a/I-10: Orts-Pins für die Mini-Karte — deterministisch aus den
            # geocodierten Entitäten, nie vom Sprachmodell.
            try:
                orte = store.orte_fuer_decisions([c["id"] for c in candidates])
                for c in candidates:
                    c.update(orte.get(c["id"], {}))
            except Exception:  # noqa: BLE001 — Karte ist Zusatz, nie Blocker
                pass
            if ort:
                try:
                    matches = store.location_matches_for_decisions(
                        [c["id"] for c in candidates], district=ort["id"])
                    for c in candidates:
                        exact = matches.get(c["id"], [])
                        c["location_matches"] = exact
                        # Die Mini-Karte soll bei Mehrfach-Orten den tatsächlich
                        # gefragten Ort zeigen, nicht irgendeinen anderen Pin.
                        pin = next((m for m in exact
                                    if m.get("lat") is not None and m.get("lon") is not None), None)
                        if pin:
                            c.update({"ort_name": pin["name"], "lat": pin["lat"], "lon": pin["lon"]})
                except Exception:  # noqa: BLE001 — Nachweis ist Zusatz, nie Blocker
                    pass
            # „Wie es weitergeht" (Paket 1): künftige Beratungsstationen der
            # gefundenen Vorlagen. Bisher gab es den Blick nach vorn NUR in der
            # Gründlichen Recherche — dabei sind Sachstands-Fragen („Wie ist
            # der aktuelle Stand zum Stadion?") der häufigste Fragetyp
            # überhaupt, und die Termine stehen längst gepflegt in der DB.
            planungen: list[dict] = []
            future_enabled = qa.research_channel_enabled(shadow_plan, "future_agenda")
            if future_enabled:
                try:
                    planungen = store.geplante_beratungen_fuer(
                        [c.get("kvonr") for c in candidates[:20]])
                    # Zweiter Weg, weil der erste systematisch leer läuft: Auf
                    # der Tagesordnung stehen noch NICHT entschiedene Vorlagen.
                    gesehen = {p["kvonr"] for p in planungen}
                    planungen += [p for p in store.kommende_beratungen(expanded.split())
                                  if p["kvonr"] not in gesehen]
                except Exception:  # noqa: BLE001 — Ausblick ist Zusatz, nie Blocker
                    pass
            # Aktuelle Vorlagen aus laufenden/kommenden Sitzungen (Zwischenzone
            # zwischen Tagesordnung und Protokoll — Termine, Wirtschaftspläne,
            # Haushaltsentwürfe, Ausschuss-Berichte ohne Beschluss).
            aktuelle_vorlagen: list[dict] = []
            if not einfach:
                try:
                    aktuelle_vorlagen = qa.finde_aktuelle_vorlagen(
                        store, q, expanded, sitzungen=sitzungen, direkte=direkte)
                    if not aktuelle_vorlagen and q_suche != q:
                        aktuelle_vorlagen = qa.finde_aktuelle_vorlagen(
                            store, q_suche, expanded, sitzungen=sitzungen, direkte=direkte)
                except Exception:  # noqa: BLE001 — Zwischenzone ist Zusatz, nie Blocker
                    aktuelle_vorlagen = []
                if akte and akte.get("curated"):
                    # Offene, noch unprotokollierte Vorlagen der kuratierten
                    # Themenakte (mit fragebezogenem Auszug) ergänzen oder
                    # entschlacken gekürzte Anfangs-Auszüge in `aktuelle_vorlagen`.
                    by_nr = {
                        str(v.get("template_number") or "").strip(): v
                        for v in aktuelle_vorlagen if v.get("template_number")
                    }
                    for st in akte.get("announced") or []:
                        nr = str(st.get("template_number") or "").strip()
                        auszug = st.get("excerpt") or ""
                        if not nr or not auszug:
                            continue
                        if nr in by_nr:
                            existing = str(by_nr[nr].get("excerpt") or "")
                            if len(auszug) > len(existing):
                                by_nr[nr]["excerpt"] = auszug
                        else:
                            eintrag = {
                                "kvonr": st.get("kvonr"),
                                "template_number": nr,
                                "title": st.get("title") or "",
                                "session_date": st.get("date") or "",
                                "committee": st.get("committee") or "",
                                "item_number": None,
                                "excerpt": auszug,
                                "anchored": False,
                                "kuerzel": "",
                            }
                            aktuelle_vorlagen.append(eintrag)
                            by_nr[nr] = eintrag
            # Zukunftsfrage ohne Zukunft: Fragt jemand, was NOCH KOMMT, und
            # liefern beide Ausblick-Wege nichts, füllt das Modell die Lücke
            # sonst mit alten Beschlüssen im Futur — am 21.09.2026 mit einem
            # Bebauungsplan von 2018 („ist geplant"). Deterministisch am
            # Fragewortlaut, nicht am Bedarf des Analysemodells.
            # Not when the question carries a coming agenda item: that item IS
            # the coming consultation. An item without a template number shows
            # up in neither list, and the answer then said "keine kommende
            # Beratung" about the very item it was asked for (21.12.2026).
            pinned_item = (bildschirm or {}).get("agenda_item") or {}
            zukunft_leer = (qa.zukunftsfrage(q_suche)
                            and not planungen and not aktuelle_vorlagen
                            and (pinned_item.get("session_date") or "") < date.today().isoformat())
            # A question about a time before the archive (02/2012 while the
            # sessions start in 2018) gets said so, not just "nothing found".
            try:
                archive_start = store.archive_start()
            except Exception:  # noqa: BLE001 — a hint, never a blocker
                archive_start = None
            archive_years = qa.years_before_archive(q_suche, archive_start)
            # Hintergrund zu den genannten Objekten („Was ist die GSG?").
            steckbriefe = qa.steckbriefe_mit_ort(
                qa.steckbriefe_fuer(store, q_suche), ort)
            # Wie tragfähig ist der Fund? Deterministisch aus den Scores —
            # außer im chronologischen Modus und im Ortsüberblick: Dort gibt es
            # keine Rerank-Scores, der Ortsbezug ist trotzdem belegt.
            lage = qa.beleglage(candidates, deterministic=latest_place or overview)
            # Und wie ALT ist er? Der Antwort-Prompt kennt das heutige Datum
            # nicht; ohne Bezugspunkt liest ein Modell „Satzungsbeschluss
            # Oktober 2018" als Gegenwart (gemessen 21.09.2026, echte
            # Nutzerfrage nach Neu-Donnerschwee).
            stand = qa.aktenstand(store, candidates)
            if anlagen_rows and not candidates:
                # Ein konkreter Gutachten-/Anlagenfund ist ein direkter Beleg,
                # auch wenn keine verknüpfte Beschlussstation vorhanden ist.
                lage = "solide"
            if person and ort and debatten_rows:
                # Sitzung + TOP + Sprecher + kuratierter Ortsbezug sind harte
                # Beziehungen, keine Ähnlichkeitsschätzung.
                lage = "solide"
            if typ == "session" and sitzungen:
                # Die Sitzung ist deterministisch aufgelöst, kein Ähnlichkeits-
                # Raten — die Dünn-Regel hätte hier nichts zu bremsen. Gilt
                # auch OHNE Beschlüsse (kommender Termin, Protokoll-Verzug):
                # Da antwortet der Sitzungskalender, und der „mit Vorsicht"-
                # Hinweis stünde falsch neben der Tagesordnungs-Karte.
                lage = "solide"
            if spiel_block:
                # Die Tabelle der Stadt ist ein direkter Beleg — Beschlüsse
                # kennen weder Größe noch Punktzahl eines Spielplatzes.
                lage = "solide"
            if election_block:
                # Das Wahlergebnis ist ein direkter Beleg wie die
                # Geschäftsordnung darunter — Beschlüsse kennen es noch nicht.
                lage = "solide"
            if rules_sel:
                # Die Geschäftsordnung ist ein direkter Beleg (wie ein
                # Anlagenfund oben). Der Hinweis „dünne Beleglage" und seine
                # Prompt-Regel stünden sonst neben einer Antwort, die aus dem
                # Wortlaut kommt — „Wie lange darf man reden?" hat nie gute
                # Beschluss-Treffer.
                lage = "solide"
            if active_dossier and akte and akte.get("curated"):
                # Pinned topic-page dossier is a direct curated source.
                lage = "solide"
            if own_documents:
                # The template and the motion of the item itself.
                lage = "solide"
            if direkte or any(v.get("anchored") for v in aktuelle_vorlagen):
                # Direkt per Vorlagennummer aufgelöste Vorlagen und aktuelle
                # Vorlagen der genannten Sitzung oder des genannten Gremiums sind
                # unmittelbare Primärbelege. Ein bloßer Titeltreffer ist es nicht:
                # Er setzte bis 12/2026 bei fast jeder zweiten Frage „solide“.
                lage = "solide"
            if any(p.get("reading") for p in presse_rows):
                # Die Mitteilung der Stadt zu genau dieser Sache ist ein
                # direkter Beleg, auch wenn kein Beschluss dazu passt.
                lage = "solide"
            zeiten["retrieve_ms"] = round((time.perf_counter() - t0) * 1000)
            # Haushalts-Kontext: welche der zehn Geld-Quellen diese Frage
            # beantworten, entscheidet `qa.geld_facetten` deterministisch am
            # FRAGE-WORTLAUT — nicht am LLM-Fragetyp. Der Grund steht im
            # Abschnittskopf von council/qa.py: Fragen wie „Was hat das
            # Rechnungsprüfungsamt beanstandet?" oder „Muss die Stadt das
            # Theater betreiben?" sind mit gutem Grund `thema` und bekämen an
            # einem Typ-Gate nie ihre Daten. `typ` bleibt als Auffangnetz drin
            # (siehe geld_facetten) — der bisherige Weg „typ=geld → Plan-Zahlen"
            # ist damit unverändert erhalten.
            #
            # Gesucht wird mit `q_suche` (der eigenständigen Fassung), nicht mit
            # `expanded`: Die Expansion ist ausdrücklich angewiesen, eine
            # Sachstands-Frage zusätzlich als Finanzierungs-Frage zu
            # formulieren, und trüge damit „Kosten" in jede Stadion-Frage.
            #
            # Beim Vereinfachen gar nicht erst fragen: Der Knopf schreibt die
            # VORIGE Antwort um (eigener Prompt ohne Zusatz-Bausteine), die
            # Abfragen wären sicher umsonst.
            geld = {} if einfach else qa.geld_kontext(store, q_suche, expanded, typ)
            if geld.get("facets"):
                yield _sse(trail.start("search", "Haushaltszahlen heranziehen"))
                yield _sse(trail.result("search", trail.count(
                    len(geld["facets"]), "Haushaltsquelle", "Haushaltsquellen")))
            if lage == "duenn" and qa.geld_belegt(geld):
                # Ein gezielter Haushaltstreffer (Konto, Schulden, Steuern) ist
                # ein direkter Beleg wie ein Anlagenfund. Bei den Parkgebühren
                # stand am 11.10.2026 „nur wenige passende Beschlüsse — die
                # Antwort kann unsicher sein" unter einer Antwort, die Zahl für
                # Zahl aus den Haushaltsplänen kam.
                lage = "solide"
            # Die Grafik zur Antwort — Rohreihen aus dem Store, nie vom
            # Modell (council/qa.py, geld_grafik). Das Modell weiß nicht
            # einmal, dass es sie gibt: Sie hängt am Ereignis, nicht am
            # Prompt.
            grafik = qa.geld_grafik(store, geld) if geld else None
            # Plan „Akte“, Phase 4 (Schalter `akten-zeitleiste`): Die Akte geht
            # als Zeitleiste in den Prompt UND als Grafik unter die Antwort —
            # beides nur, wenn die Antwort den Vorgang erzählt (nicht bei
            # „zuletzt am Ort“ und nicht bei Anschlussfragen, die an zitierten
            # Beschlüssen hängen).
            # Die Grafik entsteht erst NACH der Antwort, aus den zitierten
            # Beschlüssen (s. unten bei „Zuletzt“).
            zeitleiste_an = bool(akte and features.an("akten-zeitleiste") and not einfach
                                 and not latest_place and not vorher_ids and not sammlung)
            zeitleiste_daten: dict | None = None
            eckdaten: dict | None = None
            recherche_angebot: dict | None = None
            rules_card = rules_of_procedure.card(rules_sel, newer=rules_newer)
            rules_block = rules_of_procedure.prompt_block(rules_sel, newer=rules_newer)
            # 5a/I-06: die kondensierte Frage mitschicken — der Kontext-Chip im
            # Frontend zeigt, worauf sich Anschlussfragen beziehen.
            # Vorlagen ohne Beschluss bekommen Marker und Karte wie die Anlagen
            # (qa.vorlagen_als_belege) — sonst stand „Laut Vorlage 26/0916“ ohne
            # Fußnote und ohne Link in der Antwort. Der Prompt-Block der Anlagen
            # bleibt bei den Anlagen; die Vorlagen stehen in ihrem eigenen Block.
            # Der Hintergrund geht IMMER in die Antwort; als eigene Karte
            # erscheint er nur, wenn die Antwort ihn nicht ohnehin wiederholt
            # (Definitionsfragen, Tims Befund). `slug` nur als Schlüssel der
            # Karte — ein Eintrag ohne eigenen slug (Katalogort) darf die
            # Antwort nicht kosten, deshalb mit Rückfallwert.
            steckbrief_karte = ([{"name": s["name"], "slug": s.get("slug") or s["name"],
                                  "beschreibung": s["description"]} for s in steckbriefe]
                                if qa.steckbrief_karte_zeigen(q_suche) else [])
            if any(d["is_template"] for d in own_documents):
                # Its template already stands at the top, in full.
                eigene_nr = own_sources[0]["template_number"]
                direkte_ohne_beschluss = [v for v in direkte_ohne_beschluss
                                          if v.get("template_number") != eigene_nr]
                aktuelle_vorlagen = [v for v in aktuelle_vorlagen if v.get("template_number") != eigene_nr]
            feste_anlagen = own_sources + anlagen_rows
            belege_anlagen = feste_anlagen + qa.vorlagen_als_belege(
                direkte_ohne_beschluss, aktuelle_vorlagen,
                start=max([int(a.get("nr") or 0) for a in feste_anlagen] + [len(feste_anlagen)]))
            def quellen_rahmen() -> str:
                # A function, because the look-up before the answer
                # (council/qa_agent.py) brings in more: the event then goes
                # out a second time, and the clients replace the first.
                return _sse({"type": "sources", "mode": mode, "qtype": typ,
                             "question": q_suche,
                             "sources": [_qa_source(c) for c in candidates],
                             "press_releases": _presse_kompakt(presse_rows),
                             "debates": _debatten_kompakt(debatten_rows),
                             "attachments": _anlagen_kompakt(belege_anlagen),
                             "planning_procedures": planungen,
                             # Tagesordnungs-Baustein: die aufgelösten Sitzungen des
                             # Sitzungs-Fragetyps — deterministisch, nie vom Modell.
                             "sessions": _sitzungen_kompakt(sitzungen),
                             # Die Karte „Aus der Geschäftsordnung" — Paragrafen
                             # samt Wortlaut und Seitensprung ins PDF; None, wenn
                             # die Frage keine Regel meint.
                             "rules_of_procedure": rules_card,
                             "evidence_level": lage,
                             # Alter des jüngsten Belegs samt Sitzungskalender —
                             # dieselbe Rolle wie die Beleglage, nur für die Zeit.
                             "records_state": stand or None,
                             # Welche Haushalts-Quellen diese Frage gezogen hat.
                             # Steht im Ereignis, damit im Log ohne Rätselraten zu
                             # sehen ist, warum eine Antwort eine Zahl kannte —
                             # oder eben nicht.
                             "geldquellen": geld.get("facets") or [],
                             "chart": grafik,
                             "steckbriefe": steckbrief_karte})

            yield quellen_rahmen()
            if not nachschlagen_an:   # sonst meldet die Schleife ihre Schritte selbst
                yield _sse(trail.start("answer", "Antwort schreiben"))
            # Eine Haushaltsfrage ohne passenden Beschluss ist KEIN Leerlauf: Die
            # Geld-Bausteine tragen die Antwort („Was kostet eine Restmülltonne?“
            # trifft keinen Beschluss, aber die Gebührensätze). Bis 09/2026 kam
            # hier „keine Beschlüsse gefunden“, obwohl der Kontext die Zahl hatte.
            hat_geld = bool(geld.get("facets")) and any(
                v for k, v in geld.items() if k != "facets")
            if qa.ist_selbstauskunft(ausserhalb_hinweis):
                # Wirkungsmessung `selbstauskunft`: Springt sie bei vielen
                # Fragen an, greift sie auch bei Ratsfragen — das wäre fatal.
                ratslotse.record_activity(user["id"], "ai_self_question", client_kind(request))
            hat_video_ergebnisse = any(s.get("video_results") for s in sitzungen)
            nichts_da = (not candidates and not feste_anlagen and not hat_geld and not rules_sel
                         and not election_block and not spiel_block
                         and not direkte_ohne_beschluss and not aktuelle_vorlagen
                         and not hat_video_ergebnisse and not nur_tagesordnung
                         and not qa.fundortfrage(q, q_suche)
                         and not ausserhalb_hinweis)
            # Mit Nachschlagen ist „nichts gefunden" erst der Anfang — außer
            # der Grund steht schon fest: Die Sitzung hat noch kein Protokoll,
            # oder die Frage gilt einer Zeit vor dem Archiv.
            if nichts_da and not (nachschlagen_an and not sitzungen and not archive_years):
                leer_text = "Dazu habe ich keine passenden Beschlüsse gefunden."
                if sitzungen and ort:
                    leer_text = (f"In der gefragten Sitzung habe ich keine Beschlüsse mit "
                                 f"belegtem Bezug zu {ort['name']} gefunden.")
                elif sitzungen:
                    # Die gefragte Sitzung IST aufgelöst — sie hat nur (noch)
                    # keine Beschlüsse: künftiger Termin oder Protokoll-Verzug.
                    # Das pauschale „nichts gefunden" wäre hier die falsche
                    # Auskunft.
                    leer_text = qa.sitzungs_leer_text(sitzungen)
                elif archive_years and archive_start:
                    leer_text = qa.archive_empty_text(archive_years, archive_start)
                elif debatten_rows:
                    # Die Debatten-Treffer stehen bereits sichtbar in den
                    # Belegen — ein hartes „nichts gefunden" daneben wäre
                    # gelogen (Review-Befund zu #387).
                    leer_text = ("Dazu habe ich keine passenden Beschlüsse gefunden — "
                                 "aber Wortbeiträge aus den Ratsdebatten, siehe Belege.")
                yield _sse({"type": "token", "text": leer_text})
                # Ein Ausweg statt einer Sackgasse. Der Server weiß in diesem
                # Moment mehr, als die Antwort sagt: Ein Wort der Frage trägt
                # meist, auch wenn die Frage als ganze nichts fand. Verschickt
                # wird das über das VORHANDENE `suggestions`-Ereignis — beide
                # Clients rendern es bereits, der Strom-Vertrag bleibt
                # unangetastet, und „stell lieber diese Frage" ist genau die
                # Bedeutung, die dort schon steht.
                try:
                    ausweg = qa.alternativ_fragen(store, q)
                except Exception:  # noqa: BLE001 — ein Ausweg darf nie die Antwort brechen
                    ausweg = []
                if ausweg:
                    yield _sse({"type": "suggestions", "questions": ausweg})
                # Auch der Kein-Treffer-Turn gehört ins gespeicherte Gespräch —
                # sonst klafft im Transkript eine Lücke (Review-Befund B4).
                conversation_id = _turn_speichern(ratslotse, user, body, q_suche, leer_text, [], [],
                                               debatten_rows=debatten_rows,
                                               sitzungen=sitzungen)
                # Eine Antwort ohne eine einzige Quelle. Am 08.09.2026 endeten
                # 9 % aller Antworten so — gemessen an den gespeicherten
                # Gesprächen, also nur an einem Teil. Dieser Zähler misst alle.
                ratslotse.record_activity(user["id"], "ai_answer_empty", client_kind(request))
                yield _sse({"type": "done", "cited": [], "conversation_id": conversation_id})
                return
            # Budget figures reach further back than the sessions — with money
            # in the context the archive start is no limit worth a sentence.
            archive_prompt = ("" if hat_geld or not archive_start
                              else qa.archive_rule(archive_years, archive_start))
            # Task 32: Themengröße deterministisch — viele Treffer über eine
            # lange Zeitspanne (Stadion: 8 Jahre) heißt lange Historie, die
            # Antwort darf dann ausführlich gegliedert sein (GROSS_REGEL).
            daten = sorted(str(c.get("session_date") or "")[:4]
                           for c in candidates[:20] if c.get("session_date"))
            spanne = (int(daten[-1]) - int(daten[0])) if len(daten) >= 2 and daten[0].isdigit() else 0
            # Beim Vereinfachen NIE die Langfassungs-Regel: „umfangreiches Thema"
            # verlangt ~500 Wörter mit Zwischenüberschriften — das ist das
            # Gegenteil von dem, was der Knopf verspricht.
            # Und nie bei einer Regelfrage: Die Beschluss-Treffer daneben
            # spannen oft Jahre, die Frage ist trotzdem eine nach einem
            # Absatz (Messung 03.10.2026: „Warum tagt der Verwaltungsausschuss
            # nicht öffentlich?" bekam „Kurz gesagt" und Zwischentitel).
            # Nor in the box beside an agenda item: "Kurz gesagt" and headings in
            # a column of 400 px, for a question its documents answer.
            gross = (len(candidates) >= 25 or spanne >= 3) and not einfach and not rules_sel and not item_page
            if typ == "session":
                # Länge nach Sitzungsgröße statt Kandidatenzahl — die zählt
                # nach dem Voll-Merge der Sitzung immer hoch.
                gross = len(sitzung_ids) >= 12 and not einfach
            ctx = candidates[:QA_ANSWER_N]
            if akte and akte.get("curated") and not vorher_ids:
                # Kuratierte Kernbeschlüsse VOR `latest_topic_context` in `ctx`
                # einbringen, damit die neueste echte Entscheidung der Akte
                # (und nicht ein älterer Suchtreffer) gewinnt. Bei aktiver
                # Zeitleiste zudem nicht-ausgewählte Routine-/Vorberatungs-
                # Beschlüsse derselben Akte aus `ctx` entfernen, damit sie
                # nicht fragmentiert oberhalb von `AKTE DES VORGANGS` stehen.
                curated_sel_ids = {d["id"] for d in akte["decisions"][:akte_suche.BESCHLUESSE]}
                if zeitleiste_an:
                    all_dos_ids = set(akte.get("all_decision_ids") or ())
                    drop_ids = all_dos_ids - curated_sel_ids
                    # Not what the search itself ranked first: "Wie viel Minus
                    # stand im ersten Wirtschaftsplan der Stadiongesellschaft?"
                    # found that decision on rank 1, and this line removed it
                    # because the file's 16 core decisions do not include it
                    # (loop ``dez19-pipeline``, 19.12.2026: five gold cases
                    # with the asked decision on ranks 1 to 9, none in the prompt). Ten
                    # is the upper half of the answer context (``QA_ANSWER_N``).
                    drop_ids -= {c["id"] for c in candidates[:QA_AKTE_SUCHKOPF]}
                    if drop_ids:
                        ctx = [c for c in ctx if c["id"] not in drop_ids]
                im_ctx = {c["id"] for c in ctx}
                cand_by_id = {c["id"]: c for c in candidates}
                curated_items = [cand_by_id.get(d["id"], d)
                                 for d in akte["decisions"][:akte_suche.BESCHLUESSE]]
                if active_dossier:
                    # On a curated topic page, place the dossier's decisions
                    # first so neutral queries ("Was kostet der Bau?") are not
                    # drowned out by unrelated FTS hits.
                    curated_ids = {d["id"] for d in curated_items}
                    ctx = curated_items + [c for c in ctx if c["id"] not in curated_ids]
                else:
                    for d in curated_items:
                        if d["id"] not in im_ctx:
                            ctx.append(d)
                            im_ctx.add(d["id"])
            # Themenfrage mit „zuletzt" („Was hat der Rat zuletzt zum
            # Radverkehr beschlossen?"): Die Relevanz wählt die Kandidaten,
            # das Datum ordnet sie. Ohne diese Sortierung behauptete die
            # CHRONOLOGIE-Regel im Antwort-Prompt eine Reihenfolge, die nur
            # bei Ortsfragen wirklich hergestellt wurde — bei Themen stand
            # der semantisch beste, oft ältere Treffer vorn (Befund 20.09.2026,
            # nachdem die Frage nicht mehr als Sitzungsfrage läuft).
            # A place question that names a subject too ("zuletzt zum Hallenbad
            # in Eversten") is one of these: only the bare place has its own way.
            latest_topic = ((typ in ("topic", "history") or (typ == "place" and not latest_place))
                            and not einfach
                            and (qa.latest_intent(q_suche) or qa.latest_intent(q)))
            latest_topic_override: object = qa._LATEST_AUTO  # noqa: SLF001
            if latest_topic:
                # Nur thematisch wirklich tragende Treffer dürfen chronologisch
                # nach vorn und als „neueste echte Entscheidung“ gesetzt werden
                # (verhindert, dass ein themenfremder Beschluss aus der letzten
                # Ratssitzung vor echte, ältere Themenbeschlüsse springt).
                ctx, latest_real = qa.latest_topic_context(
                    ctx, q_suche, expanded, place=None if latest_place else ort)
                latest_topic_override = latest_real
            elif latest_place:
                # Das Quellenband bleibt streng chronologisch. Für das Modell
                # steht die jüngste echte Entscheidung zusätzlich ganz vorn:
                # Die bloße Prompt-Regel reichte in der Produktionsprobe nicht
                # aus — es sprang sonst zum älteren Titel mit dem wörtlichen
                # Ortsnamen statt zum jüngeren geokodierten Straßenbeschluss.
                latest_real = qa.latest_real_decision(ctx)
                if latest_real:
                    ctx = [latest_real] + [c for c in ctx
                                           if c["id"] != latest_real["id"]]
            if asked_decision:
                # Otherwise two rules of the prompt contradict each other: the
                # subject names this decision, CHRONOLOGIE the one computed
                # above. "Grundsteuer" then opened with December 2025 under a
                # line that said 26.10.2026 (dev, 21.12.2026).
                ctx = qa.mit_gegenstand_zuerst(ctx, asked_decision)
                latest_topic_override = asked_decision
            if vorher_ids:
                # Beim Vereinfachen sieht das Modell NUR die Beschlüsse, die die
                # vorige Antwort belegt haben. Das ist keine Sparmaßnahme,
                # sondern die Fußnoten-Garantie: Mit den übrigen 30 Kandidaten
                # im Kontext hängte das Modell im Test eine fremde Nummer an ein
                # Debatten-Zitat, das in der Ausgangsantwort bewusst ohne Beleg
                # stand. Was es nicht sieht, kann es nicht danebensetzen.
                ctx = [c for c in candidates if c["id"] in set(vorher_ids)][:QA_ANSWER_N]
            if partei_ids and not einfach:
                # Mindestens die besten Partei-Anträge in den Antwort-Kontext,
                # auch wenn sie im Relevanz-Ranking hinter Platz 20 liegen.
                fehlend = [c for c in candidates[QA_ANSWER_N:] if c["id"] in partei_ids][:6]
                if fehlend:
                    ctx = ctx[:QA_ANSWER_N - len(fehlend)] + fehlend
            if typ in ("topic", "history", "money") and not einfach and not sitzung_ids:
                # Treffer hinter dem Deckel, deren Titel ein SELTENES Fragewort
                # trägt, rücken nach — der Sumpfeichen-Fall, s. qa.nachzuegler.
                # Nicht bei Sitzungsfragen (dort ist der Kontext die Sitzung)
                # und nicht beim Vereinfachen (dort nur die belegten Quellen).
                nach = qa.nachzuegler(candidates, QA_ANSWER_N, q_suche, expanded)
                if nach:
                    im_ctx = {c["id"] for c in ctx}
                    nach = [c for c in nach if c["id"] not in im_ctx]
                    # Nach VORN, nicht ans Ende: Auf den Plätzen 17–20 sah das
                    # Modell die Baumfällungen an der Nadorster Straße und
                    # zitierte trotzdem die Tannen an der Wehdestraße von
                    # Platz 0 (dev, 20.09.2026). Nur die deterministisch
                    # gesetzte neueste Entscheidung bleibt davor.
                    anker = 1 if (latest_place or latest_topic or asked_decision) and ctx else 0
                    ctx = ctx[:anker] + nach + ctx[anker:QA_ANSWER_N - len(nach)]
            if akte_beschluesse and not vorher_ids:
                # Die Akten-Beschlüsse KOMMEN DAZU, statt Plätze der Suche zu
                # nehmen: Was die Suche fand, bleibt; die Akte ergänzt die
                # Stationen, die anders klingen (Bürgschaft, B-Plan, Vertrag).
                im_ctx = {c["id"] for c in ctx}
                ctx = ctx + [d for d in akte_beschluesse if d["id"] not in im_ctx]
            # Vorgang als Zeitleiste (Schalter `suche-ausbau`): Bei Stand-,
            # Verlaufs- und Geldfragen mit klar erkanntem Thema kommen dessen
            # jüngste Beschlüsse dazu — OHNE die Mindestpunktzahl des Rerankers.
            # Die „Akte“ fasst nur je Vorlage zusammen; ein Vorhaben läuft über
            # viele Vorlagen. Bei „Bürgschaften für das Klinikum“ fielen die
            # Eigenkapitalstärkungen 2022–2024 unter die Schwelle, obwohl sie
            # zum Vorgang gehören (Gold 18.10.2026).
            # Greift eine kuratierte Themenakte, liefert sie den Vorgang schon
            # sauber abgegrenzt — die generische Entitäts-Ergänzung würde sonst
            # über breite Orts-Entitäten (z. B. Maastrichter Straße) sachfremde
            # Beschlüsse zurück in `ctx` ziehen.
            if (suche_ausbau and not (akte and akte.get("curated"))
                    and not vorher_ids and not einfach and not latest_place
                    and typ not in ("session", "person")
                    and (typ in ("history", "money") or qa.stand_or_recency(q_suche))):
                haupt = [e["id"] for e in qa.finde_entitaeten(store, q_suche, max_n=2)]
                haupt += [i for i in (analyse.get("themen_ids") or [])[:2] if i not in haupt]
                if haupt:
                    im_ctx = {c["id"] for c in ctx}
                    vorgang_ids = [i for i in store.decision_ids_for_entities(haupt, je=qa.VORGANG_MAX)
                                   if i not in im_ctx
                                   and (allowed_place_ids is None or i in allowed_place_ids)]
                    vorgang = store.get_decisions_by_ids(vorgang_ids[:qa.VORGANG_MAX])
                    if vorgang:
                        ctx = ctx + vorgang
                        zeiten["vorgang"] = len(vorgang)
                        # Citations and sources are read from the candidates;
                        # without this a cited one led nowhere. At the end:
                        # these rows carry no score.
                        known = {c["id"] for c in candidates}
                        candidates = candidates + [c for c in vorgang if c["id"] not in known]
                        yield quellen_rahmen()
            if typ == "history":
                ctx = qa.sort_verlauf(ctx)
            if typ == "session" and sitzung_ids and not einfach:
                # ALLE Beschlüsse der Sitzung in den Antwort-Kontext — der
                # QA_ANSWER_N-Deckel würde große Sitzungen wieder anschneiden,
                # und genau das Anschneiden ist der Anlass dieses Fragetyps.
                im_set = set(sitzung_ids)
                ctx = [c for c in candidates if c["id"] in im_set][:QA_SITZUNG_N]
            if later_ids and not einfach:
                # The prompt names them with their number (``qa.later_stations_block``).
                im_ctx = {c["id"] for c in ctx}
                ctx = ctx + [c for c in candidates if c["id"] in later_ids and c["id"] not in im_ctx]
            if not einfach:
                # Änderungs- und GO-Anträge gehören zum Beschluss: „Auf Antrag
                # der FDP auch Vermietende im Beirat“ stand bisher nur im
                # Suchindex, nie im Kontext. Gold-Läufe 03.10.2026: Fakten aus
                # Teilabstimmungen ohne sie 0 von 18, mit ihnen 9 von 12.
                try:
                    teile = store.subvotes_of(ctx)
                    for c in ctx:
                        if teile.get(c["id"]):
                            c["subvotes"] = teile[c["id"]]
                except Exception:  # noqa: BLE001 — Zusatz, nie Blocker
                    _log.exception("Teilabstimmungen nicht geladen")
            direkte_nrs = {d.get("template_number") for d in direkte if d.get("template_number")}
            if (documents_enabled or direkte_nrs) and not einfach:
                try:  # Vorlagen-Auszüge (Sachverhalt) beilegen — best-effort
                    texts = store.vorlage_texts_for([c.get("template_number") or "" for c in ctx])
                    # Bei einer engen Zahl-Frage („Wie viele Bäume?") die Sätze
                    # mit den Fragewörtern statt der ersten 350 Zeichen — die
                    # Zahl steht selten am Anfang der Vorlage (qa.fundstelle).
                    zahl = eng and qa.zahlfrage(q_suche)
                    for c in ctx:
                        nr = (c.get("template_number") or "").strip()
                        t = texts.get(nr)
                        if t:
                            if nr in direkte_nrs:
                                c["vorlage_excerpt"] = vorlagen_mod.excerpt(
                                    t, qa.DIREKTE_VORLAGE_ZEICHEN)
                            elif documents_enabled:
                                # Auf dem GEPUTZTEN Text (ohne Kopfzeilen und
                                # Anlagenliste, `chars=None` = vollständig).
                                stelle = (qa.fundstelle(vorlagen_mod.excerpt(t, None), q_suche, expanded)
                                          if zahl else "")
                                c["vorlage_excerpt"] = stelle or vorlagen_mod.excerpt(t, 350)
                except Exception:  # noqa: BLE001
                    pass
            # Bei einer Geldfrage die „Finanziellen Auswirkungen“ der Vorlage
            # dazu: Dort steht, was sie kostet oder bringt — und zwar oft NUR
            # dort. „Wie hoch wären die prognostizierten Mehreinnahmen durch
            # die letzte Parkgebührenerhöhung?" bekam am 10.10.2026 „nicht
            # beziffert", obwohl Vorlage 23/0101 „Mehreinnahmen von rd.
            # 1.100.000 Euro jährlich" nennt.
            if geld.get("facets") and not einfach:
                try:
                    finanzen = store.vorlage_texts_for(
                        [c.get("template_number") or "" for c in ctx], "financial_impact")
                    for c in ctx:
                        f = finanzen.get((c.get("template_number") or "").strip())
                        if f:
                            c["vorlage_finanzen"] = " ".join(f.split())[:qa.FINANZEN_ZEICHEN]
                except Exception:  # noqa: BLE001 — Zusatz, nie Blocker
                    _log.exception("Finanzielle Auswirkungen nicht geladen")
            # Was seit dem jüngsten Beschluss einer Vorlage auf einer
            # Tagesordnung stand — und, bei der Frage nach dem Fundort, wo
            # Ergebnisse überhaupt stehen (Auswertung 11.10.2026).
            extra_block = qa.FUNDORT_BLOCK if qa.fundortfrage(q, q_suche) else ""
            extra_block += ausserhalb_hinweis
            extra_block += spiel_block
            if direkte_ohne_beschluss:
                extra_block += qa.aktuelle_vorlagen_block(direkte_ohne_beschluss, direkt=True)
            if aktuelle_vorlagen:
                extra_block += qa.aktuelle_vorlagen_block(aktuelle_vorlagen)
            if planungen and not einfach:
                schon_nr = ({v.get("template_number") for v in aktuelle_vorlagen}
                            | {v.get("template_number") for v in direkte_ohne_beschluss})
                rest_planungen = [p for p in planungen
                                  if p.get("template_number") not in schon_nr]
                extra_block += qa._planungen_block(rest_planungen)
            if not einfach and not sitzungen:
                try:
                    extra_block += qa.seither_block(store.agenda_since_decisions(
                        [c.get("template_number") or "" for c in ctx]))
                except Exception:  # noqa: BLE001 — Zusatz, nie Blocker
                    _log.exception("Tagesordnungen seit dem Beschluss nicht geladen")
            try:  # Läuft zu einem Kandidaten gerade eine Bauleitplan-Beteiligung?
                from council import beteiligung as bet_mod
                bets = store.list_beteiligungen()
                for c in ctx if bets else []:
                    b = next((b for b in bets
                              if bet_mod.passt_zu_titel(b["plan_nrs"], c.get("title") or "")), None)
                    if b:
                        frist = f" bis {b['valid_until']}" if b.get("valid_until") else ""
                        c["beteiligung"] = f"{b['schritt']}{frist}"
            except Exception:  # noqa: BLE001 — Zusatzsignal, nie Blocker
                pass
            # Rechercheplaner zunächst ausschließlich beobachten: Die Antwort
            # benutzt weiterhin exakt die bewährte Pipeline. Der JSON-Logeintrag
            # zeigt später, welche Kanäle das Modell gewählt hätte, welche durch
            # harte Entitäten zwingend waren und wo heutige Kanäle tatsächlich
            # Material fanden — ohne den Fragetext zu speichern.
            try:
                observed = {
                    "decisions": len(candidates),
                    "debates": len(debatten_rows),
                    "budget": sum(len(value) if isinstance(value, list) else int(bool(value))
                                  for key, value in geld.items() if key != "facets"),
                    "press": len(presse_rows),
                    "other_cities": len(staedte_rows),
                    "sessions": len(sitzungen),
                    "future_agenda": len(planungen),
                    "places": sum(bool(c.get("location_matches")) for c in candidates),
                    "documents": (len(anlagen_rows)
                                  + sum(bool(c.get("vorlage_excerpt")) for c in ctx)),
                }
                _log.info("qa_research_plan_shadow %s", json.dumps(
                    qa.research_plan_log_record(q_suche, shadow_plan, typ, observed),
                    ensure_ascii=False, separators=(",", ":")))
            except Exception:  # noqa: BLE001 — Telemetrie darf nie antwortkritisch sein
                pass
            # Der Antworttext wird live gestreamt, die angehängten Folgefragen
            # (24a) dürfen dabei NICHT als Text erscheinen. Deshalb halten wir
            # stets die letzten len(MARKER) Zeichen zurück: so kann ein über
            # mehrere Deltas verteilter Marker nie durchrutschen.
            marker = qa.FOLLOWUP_MARKER
            buf, sent = "", 0
            t0 = time.perf_counter()
            # Worum es ging, steht in der kondensierten Fassung der Analyse.
            # Fällt die aus, ist q_suche der Knopftext selbst — dann trägt die
            # letzte echte Frage aus dem Verlauf das Thema.
            frage_thema = q_suche
            if einfach and frage_thema.strip() == q and verlauf:
                frage_thema = verlauf[-1].get("question") or q
            # Welche Beschlüsse WIRKLICH im Prompt stehen — das Quellen-Ereignis
            # nennt alle Kandidaten (40–75), der Prompt bekommt `ctx` (20 plus
            # Akte). Ohne diese Liste hielt der Gold-Lauf einen Beschluss auf
            # Platz 30 für „im Kontext, aber weggelassen“ (17.10.2026).
            zeiten["kontext_ids"] = [c["id"] for c in ctx]
            # Plan „Akte“, Phase 4 (Schalter `akten-zeitleiste`): die Akte als
            # Zeitleiste in den Prompt (council/akte_suche.py::zeitleiste).
            akte_prompt: dict | None = None
            if zeitleiste_an and akte:
                # Vorlagen, deren Auszug bereits über `AKTUELLE VORLAGEN` oder
                # `DIREKT GEFRAGTE VORLAGE(N)` im Prompt steht, in der Akten-
                # Zeitleiste nur als knappe Station aufführen (kein doppelter
                # 3-4-KB-Volltextauszug im selben Prompt).
                vorlagen_mit_auszug = {
                    str(v.get("template_number") or "").strip()
                    for v in (*aktuelle_vorlagen, *direkte_ohne_beschluss)
                    if v.get("template_number") and (v.get("excerpt") or v.get("raw_text"))
                }
                prompt_announced = [
                    (
                        {k: v for k, v in st.items() if k != "excerpt"}
                        if str(st.get("template_number") or "").strip() in vorlagen_mit_auszug
                        else st
                    )
                    for st in (akte.get("announced") or [])
                ]
                akte_prompt = {
                    "decision_ids": {d["id"] for d in akte["decisions"]},
                    "speech_ids": {w["id"] for w in akte["speeches"]},
                    "press_ids": {p["id"] for p in akte["press"]},
                    "announced": prompt_announced,
                }
            # Kontext-Diät (Schalter `kontext-diaet`): weniger Wortbeiträge in
            # den Prompt, die zur Sache zuerst (`qa.debatten_diaet`). Die Liste
            # unter der Antwort bleibt vollständig — sie ist zum Lesen da, der
            # Prompt zum Antworten. Nicht bei Sitzungsfragen (die Sitzung ist
            # ganz gefragt) und nicht für Personenfragen (dort SIND die
            # Beiträge die Antwort).
            debatten_prompt = debatten_rows
            lookup_record = qa_agent.Record()
            # Auch nicht bei Fraktionsfragen: Deren Reden je Fraktion (#1704)
            # SIND die Antwort; in vier Gold-Läufen mit Diät wurden beide
            # Fraktions-Fälle schlechter (Stadion 31/19 → 12–25 %,
            # Zweckentfremdung 70/70 → 40–65 %, 18.10.2026).
            if (features.an("kontext-diaet") and typ not in ("session", "person")
                    and not qa.fraktionsfrage(analyse) and not einfach):
                keep = set(akte_prompt["speech_ids"]) if akte_prompt else set()
                debatten_prompt = qa.debatten_diaet(debatten_rows, ctx, keep | newest_speech_ids)
                zeiten["kontext_debatten_ids"] = [d["id"] for d in debatten_prompt]
            if latest_place and not einfach:
                # Bei „zuletzt beschlossen“ ist das Ergebnis vollständig aus
                # Datum + Abstimmung ableitbar. Die Produktionsprobe zeigte,
                # dass selbst ein expliziter Prompt-Anker vom Modell zugunsten
                # eines älteren Titels ignoriert werden kann. Deshalb kommt
                # diese enge Faktenantwort ohne generative Auswahl aus.
                strom = iter([qa.latest_place_answer(
                    candidates[:QA_ANSWER_N], (ort or {}).get("name"))])
            else:
                strom = (qa.vereinfachen_stream(frage_thema, body.previous_answer, ctx)
                         if einfach else
                         qa.answer_stream(q, ctx, typ=typ, presse=presse_rows, verlauf=verlauf,
                                          staedte=staedte_rows,
                                          geld=geld, debatten=debatten_prompt,
                                          anlagen=anlagen_rows,
                                          gross=gross, steckbriefe=steckbriefe,
                                          duenn=(lage == "duenn"), eng=eng,
                                          sitzungen=sitzungen, ort=ort,
                                          zukunft_leer=zukunft_leer, stand=stand,
                                          screen=bildschirm, akte=akte_prompt,
                                          rules_block=rules_block,
                                          election_block=election_block,
                                          extra_block=extra_block,
                                          overview=overview, archive=archive_prompt,
                                          latest_override=latest_topic_override,
                                          tabellen=tabellen,
                                          gemeint=q_suche if verlauf else "",
                                          nachschlagen=qa_agent.lookup(
                                              store, q_suche, ctx, debatten_prompt, presse_rows,
                                              feste_anlagen,
                                              [s for s, d in zip(own_sources, own_documents, strict=True)
                                               if d["is_template"]] + belege_anlagen[len(feste_anlagen):],
                                              lookup_record, own_documents=bool(own_documents),
                                          ) if nachschlagen_an else None))
            try:
                for delta in strom:
                    if isinstance(delta, qa_agent.Step):
                        yield _sse(delta.frame)
                        continue
                    if isinstance(delta, qa_agent.Discard):
                        # Was dastand, war eine Bemerkung vor dem nächsten Nachsehen.
                        buf, sent = "", 0
                        yield _sse({"type": "replace", "text": ""})
                        continue
                    if isinstance(delta, qa_agent.Found):
                        # Was beim Nachschlagen dazukam, wird Quelle wie alles
                        # andere: Zitate, gespeichertes Gespräch und geteilte
                        # Antwort lesen dieselben Listen. Reden und Meldungen
                        # nach vorn — sie wurden gezielt geholt, und die
                        # geteilte Antwort nimmt nur die ersten.
                        bekannt = {c["id"] for c in candidates}
                        candidates = candidates + [c for c in delta.decisions if c["id"] not in bekannt]
                        ctx = ctx + delta.decisions
                        neue_reden = {w["id"] for w in delta.speeches}
                        debatten_rows = delta.speeches + [w for w in debatten_rows
                                                          if w["id"] not in neue_reden]
                        presse_rows = delta.press + presse_rows
                        belege_anlagen = belege_anlagen + delta.attachments
                        zeiten["kontext_ids"] = [c["id"] for c in ctx]
                        if "kontext_debatten_ids" in zeiten:
                            zeiten["kontext_debatten_ids"] += sorted(neue_reden)
                        zeiten["lookup_added"] = {
                            "decisions": [c["id"] for c in delta.decisions],
                            "speeches": sorted(neue_reden),
                            "press": len(delta.press), "attachments": len(delta.attachments)}
                        if delta.direct and lage == "duenn":
                            # Eine ganz gelesene Vorlage oder Anlage ist ein
                            # direkter Beleg wie ein Anlagenfund oben.
                            lage = "solide"
                        yield quellen_rahmen()
                        continue
                    if not buf and delta:
                        zeiten["ttft_ms"] = round((time.perf_counter() - t0) * 1000)
                    buf += delta
                    cut = buf.find(marker)
                    # Vor dem Marker: senden. Ab dem Marker: nur noch sammeln
                    # (die Vorschläge stehen dahinter — nicht abbrechen).
                    # Eine offene eckige Klammer wartet auf ihr Ende: Steht eine
                    # Pressemitteilung darin, wird sie rund (qa.plain_press_notes).
                    limit = (cut if cut != -1 else
                             qa.open_bracket(buf[:max(0, len(buf) - len(marker))]))
                    if limit > sent:
                        stueck = qa.plain_press_notes(buf[sent:limit], end=cut != -1)
                        buf = buf[:sent] + stueck + buf[limit:]
                        yield _sse({"type": "token", "text": stueck})
                        sent += len(stueck)
                # Ohne Marker bleibt der zurückgehaltene Rest übrig.
                if marker not in buf and len(buf) > sent:
                    buf = buf[:sent] + qa.plain_press_notes(buf[sent:], end=True)
                    yield _sse({"type": "token", "text": buf[sent:]})
                    sent = len(buf)
            except Exception:  # noqa: BLE001 — Stream riss mitten in der Antwort
                # Vorher wurde der Fehler nur bei LEEREM Puffer repariert — ein
                # Abriss nach den ersten Sätzen ließ still einen Antwort-Torso
                # stehen (Tims „mitten im Wort zu Ende"-Befund 10.08.). Jetzt:
                # immer einmal komplett neu generieren; der Client ersetzt den
                # Torso per replace-Event. Scheitert auch das, wird der Turn
                # ehrlich als abgebrochen markiert.
                _log.warning("answer_stream brach nach %d Zeichen ab — one-shot Ersatz",
                             len(buf), exc_info=True)
                try:
                    ans, _ = (qa.vereinfachen_question(frage_thema, body.previous_answer, ctx)
                              if einfach else
                              qa.answer_question(q, ctx, typ=typ, presse=presse_rows, verlauf=verlauf,
                                            staedte=staedte_rows,
                                                 geld=geld, debatten=debatten_prompt,
                                                 anlagen=anlagen_rows,
                                                 gross=gross, steckbriefe=steckbriefe,
                                                 duenn=(lage == "duenn"), eng=eng,
                                                 sitzungen=sitzungen, ort=ort,
                                                 zukunft_leer=zukunft_leer,
                                                 stand=stand, screen=bildschirm,
                                                 akte=akte_prompt,
                                                 rules_block=rules_block,
                                          election_block=election_block,
                                          extra_block=extra_block,
                                          overview=overview, archive=archive_prompt,
                                          latest_override=latest_topic_override,
                                          tabellen=tabellen,
                                          gemeint=q_suche if verlauf else ""))
                    buf = ans = qa.plain_press_notes(ans)
                    yield _sse({"type": "replace", "text": qa.split_followups(ans)[0]})
                    sent = len(ans)
                except Exception:  # noqa: BLE001
                    _log.exception("one-shot Ersatz scheiterte ebenfalls")
                    if not buf:
                        raise  # nichts gesendet → Netz-Fehlerpfad des Clients
                    yield _sse({"type": "abbruch"})
            answer_text, followups = qa.split_followups(buf)
            if akte_prompt and akte is not None and answer_text.strip():
                # „Zuletzt“ und die Zeitleiste kommen aus der Akte der ZITIERTEN
                # Beschlüsse, nicht aus der des Sucheinstiegs: Die zog bei einem
                # unscharfen Treffer fremde Vorgänge mit, und jede sechste
                # Gold-Antwort bekam einen sachfremden „Zuletzt“-Satz
                # (Stadionsingen, Mülltonnen; 02.10.2026, akte_suche.kern).
                try:
                    _, zitiert_jetzt = qa.resolve_citations(
                        answer_text, {c["id"] for c in candidates})
                    kern = akte_suche.kern(
                        store, zitiert_jetzt, q_suche,
                        **({"dossier_key": active_dossier} if active_dossier else {}),
                    )
                    # Nennt die Antwort die jüngste Station nicht, hängt der
                    # Server sie an — deterministisch, ohne zweiten Modellaufruf.
                    # Ein Beschluss nur, wenn das Modell ihn gesehen hat (sonst
                    # trüge der Satz eine Nummer ohne Beleg).
                    im_ctx = {c["id"] for c in ctx}
                    station = akte_suche.letzte_station(
                        [d for d in kern["decisions"] if d["id"] in im_ctx],
                        kern["press"], kern["announced"])
                    angehaengt = None
                    # On a topic page the latest stop and the next date stand
                    # right above the question. Under „Was wurde am Schießstand
                    # gefunden?“ the sentence named a street naming; only who
                    # asks for the state or the course gets it there. The same
                    # on the page of an agenda item: its state stands beside it.
                    if (station and (not (page_block or item_page) or typ == "history")
                            and not akte_suche.nennt(answer_text, station)):
                        zuletzt = akte_suche.zuletzt_satz(station)
                        yield _sse({"type": "token", "text": zuletzt})
                        answer_text += zuletzt
                        angehaengt = station
                    zeitleiste_daten = akte_suche.zeitleiste_anzeige(
                        kern["decisions"], kern["press"], kern["announced"])
                    # Die Eckdaten über dem Verlauf: Abstimmung, Betrag, Stand
                    # und nächster Termin — aus den Daten, nie vom Modell (das
                    # lässt gerade diese Fakten weg, Gold-Runde 02.10.2026).
                    eckdaten = akte_suche.key_facts(
                        store.get_decisions_by_ids(zitiert_jetzt),
                        [d for d in kern["decisions"] if d["id"] in im_ctx],
                        kern["press"] + akte_suche.press_named(answer_text, presse_rows or []),
                        kern["announced"], date.today().isoformat(), q_suche)
                    eckdaten = akte_suche.without_station(eckdaten, angehaengt)
                    # Ein langer Vorgang: Die Gründliche Recherche holt dort
                    # deutlich mehr heraus (akte_suche.RECHERCHE_AB). Nicht bei
                    # einer engen Zahlfrage — „Wie hoch ist der Hebesatz?“ ist
                    # mit einer Zahl beantwortet.
                    if not eng:
                        recherche_angebot = akte_suche.research_offer(zeitleiste_daten)
                    if recherche_angebot:
                        ratslotse.record_activity(user["id"], "research_offer_shown",
                                                  client_kind(request))
                except Exception:  # noqa: BLE001 — Zusatz, nie Blocker
                    _log.exception("Kern-Akte nicht gebaut")
            if nichts_da and not candidates and not belege_anlagen:
                # Auch das Nachschlagen fand nichts: Folgefragen ohne
                # Grundlage wären geraten — besser die nächstliegende Frage,
                # zu der es etwas gibt (wie im Zweig „nichts gefunden" oben).
                try:
                    followups = qa.alternativ_fragen(store, q) or followups
                except Exception:  # noqa: BLE001 — ein Ausweg darf nie die Antwort brechen
                    _log.exception("Ausweg-Fragen nicht gebaut")
            if not followups:
                followups = qa.fallback_followups(ctx)
            if followups:
                yield _sse({"type": "suggestions", "questions": followups})
            _, cited = qa.resolve_citations(answer_text, {c["id"] for c in candidates})
            # Der Hinweis über der Antwort beschreibt, worauf die ANTWORT ruht —
            # nicht, was der Bestand zum Thema hergibt. Am 21.09.2026 auf dev
            # gemessen: Zu „Neu-Donnerschwee geplant?" lagen 26 Kandidaten im
            # Ortsindex, der jüngste war ein Klima-Wettbewerb vom 12.02.2026,
            # den die Antwort nicht einmal zitierte. Über alle Kandidaten
            # gerechnet hieß der Stand deshalb „quiet" (7 Monate); über die
            # zitierten sind es 43 Monate und „old". Der Prompt braucht den
            # Stand VOR der Antwort (da gibt es noch keine Zitate) — die
            # Anzeige bekommt ihn danach, aus den Belegen, die wirklich
            # dastehen.
            stand_zitiert = stand
            if cited:
                zitierte = [c for c in candidates if c["id"] in set(cited)]
                stand_zitiert = qa.aktenstand(store, zitierte) or stand
            elif rules_sel:
                # Antwortet die Geschäftsordnung allein, sagt das Alter der
                # Beschluss-Treffer nichts über die Antwort — „Ältere
                # Aktenlage" stünde unter einer Regel, die heute gilt.
                stand_zitiert = None
            zeiten["antwort_ms"] = round((time.perf_counter() - t0) * 1000)
            zeiten["total_ms"] = (zeiten.get("expand_ms", 0) + zeiten.get("retrieve_ms", 0)
                                  + zeiten.get("antwort_ms", 0))
            if nachschlagen_an:
                zeiten["lookup"] = {"rounds": lookup_record.rounds, "calls": lookup_record.calls,
                                    "tools": lookup_record.tools}
                if lookup_record.calls:
                    ratslotse.record_activity(user["id"], "ai_lookup", client_kind(request))
            _log.info("qa_timings mode=%s typ=%s %s", mode, typ,
                      " ".join(f"{k}={v}" for k, v in sorted(zeiten.items())))
            # Abstand, Veränderung, kleinster und größter Wert je Tabelle —
            # einmal hier gerechnet, Web und App zeichnen sie nur.
            tabellen_hilfen = (report_table.analyse_answer(answer_text)
                               if qa.hat_tabelle(answer_text) else None)
            # Was unter der Antwort steht — Gespräch und geteilte Antwort
            # halten dasselbe fest (ANTWORT_BEILAGEN).
            beilagen = {"qtype": typ, "evidence_level": lage, "planning_procedures": planungen,
                        "sessions": _sitzungen_kompakt(sitzungen or []),
                        "records_state": stand_zitiert, "timeline": zeitleiste_daten,
                        "key_facts": eckdaten, "steckbriefe": steckbrief_karte}
            answer_id = _antwort_festhalten(ratslotse, user, body.question, answer_text,
                                            candidates, cited, presse_rows=presse_rows,
                                            debatten_rows=debatten_rows,
                                            anlagen_rows=belege_anlagen, grafik=grafik,
                                            rules=rules_card, beilagen=beilagen)
            conversation_id = _turn_speichern(ratslotse, user, body, q_suche, answer_text,
                                           candidates, cited,
                                           answer_id=answer_id,
                                           presse_rows=presse_rows,
                                           debatten_rows=debatten_rows,
                                           anlagen_rows=belege_anlagen,
                                           planungen=planungen,
                                           grafik=grafik,
                                           sitzungen=sitzungen,
                                           stand=stand_zitiert,
                                           zeitleiste=zeitleiste_daten,
                                           eckdaten=eckdaten,
                                           rules=rules_card,
                                           tabellen=tabellen_hilfen,
                                           beilagen=beilagen)
            if not qa.antwort_belegt(
                    answer_text, cited, geld=geld,
                    weitere=bool(rules_sel or sitzungen or election_block
                                 or direkte_ohne_beschluss or aktuelle_vorlagen or own_documents
                                 or spiel_block or ausserhalb_hinweis
                                 or qa.fundortfrage(q, q_suche))):
                ratslotse.record_activity(user["id"], "ai_answer_empty", client_kind(request))
            if item_page and any(f"[A{d['nr']}]" in answer_text for d in own_documents):
                ratslotse.record_activity(user["id"], "item_question_own", client_kind(request))
            if tabellen and qa.hat_tabelle(answer_text):
                ratslotse.record_activity(user["id"], "ai_answer_table", client_kind(request))
            yield _sse({"type": "done", "cited": cited, "timings": zeiten,
                        # Korrigiert den Wert aus dem sources-Ereignis: dort
                        # über alle Kandidaten gerechnet, hier über die
                        # zitierten. Die Karte erscheint ohnehin erst nach dem
                        # done, es flackert also nichts.
                        "records_state": stand_zitiert or None,
                        # Der Verlauf des Vorgangs als Grafik — aus der Akte
                        # der zitierten Beschlüsse (akte_suche.zeitleiste_anzeige).
                        "timeline": zeitleiste_daten,
                        # Die Eckdaten dazu (akte_suche.key_facts).
                        "key_facts": eckdaten,
                        # Je Tabelle der Antwort ihre Lesehilfen, in
                        # Lesereihenfolge (report_table.analyse_answer).
                        "table_analysis": tabellen_hilfen,
                        # Ein langer Vorgang: die Gründliche Recherche anbieten.
                        "research_offer": recherche_angebot,
                        # Welcher Baustein offen bleibt; den Rest klappt die
                        # Oberfläche in eine Liste (council/answer_blocks.py).
                        "lead_block": answer_blocks.lead_block(
                            f"{body.question}\n{q_suche}",
                            {**beilagen, "chart": grafik, "debates": debatten_rows},
                            [_qa_source(c) for c in candidates if c["id"] in set(cited)]),
                        # Die Kennung der Server-Kopie dieser Antwort — Teilen
                        # geht nur über sie (_antwort_festhalten).
                        "answer_id": answer_id,
                        "conversation_id": conversation_id})
        except Exception:  # noqa: BLE001 — surface a terminal error to the client
            _log.exception("KI-Frage fehlgeschlagen")
            yield _sse({"type": "error", "message": "Frage fehlgeschlagen."})

    return StreamingResponse(
        person_gate.masked(gen(), q), media_type="text/event-stream",
        # `no-transform`: Ohne das komprimiert die Next-Weiterleitung den
        # Strom und hält kleine Antworten zurück, bis sie fertig sind —
        # Lotti „schrieb" dann nichts und alles kam auf einmal (FS-11).
        headers={"Cache-Control": "no-cache, no-transform", "X-Accel-Buffering": "no"},
    )


# Die Ratsvorlage, mit der die Stadt Oldenburg den Städtevergleich selbst
# angestellt und im selben Dokument entwertet hat. Sie ist der Beleg für die
# Erklärseite und wird über die **Vorlagennummer** aufgelöst, nicht über eine
# gespeicherte Beschluss-id: Die Nummer ist auf jeder Kopie der Datenbank
# dieselbe, die AUTOINCREMENT-id nicht.
VERGLEICH_BELEG_VORLAGE = "18/0911"
VERGLEICH_BELEG_KVONR = 17170


@router.get("/budget/comparison")
def haushalt_vergleich(
    store: CouncilStore = Depends(get_council_store),
) -> BudgetComparison:
    """Was sich zwischen Städten vergleichen lässt — und der Beleg, warum das
    meiste sich **nicht** vergleichen lässt.

    Zwei Teile, und der zweite ist der wichtigere:

    - ``values``/``cities``/``years``: Steuerkraft und Hebesätze der acht
      kreisfreien Städte Niedersachsens aus den beiden Tabellen des
      Landesamts für Statistik. Dieselbe Kennzahl, dieselbe Stelle, dieselbe
      Abgrenzung für alle — der Auslagerungsgrad einer Stadt greift hier
      nicht, weil Steuern nie ein Eigenbetrieb erhebt.
    - ``citation``: die Ratsvorlage 18/0911, in der die Stadt Oldenburg 2018 auf
      Antrag der FDP-Fraktion sieben Städte verglichen und im selben Dokument
      festgestellt hat, dass dieser Vergleich nichts aussagt. Aufgelöst wird
      sie über die Vorlagennummer; ``decision_id`` zeigt auf den Eintrag in
      unserem eigenen Bestand (der Ausschuss hat den Bericht zur Kenntnis
      genommen), ``attachments`` auf Antrag und Antwort im Original.

    **Was diese Antwort bewusst nicht tut:** Sie mischt die LSN-Steuerkraft
    nicht mit ``council_tax_capacity`` (Datensatz 1106). Beide führen dieselben
    Beträge, aber unter einer um ein Jahr verschobenen Jahresangabe; welche
    stimmt, ist ungeklärt. Zusammengelegt ergäbe das eine Reihe, in der zwei
    verschiedene Jahre dasselbe zu meinen scheinen.
    """
    # Lokal importiert, damit dieser Endpunkt ein zusammenhängender Block am
    # Dateiende bleibt (mehrere Aufträge arbeiten parallel in dieser Datei) —
    # dieselbe Bauart wie `from council import herkunft as _h` im Store.
    import sqlite3

    from council import staedtevergleich as sv

    # Der Bundesvergleich und die Schulden der acht Städte haben eigene
    # Endpunkte (/budget/federal-comparison, /budget/debt-comparison) — andere
    # Kennzahlen, andere Einheiten; diese Antwort bleibt, was sie war.
    werte = [w for w in store.get_staedtevergleich() if w["series"] not in ("wegweiser", "regionalstatistik")]
    years: dict[str, list[int]] = {}
    for w in werte:
        years.setdefault(w["series"], [])
        if w["year"] not in years[w["series"]]:
            years[w["series"]].append(w["year"])
    for liste in years.values():
        liste.sort()

    staedte = [{
        "key": key,
        "name": name,
        "is_oldenburg": key == sv.OLDENBURG,
        # Unter 100.000 Einwohnern rechnet das NFAG die Steuerkraftmesszahl
        # mit anderen Nivellierungshebesätzen. Das gehört an den Wert, sonst
        # vergleicht die Seite still zwei Rechenvorschriften.
        "below_100k": key in sv.UNTER_100K,
    } for key, name in sv.KREISFREIE_STAEDTE.items()]

    beleg: dict = {"template_number": VERGLEICH_BELEG_VORLAGE,
                   "kvonr": VERGLEICH_BELEG_KVONR,
                   "template_url": _vorlage_url(VERGLEICH_BELEG_KVONR),
                   "decision_id": None, "title": None, "attachments": []}
    try:
        ids = store.find_decision_ids(template_number=VERGLEICH_BELEG_VORLAGE)
        beleg["decision_id"] = ids[0] if ids else None
        vorlage = store.get_vorlage_by_nr(VERGLEICH_BELEG_VORLAGE)
        if vorlage:
            beleg["title"] = vorlage.get("title")
        beleg["attachments"] = [
            {"document_id": a["document_id"], "label": a["label"],
             "url": a["url"], "is_motion": a.get("is_motion", 0)}
            for a in store.anlagen_for_vorlage_nr(VERGLEICH_BELEG_VORLAGE)]
    except sqlite3.OperationalError:
        # Eine Datenbank ohne Vorlagen-Bestand (etwa im Test) soll die Seite
        # nicht umbringen — der Erklärtext trägt auch ohne die Verweise.
        pass

    ids = sorted({w["herkunft_id"] for w in werte if w["herkunft_id"] is not None})
    return {
        "cities": staedte,
        "values": werte,
        "years": years,
        "citation": beleg,
        "provenance": {str(h["id"]): h for h in store.get_herkunft(ids)},
    }


@router.get("/budget/debt-comparison")
def haushalt_schuldenvergleich(
    store: CouncilStore = Depends(get_council_store),
) -> BudgetDebtComparison:
    """Die Schulden der acht kreisfreien Städte Niedersachsens — Kernhaushalt
    und die Einrichtungen, die ihnen ganz gehören (``council/regionalstatistik.py``).

    Je Jahr alle Städte alphabetisch, mit Beträgen und Werten je Einwohner*in.
    Kein Rang. Nur Jahre, in denen Oldenburgs Kernhaushalt zur eigenen
    Schuldenreihe passt, stehen im Bestand."""
    from council import regionalstatistik as rs

    werte = store.get_staedtevergleich(rs.SERIES)
    je: dict[tuple[int, str], dict] = {}
    for w in werte:
        je.setdefault((w["year"], w["key"]), {"city": w["city"]})[w["indicator"]] = w["value"]

    def pro_kopf(betrag: float | None, ew: float | None) -> float | None:
        return round(betrag / ew, 2) if betrag is not None and ew else None

    jahre: list[CityDebtYear] = []
    for jahr in sorted({j for j, _ in je}, reverse=True):
        staedte = [CityDebt(key=key, city=d["city"], is_oldenburg=key == rs.OLDENBURG,
                            population=d.get("population"), debt_core=d.get("debt_core"),
                            debt_entities=d.get("debt_entities"),
                            core_per_capita=pro_kopf(d.get("debt_core"), d.get("population")),
                            entities_per_capita=pro_kopf(d.get("debt_entities"), d.get("population")))
                   for (j, key), d in je.items() if j == jahr]
        jahre.append(CityDebtYear(year=jahr, cities=sorted(staedte, key=lambda c: c["city"])))
    ids = sorted({w["herkunft_id"] for w in werte if w["herkunft_id"] is not None})
    return BudgetDebtComparison(
        years=jahre, provenance=cast(Provenance, {str(h["id"]): h for h in store.get_herkunft(ids)}))


@router.get("/budget/federal-comparison")
def haushalt_bundesvergleich(
    store: CouncilStore = Depends(get_council_store),
) -> BudgetFederalComparison:
    """Oldenburg im Bundesvergleich (``council/bundesvergleich.py``).

    Je Kennzahl und Jahr die Städte der Vergleichsgruppe mit ihrem Wert und die
    Kennwerte der Verteilung (Spannweite, Quartile, Median) — gerechnet hier,
    damit Web und App dieselben Zahlen zeigen. KEIN RANG: Die Antwort nennt
    keinen Platz, und die Seite zeichnet keinen.

    Nur Jahre, in denen Oldenburgs Wert die Probe gegen die eigenen Reihen
    bestanden hat, stehen im Bestand."""
    from council import bundesvergleich as bv

    werte = [w for w in store.get_staedtevergleich(bv.SERIES)
             if not bv.is_missing(w["indicator"], w["value"])]
    ew = {(w["key"], w["year"]): w["value"] for w in werte if w["indicator"] == "population"}
    ol_key = next((w["key"] for w in werte if w["city"].startswith("Oldenburg (Oldenburg)")), None)
    indicators: list[FederalIndicator] = []
    for kennzahl, kopf in bv.INDIKATOREN.items():
        jahre: list[FederalYear] = []
        for jahr in sorted({w["year"] for w in werte if w["indicator"] == kennzahl}):
            staedte = [FederalCity(key=w["key"], city=w["city"], value=w["value"],
                                   population=ew.get((w["key"], jahr)),
                                   lower_saxony=w["key"][:2] == bv.LAND_NI,
                                   is_oldenburg=w["key"] == ol_key)
                       for w in werte if w["indicator"] == kennzahl and w["year"] == jahr]
            staedte.sort(key=lambda c: c["city"])
            ol = next((c["value"] for c in staedte if c["is_oldenburg"]), None)
            jahre.append(FederalYear(year=jahr, oldenburg=ol, cities=staedte,
                                     stats=cast(FederalStats, bv.kennwerte([c["value"] for c in staedte]))))
        indicators.append(FederalIndicator(key=kennzahl, label=kopf.split(" (")[0],
                                           unit="eur_je_ew", years=jahre))
    ids = sorted({w["herkunft_id"] for w in werte if w["herkunft_id"] is not None})
    return BudgetFederalComparison(
        indicators=indicators,
        group=FederalGroup(population_min=bv.EW_VON, population_max=bv.EW_BIS,
                           n=len({w["key"] for w in werte}),
                           lower_saxony=len({w["key"] for w in werte if w["key"][:2] == bv.LAND_NI})),
        provenance=cast(Provenance, {str(h["id"]): h for h in store.get_herkunft(ids)}),
    )


@router.get("/budget/assets")
def haushalt_gebaut(
    store: CouncilStore = Depends(get_council_store),
) -> BudgetFixedAssets:
    """Was die Stadt wirklich investiert hat — Tabellen 1107/1107-1 des
    Statistischen Jahrbuchs.

    Das **Ist** zu den Planzahlen von ``/haushalt/investitionen``. Beide
    Endpunkte bleiben getrennt, und zwar nicht aus Bequemlichkeit: Der Plan ist
    nach Teilhaushalten gegliedert, das Ist nach Auszahlungsarten und
    ausdrücklich auf die Kernverwaltung begrenzt. Kein Dokument stellt die
    beiden Summen nebeneinander; eine gemeinsame Antwort lüde dazu ein, sie
    voneinander abzuziehen und das Ergebnis „Umsetzungsquote" zu nennen — eine
    Zahl, die in keiner Quelle steht (``council/investitionen_ist.py``).

    ``accounting_system`` trennt die beiden Tabellen, und das ist die tragende Angabe
    dieser Antwort: Zum 01.01.2010 stellte die Stadt von kameraler auf
    doppische Buchführung um. Das Dokument trennt seine Reihen genau dort und
    begründet es in einer Fußnote. Wer über diesen Schnitt hinweg eine Linie
    zieht, behauptet eine Vergleichbarkeit, die die Quelle bestreitet.

    ``missing`` nennt die Jahre, die **innerhalb** einer Reihe fehlen, weil
    ihre Zeilensumme im Dokument selbst nicht aufgeht. Anders als bei den
    Schulden gibt es hier keine zweite, unabhängige Probe, die wenigstens die
    Summe trüge — also fällt der ganze Jahrgang, und die Oberfläche kann die
    Lücke **benennen**, statt sie als Null zu zeichnen oder still zu
    überspringen.

    Je Lücke steht dort neben dem Jahr die gemessene ``difference`` in Euro
    (Auszahlungsarten minus ausgewiesene Summe, vorzeichenbehaftet) — die
    Zahl, die der Ingest-Lauf beim Verwerfen gemessen hat
    (``council_investments_actual_rejected``). Sie ist der Unterschied
    zwischen „2019 fehlt" und „2019 fehlt, weil 1,3 Mio. € auseinanderlagen".
    ``null``, wo der Bestand keine Messung führt: ein Jahrgang, der vor dem
    Ausbau dieser Schicht verworfen wurde, oder eine Zeile, die sich gar
    nicht erst zerlegen ließ. Dann bleibt der Betrag auf der Seite weg — er
    wird nirgends geschätzt.
    """
    from council import anlagenspiegel as anlagenspiegel_mod
    from council import investitionen_ist as _ii

    series = store.get_investitionen_ist()
    anlagen = store.get_anlagenspiegel()
    gruppen = store.get_vermoegensgruppen()
    ids = sorted({z["herkunft_id"] for z in (*series, *anlagen, *gruppen)
                  if z["herkunft_id"] is not None})
    gemessen = {(v["accounting_system"], v["year"]): v.get("difference")
                for v in store.get_investitionen_ist_verworfen()}

    # Lücken je Regelwerk: Was zwischen dem ersten und dem letzten belegten
    # Jahrgang einer Reihe fehlt, fehlt nachweislich — dafür braucht es die
    # Spanne aus dem Titel nicht. (Fiele der JÜNGSTE angekündigte Jahrgang
    # durch, sähe man ihn hier nicht; das steht dann im Beleg-Messwert der
    # Herkunft, den derselbe Lauf schreibt.)
    fehlend: dict[str, list[dict]] = {}
    for accounting_system in _ii.REGELWERK:
        years = sorted(z["year"] for z in series if z["accounting_system"] == accounting_system)
        if len(years) < 2:
            continue
        luecke = [{"year": j, "difference": gemessen.get((accounting_system, j))}
                  for j in range(years[0], years[-1] + 1) if j not in set(years)]
        if luecke:
            fehlend[accounting_system] = luecke

    return {
        "series": series,
        "years": [z["year"] for z in series],
        "scope_note": _ii.ABGRENZUNG,
        # Wie die beiden Rechnungswesen heißen — damit die Beschriftung nicht
        # in zwei Sprachen existiert (dieselbe Entscheidung wie bei
        # `column_kinds` in /haushalt/schulden).
        "accounting_systems": [{"key": k, "title": t}
                       for k, t in _ii.REGELWERK.items()],
        "missing": fehlend,
        # DIE ANDERE HÄLFTE DER GESCHICHTE. Bis hierher zeigt die Seite, was
        # die Stadt gebaut hat. Der Anlagenspiegel zeigt, was daraus wurde —
        # und dass es trotzdem schrumpft: Was im Jahr zugeht, steht neben dem,
        # was im selben Jahr abgeschrieben wird.
        #
        # `groups` ist die Untergliederung des Infrastrukturvermögens
        # (Straßen, Brücken, Gleisanlagen). Sie steht in einer ANDEREN Tabelle
        # desselben Dokuments und gibt es erst ab 2022 — deshalb ein eigener
        # Block und keine Spalte: Wer sie als Teil der Reihe ausgäbe, machte
        # aus einer Quellenlücke eine Datenlücke.
        "fixed_assets": {
            "series": anlagen,
            "years": sorted({z["year"] for z in anlagen}),
            "groups": gruppen,
            "group_years": sorted({g["year"] for g in gruppen}),
            "probes": anlagenspiegel_mod.PROBEN,
        },
        "provenance": {str(h["id"]): h for h in store.get_herkunft(ids)},
    }


@router.get("/budget/balance-sheet")
def haushalt_bilanz(
    store: CouncilStore = Depends(get_council_store),
) -> BudgetBalanceSheet:
    """Die Bilanz der Stadt — Abschnitt 2.1 der Jahresabschlüsse.

    Die Gegenseite zu ``/haushalt/schulden``: nicht was die Stadt schuldet,
    sondern was sie **hat** und was davon schon vergeben ist.

    ``items`` ist eine flache Liste über alle Stichtage. **An ``role``
    hängen, nicht an ``nr``**: Die Gliederungsnummer der Bilanz ist bis 2020
    römisch, ab 2021 arabisch, und ab 2021 gibt es jede Nummer auf beiden
    Seiten — „1.1" ist auf der Aktivseite etwas anderes als auf der
    Passivseite. ``page`` (``aktiva``/``passiva``) und ``level`` (1 = die
    neun Hauptposten, aus denen die Bilanzsumme besteht) sind die stabilen
    Achsen.

    Zwei Rollen heißen fast gleich und meinen Verschiedenes — wer sie
    verwechselt, schreibt eine falsche Schlagzeile:

    * ``pensionen_gesamt`` — Bilanzposition 3.1 „Pensionsrückstellungen und
      ähnliche Verpflichtungen", **einschließlich Beihilfe** (31.12.2024:
      311,79 Mio. €),
    * ``pensionsrueckstellungen`` — Position 3.1.1, die Pensionen **allein**
      (266,26 Mio. €); der Rest ist ``beihilferueckstellungen`` (45,53).

    Die beiden ältesten Stichtage führen die Aufschlüsselung nicht — die
    Bilanz wies damals nur den Sammelposten aus. Sie fehlen dort schlicht;
    eine Anzeige zeigt die Lücke, statt sie zu füllen.

    ``explanations`` ist **keine Zugabe, sondern eine Auflage.** Die
    Schulden springen 2024 von 84,4 auf 207,1 Mio. €, und das ist kein
    Schuldenmachen, sondern eine Bilanzverlängerung aus dem Cash-Pooling
    (138,2 Mio. €, mit Gegenposten auf der Aktivseite). Der Anhang erklärt es
    unter ``role="liabilities"`` selbst. **Die Zahl darf ohne diesen Text nicht
    angezeigt werden** — dieselbe Bauart wie ``variance_reasons`` für die
    Ergebnisrechnung.
    """
    posten = store.get_bilanz()
    erlaeuterungen = store.get_bilanz_erlaeuterungen()
    ids = sorted({z["herkunft_id"] for z in posten + erlaeuterungen
                  if z["herkunft_id"] is not None})
    return {
        "years": store.bilanz_jahre(),
        "items": posten,
        "explanations": erlaeuterungen,
        "provenance": {str(h["id"]): h for h in store.get_herkunft(ids)},
    }


@router.get("/budget/liquidity")
def haushalt_liquiditaet(
    store: CouncilStore = Depends(get_council_store),
) -> BudgetLiquidity:
    """Der Liquiditätsstand — wie viel Geld die Stadt am Monatsende auf dem Konto hat.

    Aus den Grafiken, die die Verwaltung dem Finanzausschuss monatlich vorlegt
    (``council/liquidity.py``): je Monat der jüngste Beleg, ``confirmations``
    sagt, in wie vielen Grafiken der Wert steht, ``revised_from`` trägt den
    Wert, den eine spätere Grafik der Verwaltung ersetzt hat.

    - ``latest``: der jüngste Monat; ``last_12``: Tief und Hoch der letzten
      zwölf Monate; ``year_ends``: die Dezember-Stände — der Vergleich über
      Jahre, ohne die Saisonkurve.
    - ``coverage``: erster und letzter Monat und die fehlenden dazwischen.

    Der Stand ist ein KONTOSTAND, kein Vermögen und kein Haushaltsergebnis;
    er kann unter null liegen (Juli 2016: −7,6 Mio. €). Der Rahmen dafür
    steht in § 4 der Haushaltssatzung (Höchstbetrag der Liquiditätskredite,
    ``/budget``, ``budget_bylaw``).
    """
    reihe = store.get_liquidity()
    monate = [r["month"] for r in reihe]
    fehlend: list[str] = []
    if monate:
        j, m = int(monate[0][:4]), int(monate[0][5:7])
        vorhanden = set(monate)
        while f"{j:04d}-{m:02d}" <= monate[-1]:
            k = f"{j:04d}-{m:02d}"
            if k not in vorhanden:
                fehlend.append(k)
            m += 1
            if m > 12:
                m, j = 1, j + 1
    letzte12 = reihe[-12:]
    ids = sorted({r["herkunft_id"] for r in reihe if r.get("herkunft_id") is not None})
    return {
        "scope_note": ("Kontostand der Stadt am Monatsende laut der Grafik, die die Verwaltung dem "
                       "Ausschuss für Finanzen und Beteiligungen monatlich vorlegt — kein Vermögen, "
                       "kein Haushaltsergebnis. Kann unter null liegen; den Rahmen dafür setzt § 4 "
                       "der Haushaltssatzung (Höchstbetrag der Liquiditätskredite)."),
        "series": reihe,
        "latest": reihe[-1] if reihe else None,
        "last_12": {"months": len(letzte12),
                    "min": min(letzte12, key=lambda r: r["amount"]) if letzte12 else None,
                    "max": max(letzte12, key=lambda r: r["amount"]) if letzte12 else None},
        "year_ends": [r for r in reihe if r["month"].endswith("-12")],
        "coverage": {"from": monate[0] if monate else None, "to": monate[-1] if monate else None,
                     "missing": fehlend, "months": len(monate)},
        "provenance": {str(h["id"]): h for h in store.get_herkunft(ids)},
    }


@router.get("/budget/loans")
def haushalt_kredite(
    store: CouncilStore = Depends(get_council_store),
) -> BudgetLoans:
    """Kredite und Zinsen — die Unterrichtungen des Rates nach der Kreditrichtlinie.

    Die Schuldenseite sagt, wie hoch die Schulden sind; das hier sagt, zu
    welchen Bedingungen die Stadt und ihre Betriebe sich Geld leihen und
    umschulden (``council/loans.py``).

    - ``notices``: je Vorlage Berichtszeitraum, Zahl der Posten, Zinsersparnis
      der Umschuldung — auch die Berichte OHNE Vorgang (``none_reported``),
      damit die Reihe der Monate belegt ist und nicht nur leer.
    - ``items``: die Posten mit Art, Schuldner, Betrag, Zinssatz, Zinsbindung
      und Datum der Kreditentscheidung. ``borrower`` ist ``null`` bei den
      Umschuldungen der Grundgeschäfte, die Kernverwaltung UND Betriebe
      zugleich betreffen — die Vorlage nennt dort keinen.
    - ``rates``: die Posten mit gedrucktem Zinssatz, jüngste zuerst — die
      Antwort auf „zu welchem Zins leiht sich die Stadt Geld?".
    - ``refinancing_by_year``: Umschuldungsvolumen und -zahl je Jahr samt der
      Zinsersparnis, wo die Vorlage sie beziffert. Die Ersparnis ist die
      Angabe der Verwaltung gegenüber „herkömmlicher Kommunalkredit-
      finanzierung", keine Rechnung von uns. ACHTUNG beim Volumen: Die
      Kommunalkredite der Grundgeschäfte laufen in Dreimonats-Tranchen und
      werden JEDES QUARTAL neu ausgeschrieben (zum 16.02., 16.05., 16.08.,
      16.11.) — die Jahressumme zählt dasselbe Kapital viermal. Wer eine
      Zahl nennt, nimmt ``latest_refinancing``, nicht die Jahressumme.
    - ``latest_refinancing``: der jüngste Umschuldungs-Posten (Betrag, Zeitraum).
    - ``coverage``: erster und letzter Berichtsmonat und die Lücken dazwischen
      (2019–2021 fehlen im Bestand; die Unterrichtung in dieser Form gibt es
      seit 2022, davor Einzelberichte).

    Die Konditionen je Darlehen (Bank, Marge, Laufzeit) stehen in den Anlagen
    der Vorlagen und sind nicht im Bestand — ``scope_note`` sagt es.
    """
    from council import loans as _l

    notices = store.get_loan_notices()
    items = store.get_loan_items()
    rates = sorted((i for i in items if i.get("rate_pct") is not None),
                   key=lambda i: (i["period_from"], i["template_number"], i["seq"]), reverse=True)
    je_jahr: dict[int, dict] = {}
    for i in items:
        if i["kind"] not in ("refinancing", "prolongation"):
            continue
        j = je_jahr.setdefault(i["year"], {"year": i["year"], "amount": 0.0, "count": 0, "saving": 0.0,
                                           "saving_notices": 0})
        j["amount"] += i.get("amount") or 0
        j["count"] += 1
    for n in notices:
        if n.get("interest_saving") and n["year"] in je_jahr:
            je_jahr[n["year"]]["saving"] += n["interest_saving"]
            je_jahr[n["year"]]["saving_notices"] += 1
    monate = sorted({n["period_from"] for n in notices} | {n["period_to"] for n in notices})
    luecken: list[dict] = []
    if monate:
        # Lücken zwischen den belegten Monaten, in ganzen Jahren gezählt —
        # feiner wäre eine Behauptung über Monate, die die Quelle so nicht trägt.
        jahre = sorted({int(m[:4]) for m in monate})
        for a, b in zip(jahre, jahre[1:]):
            if b - a > 1:
                luecken.append({"from": a + 1, "to": b - 1})
    ids = sorted({z["herkunft_id"] for z in (*notices, *items) if z.get("herkunft_id") is not None})
    return {
        "scope_note": ("Stadt Oldenburg mit ihren Eigenbetrieben, wie die Verwaltung dem Rat "
                       "berichtet: Kreditaufnahmen, Umschuldungen und Prolongationen mit den "
                       "Angaben aus dem Vorlagentext. Die Konditionen je Darlehen (Bank, Marge, "
                       "Laufzeit) stehen in den Anlagen und sind nicht im Bestand."),
        "kind_names": _l.ART_NAMEN,
        "notices": notices,
        "items": items,
        "coverage": {"from": monate[0] if monate else None, "to": monate[-1] if monate else None,
                     "gaps": luecken, "notices": len(notices),
                     "none_reported": sum(1 for n in notices if n.get("none_reported"))},
        "rates": rates,
        "refinancing_by_year": [je_jahr[j] for j in sorted(je_jahr)],
        "latest_refinancing": next((i for i in sorted(items, key=lambda i: (i["period_from"], i["seq"]), reverse=True)
                                    if i["kind"] == "refinancing" and i.get("amount")), None),
        "provenance": {str(h["id"]): h for h in store.get_herkunft(ids)},
    }


@router.get("/budget/debt")
def haushalt_schulden(
    store: CouncilStore = Depends(get_council_store),
) -> BudgetDebt:
    """Der Schuldenstand der Stadt seit 1995 — Tabelle 1108 des Statistischen
    Jahrbuchs.

    ``scope_note`` ist kein Beiwerk, sondern die Bedingung dafür, dass die
    Zahlen etwas bedeuten: Bei Kommunalschulden gibt es zwei Werte, die beide
    „die Schulden der Stadt" heißen und sich um ein Vielfaches unterscheiden.
    Diese Reihe zählt die Stadt als **Rechtsträger** — Kernhaushalt und
    Eigenbetriebe, ohne die rechtlich selbstständigen Beteiligungen. Der Wert
    kommt aus ``council/schulden.py`` und nicht aus dem Frontend, damit beide
    Seiten dieselbe Auskunft geben.

    ``per_capita`` ist die Angabe **der Quelle**, nicht unsere Rechnung. Sie
    kommt so aus der Tabelle; dass sie zur Einwohnerzahl aus dem Open-Data-
    Datensatz passt, ist die Probe, die den Wert überhaupt hereingelassen hat
    (``herkunft[…].probes``).

    Wo ``breakdown_rejected`` gesetzt ist, fehlen die vier Artenspalten:
    Dort ergeben sie im Dokument selbst nicht die ausgewiesene Summe. Die
    Summe steht trotzdem — sie hängt an der unabhängigen Pro-Kopf-Probe. Die
    Oberfläche kann den fehlenden Balken damit **erklären**, statt ihn als
    Null zu zeichnen oder still zu überspringen.
    """
    from council import buergschaften as _b
    from council import integrierte_schulden as _i
    from council import schulden as _s

    zeilen = store.get_schulden()
    ids = sorted({z["herkunft_id"] for z in zeilen if z["herkunft_id"] is not None})

    # Was die Schulden im Jahr KOSTEN — Posten 17 der Ergebnisrechnung
    # („Zinsen und ähnliche Aufwendungen"), also Ist aus dem geprüften
    # Jahresabschluss, nicht aus dem Jahrbuch.
    #
    # Bewusst nur die Zinsen: Die TILGUNG steht im Finanzhaushalt und nicht in
    # der Ergebnisrechnung — sie mindert den Schuldenstand, ist aber kein
    # Aufwand. Beides in einer Zahl zusammenzuziehen wäre die häufigste
    # Verwechslung im Thema, und sie stünde in keinem Dokument.
    zins: list[dict] = []
    try:
        for year in store.ergebnisrechnung_jahre():
            for posten in store.get_ergebnisrechnung(year):
                if posten["nr"] != _s.POSTEN_ZINSAUFWAND:
                    continue
                # NUR die Gesamtrechnung (`sub_budget_no IS NULL`). Der Jahresabschluss
                # führt denselben Posten 17 noch einmal je Teilhaushalt; ohne
                # diesen Filter kämen je Jahr mehrere „Zinslasten" heraus, und
                # die Seite zeigte je nach Sortierung mal die Kernverwaltung,
                # mal einen einzelnen Teilhaushalt unter derselben Überschrift.
                if posten.get("sub_budget_no") is not None:
                    continue
                if posten.get("result") is None:
                    continue          # ein Jahrgang ohne Ist trägt hier nichts
                zins.append({
                    "year": year,
                    "expense": posten["result"],
                    "herkunft_id": posten.get("herkunft_id"),
                })
    except Exception:  # noqa: BLE001 — Zusatzangabe, nie Blocker für die Seite
        zins = []

    # Wofür die Stadt geradesteht — die zweite, größere Zahl auf dieser Seite.
    # Sie ist KEINE Schuld: 2024 stehen 220,3 Mio. € Bürgschaften 43,7 Mio. €
    # eigenen Geldschulden gegenüber, und die Stadt rechnet davon mit 1,3 Mio. €
    # Ausfall (Bilanzposten 3.7). Alle drei Zahlen reisen zusammen, weil jede
    # einzelne für sich irreführt: das Volumen als drohende Zahlung gelesen,
    # die Rückstellung als Gesamtrisiko.
    # Die dritte Schuldenzahl: was der ganze „Konzern Stadt" anteilig schuldet
    # (740,3 Mio. € zum 31.12.2024 gegen 294,9 Mio. € der Reihe oben). Sie
    # reist mit ihren beiden Warnsätzen, nicht ohne: Der größere Teil stammt
    # aus Beteiligungen unter 50 %, für die die Stadt nicht haftet, und eine
    # Zeitreihe daraus zu bauen verbietet die Quelle selbst.
    integriert = store.get_integrierte_schulden()
    juengste = integriert[-1] if integriert else None
    buerg = store.get_buergschaften()
    rueckstellung = store.get_bilanz_posten(_b.RUECKSTELLUNG_ROLLE) if buerg else []
    geldschulden = store.get_bilanz_posten(_b.GELDSCHULDEN_ROLLE) if buerg else []
    # Was die Haushaltspläne selbst erwarten (Anlage 003): der voraussichtliche
    # Stand zu Beginn des Planjahres, auch für die Eigenbetriebe, und die VE.
    plan = store.get_schulden_plan()
    ve = store.get_ve()
    ids = sorted(set(ids) | {z["herkunft_id"] for z in (*zins, *buerg, *integriert,
                                                        *rueckstellung, *geldschulden,
                                                        *plan, *ve)
                             if z.get("herkunft_id") is not None})

    return {
        "series": zeilen,
        "years": [z["year"] for z in zeilen],
        "scope_note": _s.ABGRENZUNG,
        # `exact` und `out_next_year` sind Angaben über den BELEG, nicht über
        # die Zahl: 2019/2020 stehen auf den Cent im Dokument, ab 2022 rundet
        # die Quelle selbst auf Zehntel-Millionen, und 2021 steht überhaupt
        # nur im Abschluss des Folgejahres. Wer alle sechs gleich formatiert,
        # behauptet eine Genauigkeit, die es für vier davon nicht gibt.
        "guarantees": {
            "series": buerg,
            "provision": rueckstellung,
            "financial_debt": geldschulden,
            "scope_note": _b.ABGRENZUNG,
            # Die Ratsbeschlüsse dahinter — als GESCHICHTE, nicht als Summe.
            # Unter den Vorlagen sind Verlängerungen und Anpassungen derselben
            # Bürgschaft; addiert zählte man dieselbe Zusage mehrfach. Was der
            # Bestand ist, sagt allein der Jahresabschluss (`series`).
            "templates": store.buergschafts_vorlagen(),
        },
        # Die dritte Zahl — nur der jüngste Stichtag, und ausdrücklich ohne
        # Reihe. `share_below_50` wird hier gerechnet und nicht im Frontend:
        # Er entscheidet, wie die Zahl gelesen werden darf, und er ändert sich
        # mit jeder Ausgabe.
        "integrated_debt": {
            "as_of_date": juengste,
            "share_below_50": _i.anteil_unter_50(juengste) if juengste else None,
            "scope_note": _i.scope_note(juengste),
            "no_series_note": _i.KEINE_REIHE,
        } if juengste else None,
        # Leer, solange kein Jahresabschluss eingelesen ist — die Seite lässt
        # den Block dann weg, statt eine Null zu zeigen.
        "interest_expense": zins,
        # Aus den Übersichten der Haushaltspläne (council/uebersichten.py):
        # `debt_plan` je Plan, Block und Schuldenart die beiden Stände in Euro,
        # `commitments` je Plan die Fälligkeiten seiner eigenen VE.
        "debt_plan": [{k: z[k] for k in ("budget_year", "entity", "code", "label",
                                        "start_prior", "start_expected", "herkunft_id")}
                      for z in plan],
        "commitments": [{k: z[k] for k in ("budget_year", "due_year", "amount", "herkunft_id")}
                        for z in ve],
        # Die Spaltenüberschriften der Quelle, in ihrer Reihenfolge — damit die
        # Legende nicht in zwei Sprachen existiert.
        "column_kinds": [{"field": field, "title": title}
                         for field, title in _s.SPALTEN[:4]],
        "provenance": {str(h["id"]): h for h in store.get_herkunft(ids)},
    }
