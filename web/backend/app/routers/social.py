"""Schnittstelle für den Social-Media-Bot (ratslotse-social, eigenes Repo).

Der Bot läuft auf einer anderen Maschine und baut aus diesen Daten die
Instagram-Karten: Lese-Endpunkte für Wochenvorschau, Tages-Sitzungen,
Fundstück und neue Beschlüsse, dazu ein Schreib-Endpunkt für die fertigen
Karten — weil Instagram Bilder **nur** von einer öffentlichen URL abholt
(``image_url`` ist laut Meta-Doku für Bilder Pflicht, der Direkt-Upload gilt
nur für Videos). Der Bot fragt hier alles ab, rendert lokal, und liefert die
JPEGs wieder hier ab, damit ratslotse.de sie ausliefert.

**Kein Konto, sondern ein fester Token.** Der Bot ist keine Person; ihm ein
Nutzerkonto zu geben hieße, ein Konto mit gültigem Passwort dauerhaft auf
einer zweiten Maschine zu lagern. Ohne ``SOCIAL_API_TOKEN`` sind beide
Endpunkte aus — eine Standard-Installation exponiert also nichts.

Der Schreib-Endpunkt ist die einzige Stelle im Projekt, an der von außen
Dateien entstehen, die öffentlich ausgeliefert werden. Entsprechend eng:
Dateinamen vergibt der Server, JPEG wird an den Magic Bytes geprüft (nicht
an der Endung), Größe und Anzahl sind gedeckelt, und das Zielverzeichnis
wird gegen den erlaubten Wurzelpfad aufgelöst.
"""
from __future__ import annotations

import hashlib
import hmac
import json
import logging
import re
import secrets
from datetime import date, timedelta
from pathlib import Path

from fastapi import APIRouter, Depends, HTTPException, Query, Request, UploadFile, status
from fastapi.responses import PlainTextResponse

from ..config import get_settings
from ..antworten import (Discovery, HighestDecisionId, InstagramSignal, MediaUpload, Ok,
                         SessionReportPart, SessionRow, SocialDecision, SocialReportEntry,
                         SocialReportText, SocialReportWording, SocialSessionReport, WeekPreview)
from ..deps import get_council_store

from council import session_highlight, session_report
from council.store import CouncilStore

router = APIRouter(prefix="/api/social", tags=["social"])

_log = logging.getLogger(__name__)

#: Ein Karussell trägt höchstens 10 Bilder — mehr braucht niemand hochladen.
MAX_BILDER = 10
#: 8 MiB je Bild. Unsere Karten wiegen rund 200 KiB; der Deckel ist die
#: Reißleine, keine Zielgröße.
MAX_BYTES = 8 * 1024 * 1024
#: JPEG beginnt mit FF D8 FF. Die Dateiendung sagt nichts — sie kommt vom
#: Aufrufer.
JPEG_MAGIC = b"\xff\xd8\xff"

_TAG_RE = re.compile(r"^\d{4}-\d{2}-\d{2}$")

#: Kennung eines Beitrags-Bildersatzes. Meist ein ISO-Datum („2026-08-24"),
#: aber der Bot legt auch „2026-08-24-fundstueck", „official_text-4711" oder
#: „stories-2026-08-24" ab. Kleinbuchstaben, Ziffern, Bindestrich — kein
#: Punkt und kein Schrägstrich, damit hier kein Pfad hineingeschmuggelt
#: werden kann.
_KENNUNG_RE = re.compile(r"^[a-z0-9][a-z0-9-]{0,63}$")


def bot_token(request: Request) -> str:
    """Prüft den Bot-Token. 404 statt 401, wenn die Schnittstelle aus ist —
    ein abgeschalteter Endpunkt soll sich nicht als vorhanden verraten."""
    settings = get_settings()
    erwartet = (settings.social_api_token or "").strip()
    if not erwartet:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "Nicht gefunden.")
    geliefert = (request.headers.get("X-Social-Token") or "").strip()
    # compare_digest: konstante Laufzeit, damit der Token nicht Zeichen für
    # Zeichen erraten werden kann.
    if not geliefert or not secrets.compare_digest(geliefert, erwartet):
        raise HTTPException(status.HTTP_401_UNAUTHORIZED, "Ungültiger Token.")
    return geliefert


@router.get("/week-preview", dependencies=[Depends(bot_token)])
def wochenvorschau(
    tage: int = 14,
    store: CouncilStore = Depends(get_council_store),
) -> WeekPreview:
    """Die Wochenvorschau, wie sie auf der Startseite steht — aber neutral.

    ``meine=None`` ist Absicht: Die Fassung im Dashboard hebt Punkte hervor,
    die zu den Themen des angemeldeten Kontos passen. Ein Instagram-Beitrag
    hat kein Konto und zeigt die Sicht für die ganze Stadt.

    ``upcoming`` trägt zusätzlich die terminierten Sitzungen ohne
    veröffentlichte Tagesordnung (``ksinr`` ist dann NULL). Das kommt aus
    ``upcoming_sessions`` statt aus eigenem SQL: Dort steht die kanonische
    Definition, welche Sitzung als „kommend" gilt, samt Entdopplung gegen
    gleichnamige Termine — für eine Vorschau ist gerade die Ratssitzung
    interessant, deren Tagesordnung noch aussteht.
    """
    tage = max(1, min(int(tage), 31))
    daten = store.wochenvorschau(tage=tage, max_punkte=40)
    bis = (date.today() + timedelta(days=tage)).isoformat()
    daten["upcoming"] = [s for s in store.upcoming_sessions(limit=100)
                         if s["session_date"] <= bis]
    return daten


@router.get("/sessions/{day}", dependencies=[Depends(bot_token)])
def sitzungen(day: str, store: CouncilStore = Depends(get_council_store)) -> list[SessionRow]:
    """Alle Sitzungen eines Kalendertags — Grundlage der Sitzungstag-Story."""
    if not _TAG_RE.match(day):
        raise HTTPException(status.HTTP_400_BAD_REQUEST,
                            "Tag muss ein ISO-Datum sein (JJJJ-MM-TT).")
    return store.sessions_on(day)


@router.get("/daily-find/{day}", dependencies=[Depends(bot_token)])
def fundstueck(day: str, store: CouncilStore = Depends(get_council_store)) -> Discovery | None:
    """Das vorgenerierte Fundstück des Tages, falls vorhanden."""
    if not _TAG_RE.match(day):
        raise HTTPException(status.HTTP_400_BAD_REQUEST,
                            "Tag muss ein ISO-Datum sein (JJJJ-MM-TT).")
    return store.get_fundstueck(day)


@router.get("/new-decisions", dependencies=[Depends(bot_token)])
def neue_beschluesse(
    seit_id: int,
    mindest_wichtig: int = 55,
    limit: int = 3,
    store: CouncilStore = Depends(get_council_store),
) -> list[SocialDecision]:
    """Neue, wichtige Beschlüsse seit einer ID — Kandidaten für
    „So wurde entschieden". Dieselbe Abfrage, die vorher direkt gegen die
    Datenbank lief (``ratslotse_social.quellen.neue_beschluesse``), nur
    jetzt hinter dem Token statt hinter einem lokalen DB-Pfad."""
    zeilen = [dict(r) for r in store._conn.execute(
        """SELECT d.id, d.title, d.official_text, d.outcome, d.vote,
                  d.simple_summary, d.importance, d.item_number,
                  cs.committee, cs.session_date
           FROM council_decisions d
           JOIN council_sessions cs ON cs.ksinr = d.ksinr
           WHERE d.id > ? AND d.kind = 'decision'
             AND d.outcome IN ('accepted', 'rejected')
             AND COALESCE(d.importance, 0) >= ?
           ORDER BY d.id""",
        (seit_id, mindest_wichtig))]
    for z in zeilen:
        z["votes"] = []
    ids = [z["id"] for z in zeilen]
    if ids:
        votes = store.decision_votes_for(ids)
        for z in zeilen:
            z["votes"] = votes.get(z["id"], [])
    return zeilen[:limit] if limit else zeilen


# Der Pfad trägt bewusst weiter „beschluss": Ihn ruft der Instagram-Bot aus
# einem ANDEREN Repo (ratslotse-social) über HTTP auf. Eine URL ist eine
# öffentliche Schnittstelle, kein Bezeichner — sie wandert bei einer
# Umbenennung nicht mit. `tests/test_api_vertrag.py` hält das fest.
@router.get("/highest-decision-id", dependencies=[Depends(bot_token)])
def hoechste_beschluss_id(store: CouncilStore = Depends(get_council_store)) -> HighestDecisionId:
    """Aktueller Zählerstand — der Startpunkt fürs erste Merken beim Bot,
    damit sein Ereignis-Cron nicht den gesamten Bestand als „neu" meldet."""
    value = store._conn.execute("SELECT MAX(id) FROM council_decisions").fetchone()[0]
    return {"highest_id": int(value or 0)}


@router.get("/session-report", dependencies=[Depends(bot_token)])
def sitzungsbericht(
    days: int = 5,
    store: CouncilStore = Depends(get_council_store),
) -> SocialSessionReport:
    """The evening report of the latest council session, for the carousel on
    Instagram: the layout of mail and card (``session_report.layout``) plus
    the rating of every item, the plain-language headlines of what was taken
    off the agenda, and the wording for Instagram where it passed its check
    (``council/session_instagram.py``).

    ``{"found": false}`` when no session of the last ``days`` days has a
    report. The endpoint publishes nothing: the bot makes a draft of it that a
    person has to release."""
    since = date.today() - timedelta(days=max(1, min(int(days), 60)))
    report = store.latest_session_report(since.isoformat())
    if not report:
        return {"found": False}
    ksinr = int(report["ksinr"])
    view = session_report.layout(report, store.agenda_items(ksinr), store.get_video_results(ksinr),
                                 store.live_agenda_changes(ksinr))
    if len(view["chosen"]) < session_highlight.MIN_POINTS:
        return {"found": False}
    impact = store.agenda_wichtigkeit(ksinr)
    headlines = store.agenda_social_headlines(ksinr)

    def parts(text: str) -> list[SessionReportPart]:
        return [{"text": p["text"], "party": p["party"]} for p in session_report.party_parts(text)]

    def entry(e: dict) -> SocialReportEntry:
        out: SocialReportEntry = {"item_number": e["item_number"], "label": e["label"],
                                  "parts": parts(e["text"]), "impact": impact.get(e["item_number"], 0)}
        if e.get("result"):
            out["result"] = e["result"]
        return out

    def own(c: dict | None) -> SocialReportText | None:
        return {"label": c["label"], "parts": parts(c["text"])} if c else None

    stored = report.get("instagram")
    wording: SocialReportWording | None = None
    # Written for another selection (an item left the public agenda since)?
    # Better the mail's texts than the wrong ones.
    if stored and len(stored["chosen"]) == len(view["chosen"]):
        wording = {"headline": stored["headline"], "chosen": [own(c) for c in stored["chosen"]]}
    return {
        "found": True, "ksinr": ksinr,
        "session": {"committee": report["committee"], "session_date": report["session_date"]},
        "headline": view["headline"],
        "chosen": [entry(e) for e in view["chosen"]], "more": [entry(e) for e in view["more"]],
        "off": [{"item_number": o["item_number"], "title": o["title"],
                 "headline": headlines.get(o["item_number"]), "change": o["change"]["change"],
                 "impact": impact.get(o["item_number"], 0)} for o in view["off"]],
        "instagram": wording,
    }


# ---- Instagram webhook: a doorbell, not a mailbox ----
#
# Meta reports every new comment here. Nothing of the report is stored or
# logged: it only changes the signal below, and the bot then reads the comments
# itself through the API, with all its checks. A lost report costs seconds —
# the bot keeps looking on its own.

#: Random per process, so that a restart (blue/green) also counts as a change
#: and no report gets lost in between.
_signal_start = secrets.token_hex(4)
_signal_count = 0


def _webhook_secrets() -> tuple[str, list[str]]:
    """Verify token and app secrets; 404 unless both are set."""
    settings = get_settings()
    token = settings.instagram_webhook_verify_token.strip()
    keys = [k for k in (k.strip() for k in settings.instagram_app_secrets.split(",")) if k]
    if not token or not keys:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "Nicht gefunden.")
    return token, keys


@router.get("/instagram/webhook", response_class=PlainTextResponse)
def instagram_webhook_verify(
    mode: str = Query("", alias="hub.mode", max_length=40),
    verify_token: str = Query("", alias="hub.verify_token", max_length=200),
    challenge: str = Query("", alias="hub.challenge", max_length=200),
) -> PlainTextResponse:
    """Meta's check when the address is entered: echo the challenge, but only
    to someone who knows our verify token."""
    token, _ = _webhook_secrets()
    if mode != "subscribe" or not hmac.compare_digest(verify_token.encode(), token.encode()):
        raise HTTPException(status.HTTP_403_FORBIDDEN, "Abgelehnt.")
    return PlainTextResponse(challenge)


@router.post("/instagram/webhook")
async def instagram_webhook(request: Request) -> Ok:
    """A signed report from Meta. Comments change the signal, anything else is
    accepted and ignored (Meta repeats a refused report for 36 hours)."""
    global _signal_count
    _, keys = _webhook_secrets()
    body = await request.body()
    given = request.headers.get("X-Hub-Signature-256", "").encode()
    if not any(hmac.compare_digest(
            given, b"sha256=" + hmac.new(k.encode(), body, hashlib.sha256).hexdigest().encode())
            for k in keys):
        # Worth a line: with the wrong secret the webhook would be silently dead.
        _log.warning("Instagram webhook: signature does not match any app secret")
        raise HTTPException(status.HTTP_403_FORBIDDEN, "Abgelehnt.")
    try:
        fields = [change["field"] for entry in json.loads(body)["entry"]
                  for change in entry.get("changes", [])]
    except (ValueError, KeyError, TypeError, AttributeError):
        raise HTTPException(status.HTTP_400_BAD_REQUEST, "Unlesbare Meldung.") from None
    if "comments" in fields:
        _signal_count += 1
        _log.info("Instagram webhook: new comment reported")
    return {"ok": True}


@router.get("/instagram/signal", dependencies=[Depends(bot_token)])
async def instagram_signal() -> InstagramSignal:
    """What the bot compares every few seconds while it answers comments."""
    return {"signal": f"{_signal_start}-{_signal_count}"}


def _zielverzeichnis(day: str) -> Path:
    settings = get_settings()
    wurzel = Path(settings.social_media_dir).resolve()
    ziel = (wurzel / day).resolve()
    # Gürtel und Hosenträger: ``day`` ist schon gegen ``_KENNUNG_RE``
    # geprüft, aber der Pfad wird trotzdem gegen die Wurzel aufgelöst.
    if wurzel not in ziel.parents and ziel != wurzel:
        raise HTTPException(status.HTTP_400_BAD_REQUEST, "Unzulässiger Pfad.")
    return ziel


@router.post("/media/{day}", dependencies=[Depends(bot_token)])
async def medien_ablegen(day: str, dateien: list[UploadFile]) -> MediaUpload:
    """Gerenderte Karten entgegennehmen und öffentlich ablegen.

    Gibt die URLs zurück, unter denen Instagram sie abholen kann. Ein
    zweiter Aufruf für denselben Tag ersetzt den Satz vollständig — der Bot
    rendert neu, wenn sich die Tagesordnung noch geändert hat.
    """
    if not _KENNUNG_RE.match(day):
        raise HTTPException(status.HTTP_400_BAD_REQUEST,
                            "Kennung: Kleinbuchstaben, Ziffern und Bindestriche.")
    if not dateien:
        raise HTTPException(status.HTTP_400_BAD_REQUEST, "Keine Datei empfangen.")
    if len(dateien) > MAX_BILDER:
        raise HTTPException(status.HTTP_400_BAD_REQUEST,
                            f"Höchstens {MAX_BILDER} Bilder je Beitrag.")

    inhalte: list[bytes] = []
    for datei in dateien:
        roh = await datei.read(MAX_BYTES + 1)
        if len(roh) > MAX_BYTES:
            raise HTTPException(status.HTTP_413_REQUEST_ENTITY_TOO_LARGE,
                                f"Bild größer als {MAX_BYTES // 1024 // 1024} MiB.")
        if not roh.startswith(JPEG_MAGIC):
            raise HTTPException(status.HTTP_415_UNSUPPORTED_MEDIA_TYPE,
                                "Nur JPEG — Instagram nimmt nichts anderes.")
        inhalte.append(roh)

    ziel = _zielverzeichnis(day)
    ziel.mkdir(parents=True, exist_ok=True)
    # Alte Fassung desselben Tages wegräumen, damit kein Bild aus einem
    # früheren Lauf im Karussell landet.
    for alt in ziel.glob("*.jpg"):
        alt.unlink()

    settings = get_settings()
    urls = []
    for i, roh in enumerate(inhalte, start=1):
        # Den Namen vergibt der Server. Der Aufrufer bestimmt nur den Inhalt.
        name = f"{day}-{i:02d}.jpg"
        (ziel / name).write_bytes(roh)
        urls.append(f"{settings.social_media_base_url.rstrip('/')}/{day}/{name}")

    _log.info("Social-Medien abgelegt: %s (%d Bilder)", day, len(urls))
    return {"day": day, "count": len(urls), "urls": urls}
