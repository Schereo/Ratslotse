"""Oldenburg-Quiz: Gebiets-Katalog, Runden, Auswertung, Bewertung, Statistik.

Fragen liegen in council.sqlite (generiert), Punkte/Bewertungen in ratslotse.sqlite
(pro Konto). Der Router nutzt daher beide Stores. Wahlbereiche sind ein
View auf ihre Stadtteile (keine eigenen Fragen) — der Filter expandiert sie.
"""
from __future__ import annotations

import random
from datetime import datetime, timedelta
from typing import cast

from fastapi import APIRouter, Depends, HTTPException, Query, Request, status

from council import geo, places, quiz_formats, quiz_pins
from council.store import CouncilStore
from kern.store import Store

from ..antworten import (Ok, OkWithId, QuizAreas, QuizBlitzResult, QuizDailyRound, QuizDayCompleted, QuizDuel,
                         QuizDuelCreated, QuizFlagged, QuizJoker, QuizPinResult, QuizPinRound,
                         QuizMapResult, QuizMapRound, QuizOwnQuestions, QuizResult, QuizRound,
                         QuizScore)
from ..clients import is_app_client
from ..deps import get_council_store, get_store, require_active, require_admin
from ..schemas import (QuizAnswerIn, QuizBlitzIn, QuizDailyIn, QuizDuelDoneIn, QuizDuelIn, QuizJokerIn, QuizMapIn,
                       QuizPinIn, QuizRateIn,
                       UserQuizAnswerIn, UserQuizQuestionIn)

router = APIRouter(prefix="/api/quiz", tags=["quiz"])

CATEGORIES = ["history", "places", "people", "council_politics", "estimation"]
_POINTS = {"easy": 1, "medium": 2, "hard": 3}
DAILY_N = 5
MAP_POINTS = 2  # feste Punkte je richtig verorteten Stadtteil
#: Ab so vielen anderen Mitspielenden zeigt die Auflösung, wie sie lagen.
#: Darunter sagt eine Quote nichts („100 % lagen richtig" heißt: eine Person).
OTHERS_MIN = 5
#: Stufen der Fortschrittskarte: (ab beantwortet, ab Quote, Wort). Die oberste
#: ist dieselbe Schwelle wie das „Kenner"-Abzeichen in ``_badges``.
DISTRICT_LEVELS = [(5, 0.8, "gemeistert"), (3, 0.5, "vertraut"), (1, 0.0, "entdeckt")]
#: Dieselbe Karte für alle (Plan Q11): Stufe nach der Trefferquote aller
#: Mitspielenden — erst ab so vielen Antworten je Ortsbereich, darunter sagt
#: eine Quote nichts und verriete bei zwei Leuten, wie jemand gespielt hat.
ALL_MIN_ANSWERS = 20
ALL_LEVELS = [(0.75, "gut bekannt"), (0.5, "bekannt"), (0.0, "wenig bekannt")]
ALL_NONE = "zu wenige Antworten"
#: Die Wörter je Stufe 0–3, damit Web und App dieselbe Legende zeigen.
LEGEND = {"mine": ["unentdeckt", "entdeckt", "vertraut", "gemeistert"],
          "all": [ALL_NONE, "wenig bekannt", "bekannt", "gut bekannt"]}
_ALL_CACHE: dict = {"at": 0.0, "value": None}


def _today() -> str:
    return datetime.utcnow().strftime("%Y-%m-%d")


def _badges(stats: dict, streak: int, theme_labels: dict[str, str]) -> list[dict]:
    """Abzeichen aus dem Fortschritt ableiten: Punkte-Meilensteine, Serien und
    Gebiets-„Kenner" (≥5 Fragen mit ≥80 % Trefferquote)."""
    out: list[dict] = []
    pts = stats["total"]["points"]
    if pts >= 250:
        out.append({"key": "punkte", "label": "250 Punkte", "tier": "gold"})
    elif pts >= 100:
        out.append({"key": "punkte", "label": "100 Punkte", "tier": "silber"})
    elif pts >= 25:
        out.append({"key": "punkte", "label": "25 Punkte", "tier": "bronze"})
    if streak >= 7:
        out.append({"key": "serie", "label": "7-Tage-Serie", "tier": "gold"})
    elif streak >= 3:
        out.append({"key": "serie", "label": "3-Tage-Serie", "tier": "silber"})
    for a in stats["by_area"]:
        if a["answered"] >= 5 and a["correct"] / a["answered"] >= 0.8:
            name = theme_labels.get(a["area_key"], a["area_key"]) if a["area_type"] == "topic" else a["area_key"]
            out.append({"key": f"kenner:{a['area_type']}:{a['area_key']}",
                        "label": f"{name}-Kenner", "tier": "bronze"})
    return out


def _ortsbereich_of(key: str, council: CouncilStore, ob: set[str]) -> str | None:
    """Der Ortsbereich, zu dem ein Quiz-Gebiet gehört — Unterorte wie das
    Eversten Holz zählen für Eversten, sonst blieben sie auf der Karte
    unsichtbar."""
    place = council.resolve_place(key)
    seen: set[str] = set()
    while place and place.id not in seen:
        if place.name in ob:
            return place.name
        seen.add(place.id)
        place = council.resolve_place(place.parent_ids[0]) if place.parent_ids else None
    return key if key in ob else None


def _district_progress(by_area: list[dict], council: CouncilStore) -> list[dict]:
    """Alle Ortsbereiche mit Stufe 0–3 — auch die unentdeckten, sonst kann die
    Karte nicht zeigen, was noch fehlt."""
    names = geo.ortsbereiche()
    ob = set(names)
    agg = {n: [0, 0] for n in names}
    for a in by_area:
        if a["area_type"] != "district":
            continue
        name = _ortsbereich_of(a["area_key"], council, ob)
        if name:
            agg[name][0] += a["answered"]
            agg[name][1] += a["correct"]
    out = []
    for name in sorted(names):
        answered, correct = agg[name]
        level, label = 0, "unentdeckt"
        for i, (min_n, min_q, word) in enumerate(DISTRICT_LEVELS):
            if answered >= min_n and correct / answered >= min_q:
                level, label = len(DISTRICT_LEVELS) - i, word
                break
        out.append({"district": name, "answered": answered, "correct": correct,
                    "level": level, "level_label": label})
    return out


def _district_all(store: Store, council: CouncilStore) -> list[dict]:
    """Die Karte aller: je Ortsbereich die Trefferquote aller Mitspielenden,
    zehn Minuten zwischengespeichert (die Summe läuft über alle Antworten)."""
    import time
    if _ALL_CACHE["value"] is not None and time.time() - _ALL_CACHE["at"] < 600:
        return _ALL_CACHE["value"]
    names = geo.ortsbereiche()
    ob = set(names)
    agg = {n: [0, 0] for n in names}
    for a in store.quiz_area_totals():
        if a["area_type"] != "district":
            continue
        name = _ortsbereich_of(a["area_key"], council, ob)
        if name:
            agg[name][0] += a["answered"]
            agg[name][1] += a["correct"]
    out = []
    for name in sorted(names):
        answered, correct = agg[name]
        level, label = 0, ALL_NONE
        if answered >= ALL_MIN_ANSWERS:
            for i, (min_q, word) in enumerate(ALL_LEVELS):
                if correct / answered >= min_q:
                    level, label = len(ALL_LEVELS) - i, word
                    break
        # Unter der Schwelle keine Zahlen — nur „zu wenige Antworten".
        out.append({"district": name, "answered": answered if level else 0,
                    "correct": correct if level else 0, "level": level, "level_label": label})
    _ALL_CACHE.update(at=time.time(), value=out)
    return out


def _expand(areas: list[str], council: CouncilStore) -> list[tuple[str, str]]:
    """„type:key"-Strings in (area_type, area_key)-Paare; Wahlbereiche auf ihre
    Stadtteile aufgelöst."""
    out: list[tuple[str, str]] = []
    for a in areas:
        typ, _, key = a.partition(":")
        if typ == "electoral_district" and key.isdigit():
            out += [("district", n) for n in geo.ortsbereiche_im_wahlbereich(int(key))]
        elif typ == "district" and (place := council.resolve_place(key)):
            out.append((typ, place.name))
        elif typ == "topic" and key:
            out.append((typ, key))
    # dedup, Reihenfolge egal
    return list(dict.fromkeys(out))


@router.get("/areas")
def areas(user: dict = Depends(require_active),
          store: Store = Depends(get_store),
          council: CouncilStore = Depends(get_council_store)) -> QuizAreas:
    """Katalog: Wahlbereiche, Ortsbereiche, Themen — je mit Fragenzahl und meinen
    Punkten. Leere Gebiete (noch keine Fragen) werden weggelassen."""
    counts = council.quiz_area_counts()          # {(type, key): n}
    points = store.quiz_points_by_area(user["id"])  # {(type, key): points}

    districts = []
    for place in council.all_places():
        n = counts.get(("district", place.name), 0)
        if n:
            districts.append({
                "key": place.name,
                "place_id": place.id,
                "label": place.name,
                "kind": place.kind,
                "kind_label": places.kind_label(place.kind),
                "aliases": list(place.aliases),
                "parent_ids": list(place.parent_ids),
                "electoral_districts": list(place.electoral_districts),
                "questions": n,
                "points": points.get(("district", place.name), 0),
            })
    wahlbereiche = []
    for wb in geo.WAHLBEREICHE:
        members = geo.ortsbereiche_im_wahlbereich(wb)
        n = sum(counts.get(("district", m), 0) for m in members)
        if n:
            wahlbereiche.append({"key": str(wb), "label": f"Wahlbereich {wb}", "districts": members,
                                 "questions": n,
                                 "points": sum(points.get(("district", m), 0) for m in members)})
    themen = []
    for t in council.quiz_themes():
        # RL-U13: Themen mit Entity-Geo ihrem Stadtteil zuordnen (Punkt-in-
        # Polygon) — das Setup gruppiert danach in „In deiner Auswahl" /
        # „Stadtweit" / „Außerhalb". Ohne Geo (oder außerhalb) = stadtweit.
        st = (geo.ortsbereich_for(t["lat"], t["lon"])
              if t.get("lat") is not None and t.get("lon") is not None else None)
        themen.append({"key": t["area_key"], "label": t["label"], "district": st,
                       "questions": counts.get(("topic", t["area_key"]), 0),
                       "points": points.get(("topic", t["area_key"]), 0)})
    return {"electoral_districts": wahlbereiche, "districts": districts, "topics": themen,
            "categories": CATEGORIES}


@router.get("/round")
def round_(request: Request,
           areas: str = Query(..., description="komma-separiert, z. B. electoral_district:3,district:Osternburg"),
           categories: str = "", n: int = Query(10, ge=1, le=30),
           user: dict = Depends(require_active),
           store: Store = Depends(get_store),
           council: CouncilStore = Depends(get_council_store)) -> QuizRound:
    """Eine Runde Fragen — bevorzugt noch nicht beantwortete, OHNE Lösung."""
    pairs = _expand([a for a in areas.split(",") if a.strip()], council)
    if not pairs:
        raise HTTPException(status.HTTP_400_BAD_REQUEST, "Kein gültiges Gebiet gewählt.")
    cats = [c for c in categories.split(",") if c in CATEGORIES]
    questions = council.pick_quiz_questions(
        pairs, cats or None, store.quiz_answered_ids(user["id"]), n,
        web=not is_app_client(request))
    return {"questions": questions}


def _estimate_score(guess: float, actual: float | None, diff_points: int,
                    unit: str | None = None, span: float | None = None) -> tuple[bool, int]:
    """Schätzfrage: Punkte nach relativer Nähe. ≤5 % → voll, ≤15 % → 2/3,
    ≤30 % → 1/3, sonst 0. „Richtig" = innerhalb 15 %.

    A calendar year is measured against the slider's ``span`` instead: relative
    to 1976 even a guess thirty years off is under two percent, so until
    12/2026 every slider position of every year question was right."""
    if actual is None:
        return False, 0
    base = span if span and span > 0 and _is_year(unit, actual) else max(abs(actual), 1.0)
    err = abs(guess - actual) / base
    frac = 1.0 if err <= 0.05 else 0.66 if err <= 0.15 else 0.33 if err <= 0.30 else 0.0
    return err <= 0.15, round(diff_points * frac)


def _span(q: dict) -> float | None:
    lo, hi = q.get("range_min"), q.get("range_max")
    return hi - lo if lo is not None and hi is not None else None


def _joker_remove(question_id: int, owner_id: int, options: int, correct_index: int) -> list[int]:
    """Zwei falsche Antworten — je Frage und Konto immer dieselben, damit ein
    zweiter Aufruf nicht zwei andere streicht (und so die Lösung verrät)."""
    wrong = [i for i in range(options) if i != correct_index]
    return sorted(random.Random(f"{question_id}:{owner_id}").sample(wrong, 2))


@router.post("/joker")
def joker(payload: QuizJokerIn,
          user: dict = Depends(require_active),
          council: CouncilStore = Depends(get_council_store)) -> QuizJoker:
    """50:50: zwei falsche Antworten streichen. Kostet die Hälfte der Punkte —
    das rechnet ``/answer`` mit ``joker: true``."""
    q = council.get_quiz_question(payload.question_id)
    if not q:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "Frage nicht gefunden.")
    if q.get("qtype") in ("estimate", "order") or len(q.get("options") or []) < 4:
        raise HTTPException(status.HTTP_400_BAD_REQUEST, "Für diese Frage gibt es keinen Joker.")
    return {"remove": _joker_remove(q["id"], user["id"], len(q["options"]), q["correct_index"])}


@router.post("/answer")
def answer(payload: QuizAnswerIn,
           user: dict = Depends(require_active),
           store: Store = Depends(get_store),
           council: CouncilStore = Depends(get_council_store)) -> QuizResult:
    """Antwort auswerten, Punkte buchen, Lösung + Erklärung + Quelle zurückgeben.
    Multiple Choice über selected_index, Schätzfrage über value (Slider)."""
    q = council.get_quiz_question(payload.question_id)
    if not q:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "Frage nicht gefunden.")
    diff_pts = _POINTS.get(q["difficulty"], 1)
    # „Mehr dazu": ausführliche Erklärung, Locator-Karte, Bild (mit Bildnachweis).
    resp = {"explanation": q.get("explanation"),
            "source_type": q.get("source_type"), "source_ref": q.get("source_ref"),
            "detail": q.get("detail"), "topic": q.get("topic"),
            "map": q.get("map"), "image": q.get("image"), "chart": q.get("chart")}
    if q.get("qtype") == "order":
        guess = payload.order
        if not guess or sorted(guess) != list(range(len(q["options"]))):
            raise HTTPException(status.HTTP_400_BAD_REQUEST, "Bitte alle vier in eine Reihenfolge bringen.")
        right = quiz_formats.correct_order(q["options"], q["chart"])
        dist = quiz_formats.order_distance(guess, right)
        pts = {0: 3, 1: 2, 2: 1}.get(dist, 0)
        correct = dist == 0
        resp.update({"correct": correct, "correct_index": -1, "points": pts, "correct_order": right})
    elif q.get("qtype") == "estimate":
        if payload.value is None:
            raise HTTPException(status.HTTP_400_BAD_REQUEST, "Schätzwert fehlt.")
        correct, pts = _estimate_score(payload.value, q.get("answer_value"), diff_pts,
                                       q.get("unit"), _span(q))
        resp.update({"correct": correct, "correct_index": -1, "points": pts,
                     "answer_value": q.get("answer_value"), "unit": q.get("unit")})
    else:
        correct = payload.selected_index == q["correct_index"]
        pts = diff_pts if correct else 0
        if payload.joker and len(q.get("options") or []) >= 4:
            pts = -(-pts // 2)  # halbe Punkte, aufgerundet
        resp.update({"correct": correct, "correct_index": q["correct_index"], "points": pts})
    # Vor dem Buchen gezählt und ohne die eigene Antwort: „wie lagen die anderen?"
    players, ok = store.quiz_others_result(q["id"], user["id"])
    if players >= OTHERS_MIN:
        resp["others"] = {"players": players, "correct_pct": round(100 * ok / players)}
    store.record_quiz_answer(user["id"], q["id"], q["area_type"], q["area_key"],
                             q["category"], correct, pts)
    return resp


@router.post("/rate")
def rate(payload: QuizRateIn,
         user: dict = Depends(require_active),
         store: Store = Depends(get_store),
         council: CouncilStore = Depends(get_council_store)) -> Ok:
    """Frage bewerten (Qualitäts-Feedback). Idempotent (eine Wertung je Nutzer)."""
    if not council.get_quiz_question(payload.question_id):
        raise HTTPException(status.HTTP_404_NOT_FOUND, "Frage nicht gefunden.")
    store.rate_quiz_question(user["id"], payload.question_id, payload.verdict, payload.comment)
    return {"ok": True}


@router.get("/review")
def review(request: Request, n: int = Query(10, ge=1, le=30),
           user: dict = Depends(require_active),
           store: Store = Depends(get_store),
           council: CouncilStore = Depends(get_council_store)) -> QuizRound:
    """„Meine Fehler" — zuletzt falsch beantwortete Fragen zum Wiederholen
    (spaced repetition). Richtig beantwortet fliegt eine Frage aus dem Stapel."""
    ids = store.quiz_wrong_question_ids(user["id"])
    return {"questions": council.pick_quiz_questions_by_ids(ids, n, web=not is_app_client(request))}


@router.get("/daily")
def daily(user: dict = Depends(require_active),
          store: Store = Depends(get_store),
          council: CouncilStore = Depends(get_council_store)) -> QuizDailyRound:
    """Die heutige Tages-Challenge (5 Fragen, für alle gleich) + mein Ergebnis,
    falls ich sie heute schon gespielt habe."""
    day = _today()
    done = store.quiz_daily_result(user["id"], day)
    questions = [] if done else council.daily_quiz_questions(day, DAILY_N)
    return {"day": day, "done": done, "questions": questions,
            "answered": store.quiz_answers_of_day(user["id"], day, [q["id"] for q in questions])}


def _share_text(day: str, results: list[bool], base_url: str) -> str:
    """Das Teil-Raster der Tages-Challenge — wie bei Wordle ein Kästchen je
    Frage, ohne die Fragen zu verraten. Die Emoji stehen NUR im geteilten
    Text; im UI gilt „kein Emoji" (DESIGNSPRACHE § 8)."""
    y, m, d = day.split("-")
    grid = "".join("🟩" if ok else "🟥" for ok in results)
    host = base_url.removeprefix("https://").removeprefix("http://").rstrip("/")
    return f"Ratslotse-Quiz {int(d):02d}.{int(m):02d}.\n{grid}  {sum(results)} von {len(results)}\n{host}/quiz"


@router.post("/daily/complete")
def daily_complete(payload: QuizDailyIn,
                   user: dict = Depends(require_active),
                   store: Store = Depends(get_store)) -> QuizDayCompleted:
    """Tages-Challenge abschließen (Einzelantworten liefen bereits über /answer;
    hier nur Abschluss festhalten für „heute erledigt" + Serie)."""
    day = _today()
    store.record_quiz_daily(user["id"], day, payload.correct, payload.total, payload.points)
    out: dict = {"ok": True, "day": day, "streak": store.quiz_streak(user["id"])}
    if payload.results:
        from ..config import get_settings
        out["share_text"] = _share_text(day, payload.results, get_settings().app_base_url)
    return out


@router.get("/blitz-round")
def blitz_round(n: int = Query(30, ge=5, le=40),
                _user: dict = Depends(require_active),
                council: CouncilStore = Depends(get_council_store)) -> QuizRound:
    """Blitzrunde (Plan Q6): schnelle Fragen für 60 Sekunden, ohne Lösung.
    Ausgewertet wird jede wie immer über ``/answer``."""
    return cast(QuizRound, {"questions": council.pick_blitz_questions(n)})


@router.post("/blitz/complete")
def blitz_complete(payload: QuizBlitzIn,
                   user: dict = Depends(require_active),
                   store: Store = Depends(get_store)) -> QuizBlitzResult:
    """Einen Blitz-Lauf abschließen — bucht nur die Bestmarke."""
    if payload.correct > payload.answered:
        raise HTTPException(status.HTTP_400_BAD_REQUEST, "Mehr richtige als beantwortete Fragen.")
    return cast(QuizBlitzResult, store.record_quiz_blitz(user["id"], _today(), payload.correct, payload.answered))


@router.get("/pin-round")
def pin_round(n: int = Query(5, ge=1, le=10),
              _user: dict = Depends(require_active),
              council: CouncilStore = Depends(get_council_store)) -> QuizPinRound:
    """„Wo liegt das?" (Plan Q7): n Orte zum Verorten, ohne Lage."""
    return cast(QuizPinRound, {"questions": quiz_pins.round_(council, n)})


@router.post("/pin-answer")
def pin_answer(payload: QuizPinIn,
               user: dict = Depends(require_active),
               store: Store = Depends(get_store),
               council: CouncilStore = Depends(get_council_store)) -> QuizPinResult:
    """Den Pin werten: Entfernung zur Geometrie des Orts, Punkte in Stufen.
    Gebucht wie das Karten-Quiz (``question_id = 0``) auf den Ortsbereich des
    Orts — so zählt es auf die Stadtkarte."""
    rows = council.quiz_pin_rows(0, slug=payload.slug)
    found = quiz_pins.candidates_from(rows)
    if not found:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "Ort nicht gefunden.")
    place = found[0]
    dist = quiz_pins.distance_m(place["geometry"], payload.lat, payload.lon)
    if dist is None:
        raise HTTPException(status.HTTP_400_BAD_REQUEST, "Für diesen Ort gibt es keine Lage.")
    pts = quiz_pins.points_for(dist)
    district = geo.ortsbereich_for(place["lat"], place["lon"])
    if district:
        store.record_quiz_answer(user["id"], 0, "district", district, "places", pts >= 2, pts)
    return {"distance_m": int(round(dist)), "distance_label": quiz_pins.describe(dist),
            "points": pts, "name": place["name"], "geojson": place["geometry"],
            "lat": place["lat"], "lon": place["lon"]}


#: So lange gilt ein Duell-Link.
DUEL_DAYS = 14


def _duel_view(duel: dict, user_id: int, council: CouncilStore) -> QuizDuel:
    mine = duel["owner_id"] == user_id
    played = mine or any(p["owner_id"] == user_id for p in duel["players"])
    by_id = {q["id"]: q for q in council.pick_quiz_questions_by_ids(duel["question_ids"], 10)}
    questions = [by_id[i] for i in duel["question_ids"] if i in by_id]   # die Reihenfolge des Duells
    return cast(QuizDuel, {
        "code": duel["code"], "owner_name": duel["owner_name"] or "Jemand",
        "owner_correct": duel["owner_correct"], "total": len(duel["question_ids"]),
        "mine": mine, "played": played, "questions": questions,
        "players": [{"name": p["display_name"] or "Jemand", "correct": p["correct"],
                     "me": p["owner_id"] == user_id} for p in duel["players"]] if played else [],
    })


def _live_duel(code: str, store: Store) -> dict:
    duel = store.quiz_duel(code)
    if not duel or datetime.fromisoformat(duel["created_at"]) < datetime.utcnow() - timedelta(days=DUEL_DAYS):
        raise HTTPException(status.HTTP_404_NOT_FOUND, "Dieses Duell gibt es nicht (mehr).")
    return duel


@router.post("/duel")
def duel_create(payload: QuizDuelIn,
                user: dict = Depends(require_active),
                store: Store = Depends(get_store),
                council: CouncilStore = Depends(get_council_store)) -> QuizDuelCreated:
    """Eine gespielte Runde als Herausforderung (Plan Q9). Nur aktive Fragen."""
    ids = list(dict.fromkeys(payload.question_ids))
    if len(council.pick_quiz_questions_by_ids(ids, 10)) != len(ids):
        raise HTTPException(status.HTTP_400_BAD_REQUEST, "Nicht alle Fragen gibt es noch.")
    if payload.correct > len(ids):
        raise HTTPException(status.HTTP_400_BAD_REQUEST, "Mehr richtige als Fragen.")
    return {"code": store.create_quiz_duel(user["id"], ids, payload.correct)}


@router.get("/duel/{code}")
def duel_get(code: str,
             user: dict = Depends(require_active),
             store: Store = Depends(get_store),
             council: CouncilStore = Depends(get_council_store)) -> QuizDuel:
    return _duel_view(_live_duel(code, store), user["id"], council)


@router.post("/duel/{code}/complete")
def duel_complete(code: str, payload: QuizDuelDoneIn,
                  user: dict = Depends(require_active),
                  store: Store = Depends(get_store),
                  council: CouncilStore = Depends(get_council_store)) -> QuizDuel:
    duel = _live_duel(code, store)
    if duel["owner_id"] != user["id"]:
        store.record_quiz_duel_play(code, user["id"], min(payload.correct, len(duel["question_ids"])))
    return _duel_view(store.quiz_duel(code) or duel, user["id"], council)


@router.get("/map-round")
def map_round(n: int = Query(5, ge=1, le=15), _user: dict = Depends(require_active)) -> QuizMapRound:
    """Karten-Quiz: n zufällige Stadtteile zum Verorten. Deterministisch aus der
    Geografie (kein LLM, keine DB) — die Karte selbst ist die Antwortfläche."""
    names = geo.ortsbereiche()
    random.shuffle(names)
    return {"questions": [{"target": t, "question": f"Wo liegt {t}?"} for t in names[:n]]}


@router.post("/map-answer")
def map_answer(payload: QuizMapIn,
               user: dict = Depends(require_active),
               store: Store = Depends(get_store)) -> QuizMapResult:
    """Karten-Antwort auswerten: richtig, wenn der angeklickte Stadtteil der
    gefragte ist. Zählt (wie andere Antworten) auf den Stadtteil-Fortschritt."""
    target = places.resolve(payload.target)
    clicked = places.resolve(payload.clicked)
    if not target:
        raise HTTPException(status.HTTP_400_BAD_REQUEST, "Unbekannter Ortsbereich.")
    correct = clicked == target
    pts = MAP_POINTS if correct else 0
    # question_id=0 = Karten-Frage (keine DB-Frage); fliegt aus dem „Meine
    # Fehler"-Stapel (quiz_wrong_question_ids filtert question_id > 0).
    store.record_quiz_answer(user["id"], 0, "district", target.name, "places", correct, pts)
    return {"correct": correct, "target": target.name, "points": pts}


# ---- Eigene Fragen (RL-U14): privat je Konto, üben ohne Punkte ----

MAX_OWN_QUESTIONS = 200  # Schutz gegen Massen-Anlage; großzügig für echte Nutzung


YEAR_UNITS = {"jahr", "jahre"}   # vom Menschen getippte Einheit, kein Bezeichner
YEAR_SPAN = 50  # ± Jahre um eine Jahreszahl (zentriertes Fenster)


def _is_year(unit: str | None, value: float) -> bool:
    """Jahreszahl (Kalenderjahr): Einheit Jahr/Jahre UND >= 100 — kleine Werte
    („5 Jahre" = Dauer) bleiben beim Standard-Bereich."""
    return (unit or "").strip().lower() in YEAR_UNITS and abs(value) >= 100


def _auto_range(value: float, unit: str | None = None) -> tuple[float, float]:
    """Slider-Grenzen aus der Antwort ableiten. Standard: 0 bis ~2× der Zahl,
    auf zwei signifikante Stellen gerundet — die richtige Zahl liegt so nie am
    Rand. Bei Jahreszahlen stattdessen ein enges, zentriertes Fenster (±50
    Jahre), damit der Slider Jahre sinnvoll auflöst statt von 0 bis ~4000 zu
    spannen."""
    import math
    if _is_year(unit, value):
        v = round(value)
        return float(max(0, v - YEAR_SPAN)), float(v + YEAR_SPAN)
    hi = max(abs(value) * 2, 1.0)
    step = 10 ** max(0, int(math.floor(math.log10(hi))) - 1)
    hi = round(hi / step) * step
    return 0.0, float(max(hi, abs(value) + step))


def _validate_own(payload: UserQuizQuestionIn, council: CouncilStore) -> dict:
    if payload.category not in CATEGORIES:
        raise HTTPException(status.HTTP_400_BAD_REQUEST, "Unbekannte Kategorie.")
    raw_place = (payload.district or "").strip() or None
    place = council.resolve_place(raw_place)
    if raw_place is not None and not place:
        raise HTTPException(status.HTTP_400_BAD_REQUEST, "Unbekannter Ortsbereich.")
    st = place.name if place else None
    base = {"question": payload.question.strip(), "district": st,
            "category": payload.category,
            "explanation": (payload.explanation or "").strip() or None}
    if payload.category == "estimation":
        if payload.answer_value is None:
            raise HTTPException(status.HTTP_400_BAD_REQUEST, "Bitte die richtige Zahl angeben.")
        lo, hi = payload.range_min, payload.range_max
        if lo is None or hi is None:
            lo, hi = _auto_range(payload.answer_value, payload.unit)
        if hi <= lo or not (lo <= payload.answer_value <= hi):
            raise HTTPException(status.HTTP_400_BAD_REQUEST,
                                "Der Slider-Bereich muss die richtige Zahl umschließen.")
        return {**base, "qtype": "estimate", "options": [], "correct_index": 0,
                "answer_value": payload.answer_value,
                "unit": (payload.unit or "").strip() or None,
                "range_min": lo, "range_max": hi}
    opts = [o.strip() for o in payload.options if o.strip()]
    if len(opts) < 2:
        raise HTTPException(status.HTTP_400_BAD_REQUEST, "Mindestens zwei Antworten angeben.")
    if payload.correct_index >= len(opts):
        raise HTTPException(status.HTTP_400_BAD_REQUEST, "Die richtige Antwort fehlt.")
    return {**base, "qtype": "mc", "options": opts, "correct_index": payload.correct_index}


@router.get("/own")
def own_list(user: dict = Depends(require_active),
             store: Store = Depends(get_store)) -> QuizOwnQuestions:
    return {"questions": store.list_user_quiz_questions(user["id"])}


@router.post("/own")
def own_create(payload: UserQuizQuestionIn,
               user: dict = Depends(require_active),
               store: Store = Depends(get_store),
               council: CouncilStore = Depends(get_council_store)) -> OkWithId:
    if len(store.list_user_quiz_questions(user["id"])) >= MAX_OWN_QUESTIONS:
        raise HTTPException(status.HTTP_400_BAD_REQUEST,
                            f"Maximal {MAX_OWN_QUESTIONS} eigene Fragen möglich.")
    qid = store.save_user_quiz_question(user["id"], _validate_own(payload, council))
    return {"ok": True, "id": qid}


@router.put("/own/{question_id}")
def own_update(question_id: int, payload: UserQuizQuestionIn,
               user: dict = Depends(require_active),
               store: Store = Depends(get_store),
               council: CouncilStore = Depends(get_council_store)) -> OkWithId:
    if store.save_user_quiz_question(user["id"], _validate_own(payload, council), question_id) is None:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "Frage nicht gefunden.")
    return {"ok": True, "id": question_id}


@router.delete("/own/{question_id}")
def own_delete(question_id: int,
               user: dict = Depends(require_active),
               store: Store = Depends(get_store)) -> Ok:
    if not store.delete_user_quiz_question(user["id"], question_id):
        raise HTTPException(status.HTTP_404_NOT_FOUND, "Frage nicht gefunden.")
    return {"ok": True}


@router.get("/own/round")
def own_round(n: int = Query(10, ge=1, le=30),
              user: dict = Depends(require_active),
              store: Store = Depends(get_store)) -> QuizRound:
    """Übungsrunde aus den eigenen Fragen — OHNE Lösung im Payload, geformt wie
    normale Quizfragen, damit die Spiel-Ansicht sie unverändert rendert."""
    out = []
    for q in store.user_quiz_round(user["id"], n):
        item = {"id": q["id"], "area_type": "eigene",
                "area_key": q["district"] or "Stadtweit",
                "category": q["category"], "difficulty": "medium",
                "question": q["question"], "options": q["options"], "qtype": q["qtype"]}
        if q["qtype"] == "estimate":  # ohne answer_value — die Lösung kommt erst beim Auswerten
            item["unit"] = q["unit"]
            item["range_min"] = q["range_min"]
            item["range_max"] = q["range_max"]
        out.append(item)
    return {"questions": out}


@router.post("/own/answer")
def own_answer(payload: UserQuizAnswerIn,
               user: dict = Depends(require_active),
               store: Store = Depends(get_store)) -> QuizResult:
    """Übungs-Antwort auswerten: Lösung + Erklärung zurück, Übungs-Zähler
    fortschreiben — bewusst KEINE Punkte, keine Statistik, keine Abzeichen
    (sonst könnte man sich Punkte selbst schreiben)."""
    q = store.get_user_quiz_question(user["id"], payload.question_id)
    if not q:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "Frage nicht gefunden.")
    resp = {"points": 0, "explanation": q.get("explanation"),
            "source_type": None, "source_ref": None}
    if q["qtype"] == "estimate":
        if payload.value is None:
            raise HTTPException(status.HTTP_400_BAD_REQUEST, "Schätzwert fehlt.")
        correct, _ = _estimate_score(payload.value, q["answer_value"], 1, q["unit"], _span(q))
        resp.update({"correct": correct, "correct_index": -1,
                     "answer_value": q["answer_value"], "unit": q["unit"]})
    else:
        if payload.selected_index is None:
            raise HTTPException(status.HTTP_400_BAD_REQUEST, "Antwort fehlt.")
        correct = payload.selected_index == q["correct_index"]
        resp.update({"correct": correct, "correct_index": q["correct_index"]})
    store.record_user_quiz_practice(user["id"], payload.question_id, correct)
    return resp


@router.get("/stats")
def stats(request: Request,
          user: dict = Depends(require_active),
          store: Store = Depends(get_store),
          council: CouncilStore = Depends(get_council_store)) -> QuizScore:
    """Fortschritt je Gebiet + Gesamt, plus Serie, Abzeichen, „Meine Fehler"-Zahl
    und ob die heutige Challenge erledigt ist — Grundlage des Dashboards."""
    s = store.quiz_stats(user["id"])
    streak = store.quiz_streak(user["id"])
    theme_labels = {t["area_key"]: t["label"] for t in council.quiz_themes()}
    # Counted the way /review deals them out, or the button offers a round that stays empty.
    s["wrong"] = len(council.playable_quiz_rows(store.quiz_wrong_question_ids(user["id"]),
                                                web=not is_app_client(request)))
    s["streak"] = streak
    s["badges"] = _badges(s, streak, theme_labels)
    s["daily_done"] = store.quiz_daily_result(user["id"], _today()) is not None
    s["districts"] = _district_progress(s["by_area"], council)
    s["districts_all"] = _district_all(store, council)
    s["district_legend"] = LEGEND
    s["blitz_best"] = store.quiz_blitz_best(user["id"])
    return s


# ---- Admin: schlecht bewertete Fragen sichten & ausmustern ----
admin_router = APIRouter(prefix="/api/admin/quiz", tags=["admin"])


@admin_router.get("/flagged")
def flagged(_user: dict = Depends(require_admin),
            store: Store = Depends(get_store),
            council: CouncilStore = Depends(get_council_store)) -> QuizFlagged:
    """Fragen mit Schlecht-Bewertungen (schlechteste zuerst), mit Fragentext."""
    flags = store.quiz_flagged_questions(min_bad=1)
    by_id = {q["id"]: q for q in council.quiz_questions_by_ids([f["question_id"] for f in flags])}
    out = []
    for f in flags:
        q = by_id.get(f["question_id"])
        if q:
            out.append({**f, "question": q["question"], "area_type": q["area_type"],
                        "area_key": q["area_key"], "options": q["options"],
                        "correct_index": q["correct_index"]})
    return {"flagged": out}


@admin_router.post("/{question_id}/retire")
def retire(question_id: int, _user: dict = Depends(require_admin),
           council: CouncilStore = Depends(get_council_store)) -> Ok:
    council.retire_quiz_question(question_id)
    return {"ok": True}
