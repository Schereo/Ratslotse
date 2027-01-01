"""FastAPI application entry point."""
from __future__ import annotations

import ctypes
import logging
import os
import sys
import time
import urllib.error
import urllib.request
import warnings
from contextlib import asynccontextmanager

from fastapi import FastAPI, Request, status
from fastapi.exceptions import RequestValidationError
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import JSONResponse
from fastapi.staticfiles import StaticFiles
from starlette.background import BackgroundTask
from starlette.concurrency import run_in_threadpool
from uvicorn.middleware.proxy_headers import ProxyHeadersMiddleware

from pathlib import Path

from kern import person_lock
from kern.maintenance import WartungAktiv

from .antworten import Health, Ready
from .body_limit import AnfrageGroesseBegrenzen
from .config import get_settings
from .schemas import AppConfigOut, AppElectionOut
from .routers import today, account, admin, auth, auth_apple, auth_passkey, benchmarks, bookmarks, notes, shared_notes, council, districts, fact_check, feedback, follow, kommunalwahl, news, onboarding, plans, push, quiz, social, topics, badges, calendar, mcp, mcp_oauth, tippspiel, tools, unsubscribe, wahlabend
from .session import KeinCacheMitSitzung, SitzungsVerlaengerung
from . import person_gate, system_monitor

logger = logging.getLogger("ratslotse.web.main")


def _warn_if_admin_bootstrap_pending() -> None:
    """Best-effort-Hinweis: Das Konto zu ``WEB_ADMIN_EMAIL`` existiert, ist aber
    kein Admin.

    Adminrechte bekommt diese Adresse erst mit der E-Mail-Bestätigung. Ohne
    ``RESEND_API_KEY`` gibt es keinen Bestätigungslink — dann bleibt nur
    ``scripts/grant_admin.py``, und das darf niemand still übersehen.

    Rein informativ: Fehler (fehlende, gesperrte oder unlesbare DB) werden
    geschluckt, der Start darf daran nie scheitern.
    """
    try:
        settings = get_settings()
        configured = (settings.web_admin_email or "").strip().lower()
        if not configured:
            return
        from kern.store import Store

        store = Store(settings.ratslotse_db, einmal=True)
        try:
            users = store.list_web_users()
        finally:
            store.close()
        konto = next(
            (u for u in users if str(u.get("email") or "").strip().lower() == configured), None
        )
        if konto is None or "admin" in (konto.get("roles") or []):
            return
        logger.warning(
            "WEB_ADMIN_EMAIL %s hat ein Konto, aber keine Adminrechte. Sie werden erst mit "
            "der E-Mail-Bestätigung vergeben; ohne RESEND_API_KEY gibt es dafür keinen Link. "
            "Dann von Hand: .venv/bin/python scripts/grant_admin.py %s",
            configured, configured,
        )
    except Exception:  # noqa: BLE001 — reiner Hinweis, darf den Start nie blockieren
        pass


def _startup_checks() -> None:
    s = get_settings()
    if s.web_jwt_secret == "dev-insecure-change-me":
        if s.cookie_secure:
            raise RuntimeError(
                "WEB_JWT_SECRET ist noch der unsichere Default-Wert. "
                "Setze WEB_JWT_SECRET in der .env auf ein zufälliges Geheimnis."
            )
        warnings.warn(
            "WEB_JWT_SECRET ist noch der unsichere Default-Wert – nur für lokale Entwicklung akzeptabel.",
            stacklevel=1,
        )


def _person_lock_check() -> None:
    """Whom not to show (``kern/person_lock.py``): with an unreadable list the
    service does not start, nor — on a server — when the data know of a lock
    and no list is configured. Locally that is the usual case: a snapshot of
    the data comes without the list."""
    if locked := person_lock.check():
        logging.getLogger("uvicorn.error").info("Personensperre: %d aktiv", locked)
    if person_lock.list_path() is not None:
        return
    from council.person_lock_apply import known_locks
    from council.store import CouncilStore
    try:
        store = CouncilStore(get_settings().council_db, einmal=True)
        try:
            known = known_locks(store._conn)  # noqa: SLF001
        finally:
            store.close()
    except Exception:  # noqa: BLE001 — z. B. hinter der Wartungsbarriere; der nächtliche Lauf prüft es auch
        return
    if known:
        text = (f"{len(known)} Personensperre(n) in den Daten, aber {person_lock.ENV} ist nicht gesetzt: "
                "Diese Personen wären sichtbar.")
        if get_settings().cookie_secure:
            raise person_lock.LockListError(text)
        logger.warning(text)


def _warm_models() -> None:
    """Warm the embedding + reranker models in a background thread, so the first
    Q&A request after a restart isn't degraded — a cold reranker load makes
    hybrid_search fall back to the weaker vector-only order. Best-effort: if
    fastembed/the model is missing, Q&A simply uses its fallback path."""
    import threading

    def _load() -> None:
        warmup_ok = False
        ml_ready = False
        warmup_error: str | None = None
        emb_mod: object | None = None
        try:
            from council import ml_client

            ml_configured = bool(ml_client.configured_url())
            if ml_configured:
                ml_health: dict[str, object] | None = None
                for attempt in range(5):
                    ml_health = ml_client.remote_health()
                    if ml_health and ml_health.get("ok"):
                        break
                    if attempt < 4:
                        time.sleep(1.5)
                ml_ready = bool(ml_health and ml_health.get("ok"))
            else:
                ml_ready = True

            if ml_configured and not ml_ready:
                warmup_error = "ml_unavailable"
                logger.warning(
                    "Modell-Warmup übersprungen: konfigurierter ML-Dienst nicht bereit; "
                    "lokaler Fallback wird nicht geladen."
                )
            else:
                from council import embeddings as emb
                from council.store import CouncilStore

                emb_mod = emb
                # Ein hybrid_search wärmt ALLES auf dem Frage-Pfad: Embedder,
                # Beschluss- und Vorlagen-Chunk-Matrix (kamen vorher erst bei der
                # ersten Frage aus SQLite) sowie den FTS-Zugriff; rerank() den
                # Cross-Encoder.
                store = CouncilStore(get_settings().council_db, einmal=True)
                try:
                    emb.hybrid_search(store, "warmup", "warmup", top_k=1, pool=2)
                    # Die Zusatzkanäle haben EIGENE Matrizen (Presse, 42k
                    # Wortbeiträge, Anlagen), die hybrid_search nicht anfasst —
                    # ungewärmt zahlt sie die erste Frage nach jedem Deploy.
                    for laden in (emb.search_presse, emb.search_wortbeitraege):
                        try:
                            laden(store, "warmup", "warmup")
                        except Exception as exc:  # noqa: BLE001 — Kanal fehlt/leer: egal
                            logger.debug("Warmup-Zusatzkanal %s übersprungen: %s", laden.__name__, exc)
                finally:
                    store.close()
                from council import vector_mmap

                for cache_attr, mat_idx in (
                    ("_matrix_cache", 2),
                    ("_vorlage_matrix_cache", 3),
                    ("_presse_matrix_cache", 3),
                    ("_anlage_matrix_cache", 3),
                    ("_wb_matrix_cache", 2),
                ):
                    cached = getattr(emb, cache_attr, None)
                    if cached is not None and len(cached) > mat_idx:
                        vector_mmap.prefault(cached[mat_idx])
                        if mat_idx == 3:
                            vector_mmap.prefault(cached[2])
                emb.rerank("warmup", [(0, "warmup")])
                if ml_configured:
                    post_health = ml_client.remote_health()
                    ml_ready = bool(post_health and post_health.get("ok"))
                warmup_ok = True
        except Exception as exc:  # noqa: BLE001
            warmup_error = type(exc).__name__
            logger.warning("Modell-Warmup fehlgeschlagen (%s): %s", warmup_error, exc)
        finally:
            if emb_mod is None:
                emb_mod = sys.modules.get("council.embeddings")
            local_fallback_loaded = bool(
                emb_mod is not None
                and (
                    getattr(emb_mod, "_model", None) is not None
                    or getattr(emb_mod, "_reranker", None) is not None
                )
            )
            system_monitor.record_warmup_result(
                ok=warmup_ok,
                ml_ready=ml_ready,
                local_fallback_loaded=local_fallback_loaded,
                error=warmup_error,
            )
            if sys.platform == "linux":
                try:
                    from council import ml_client

                    if ml_client.configured_url():
                        ctypes.CDLL("libc.so.6").malloc_trim(0)
                except Exception:  # noqa: BLE001
                    pass
            system_monitor.notify_warmup_done()

    system_monitor.notify_warmup_started()
    threading.Thread(target=_load, daemon=True).start()


def _deep_jobs_aufraeumen() -> None:
    """„Gründliche Recherche"-Jobs, die laut DB noch laufen, sind nach einem
    Neustart tot (ihr Thread starb mit dem alten Prozess) → als Fehler
    markieren, damit der Client „Fortsetzen" anbietet statt ewig zu warten."""
    try:
        from kern.store import Store

        store = Store(get_settings().ratslotse_db, einmal=True)
        try:
            if _andere_farbe_laeuft():
                # Blau/Grün: Die laufenden Jobs gehören der Farbe, die gerade
                # noch ausliefert — ihre Threads leben. Sie markiert sie beim
                # eigenen Stopp selbst (_eigene_recherchen_beenden).
                logger.info("Andere Farbe läuft noch — ihre Recherchen bleiben unberührt")
            else:
                n = store.deep_jobs_verwaiste_beenden()
                if n:
                    logger.warning("%d verwaiste Recherche-Jobs als Fehler markiert", n)
            # Speicherfrist der Recherchen ohne Einwilligung — täglich macht
            # das scripts/speicherfristen.py, hier zusätzlich bei jedem Start,
            # damit die Frist auch ohne eingerichtete crontab-Zeile greift.
            n = store.deep_jobs_frist_abgelaufen()
            if n:
                logger.info("%d Recherchen nach Ablauf der Speicherfrist gelöscht", n)
            n = store.qa_answer_records_expired()
            if n:
                logger.info("%d Kopien von Antworten nach Ablauf der Speicherfrist gelöscht", n)
        finally:
            store.close()
    except Exception:  # noqa: BLE001 — Aufräumen darf den Start nie verhindern
        pass


def _andere_farbe_laeuft() -> bool:
    """Blau/Grün (deploy/blaugruen/README.md): Antwortet die API der anderen
    Farbe? Dann startet dieser Prozess gerade NEBEN ihr (Deploy), und ihre
    Recherchen laufen noch. Ohne Farbe (lokal, Tests) gibt es keine andere."""
    andere = os.environ.get("RATSLOTSE_ANDERE_API")
    if not andere:
        return False
    try:
        with urllib.request.urlopen(f"{andere}/api/health", timeout=2):
            return True
    except urllib.error.HTTPError:
        return True  # antwortet, nur nicht mit 200 — sie läuft
    except Exception:  # noqa: BLE001 — keine Antwort heißt: läuft nicht
        return False


def _eigene_recherchen_beenden() -> None:
    """Beim Stoppen: die Recherchen DIESES Prozesses ehrlich als Fehler
    markieren; ihre Threads sterben gleich mit ihm. Bisher genügte dafür der
    nächste Start (_deep_jobs_aufraeumen). Bei Blau/Grün läuft der nächste
    Prozess aber schon und lässt fremde Jobs in Ruhe — ohne diesen Schritt
    blieben sie für immer auf „läuft"."""
    from . import deepresearch

    ids = deepresearch.laufende_ids()
    if not ids:
        return
    try:
        from kern.store import Store

        store = Store(get_settings().ratslotse_db, einmal=True)
        try:
            n = store.deep_jobs_als_fehler(ids)
        finally:
            store.close()
        if n:
            logger.warning("%d laufende Recherche-Jobs beim Stoppen als Fehler markiert", n)
    except Exception:  # noqa: BLE001 — z. B. hinter der Wartungsbarriere; dann räumt der nächste Start
        pass


@asynccontextmanager
async def lifespan(app: FastAPI):  # noqa: ANN001
    _startup_checks()
    _person_lock_check()
    logging.getLogger("uvicorn.access").addFilter(person_gate.PathFilter())
    _warn_if_admin_bootstrap_pending()
    _deep_jobs_aufraeumen()
    from kern import features as schalter
    logging.getLogger("uvicorn.error").info("%s", schalter.rollout_log_line())
    _warm_models()
    system_monitor.start()
    yield
    system_monitor.stop()
    _eigene_recherchen_beenden()


settings = get_settings()

# Expose the interactive API docs only outside production. cookie_secure is our
# prod signal (True in prod, False for local/test HTTP) — there's no reason to
# advertise the full schema + endpoints publicly.
_expose_docs = not settings.cookie_secure

app = FastAPI(
    title="Ratslotse",
    description="Lokale Nachrichten und Ratsinformationen für Oldenburg.",
    version="1.0.0",
    lifespan=lifespan,
    docs_url="/docs" if _expose_docs else None,
    redoc_url="/redoc" if _expose_docs else None,
    openapi_url="/openapi.json" if _expose_docs else None,
)

# Only trust proxy headers forwarded from localhost (nginx/gunicorn on the same host).
app.add_middleware(ProxyHeadersMiddleware, trusted_hosts=["127.0.0.1", "::1"])

# Stille Sitzungsverlängerung: Wer die Seite benutzt, bleibt angemeldet.
app.add_middleware(SitzungsVerlaengerung)

# Persönliche Antworten landen in keinem Client-Zwischenspeicher.
app.add_middleware(KeinCacheMitSitzung)

# Übergroße Anfragen abweisen, bevor FastAPI den Rumpf einliest oder JSON parst.
app.add_middleware(AnfrageGroesseBegrenzen)

app.add_middleware(
    CORSMiddleware,
    allow_origins=settings.cors_origin_list,
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)

# Rohe ASGI-Telemetrie außen um alle HTTP-Anfragen (ohne SSE-Pufferung).
app.add_middleware(system_monitor.AnfrageMessung)

app.include_router(auth.router)
app.include_router(auth_apple.router)
app.include_router(auth_passkey.router)
app.include_router(auth_passkey.account_router)
app.include_router(account.router)
app.include_router(council.router)
app.include_router(plans.router)
app.include_router(districts.router)
app.include_router(districts.admin_router)
app.include_router(bookmarks.router)
app.include_router(notes.router)
app.include_router(shared_notes.router)
app.include_router(shared_notes.invites_router)
app.include_router(today.router)
app.include_router(topics.router)
app.include_router(topics.sub_router)
app.include_router(follow.router)
app.include_router(admin.router)
app.include_router(benchmarks.router)
app.include_router(fact_check.router)
app.include_router(feedback.router)
app.include_router(feedback.client_errors_router)
app.include_router(feedback.page_views_router)
app.include_router(feedback.activity_router)
app.include_router(news.router)
app.include_router(news.admin_router)
app.include_router(onboarding.router)
app.include_router(quiz.router)
app.include_router(quiz.admin_router)
app.include_router(push.router)
app.include_router(badges.router)
app.include_router(kommunalwahl.router)
app.include_router(social.router)
app.include_router(calendar.router)
app.include_router(wahlabend.router)
app.include_router(tippspiel.router)
app.include_router(mcp.router)
app.include_router(mcp_oauth.router)
app.include_router(tools.router)
app.include_router(unsubscribe.router)

# Die abgelegten Social-Bilder öffentlich ausliefern — Instagram holt sie
# selbst, also darf hier kein Token davor.
#
# Sie liegen bewusst NICHT im public/ des Frontends: Next.js liest dieses
# Verzeichnis beim BUILD und liefert später hinzugefügte Dateien nie aus. Der
# Upload lief, die Datei lag auf der Platte, und die URL gab trotzdem 404
# (19.08.26). Hier hängt die Auslieferung an derselben Anfrage wie das
# Ablegen — was der Bot hochlädt, ist damit sofort abrufbar.
_medien = get_settings().social_media_dir
if _medien:
    _pfad = Path(_medien)
    _pfad.mkdir(parents=True, exist_ok=True)
    app.mount("/api/social-media", StaticFiles(directory=_pfad), name="social-media")


@app.exception_handler(Exception)
async def unbehandelter_fehler(request: Request, exc: Exception) -> JSONResponse:
    """Jeder 500er wird festgehalten — und beim ERSTEN Mal gemeldet.

    **Die Lücke, die das schließt.** Ein Cron-Absturz meldet sich per Mail
    (``run_guarded``) und steht in ``job_runs``. Ein Fehler im Web-Request ging
    bis 09/2026 ins ``journalctl`` und sonst nirgendwohin: Wer nicht zufällig
    auf dem Server nachsah, erfuhr nie davon. Ein Nutzer sah einen 500er, und
    niemand wusste es.

    **Gruppiert, nicht protokolliert.** Gleiche Fehler fallen über ihren
    Fingerabdruck zusammen (``kern/fehler.py``); ein Ausfall erzeugt EINE Zeile
    mit hohem Zähler statt tausend Zeilen. Gemeldet wird nur die erste
    Begegnung — sonst flutete derselbe Ausfall das Postfach, und die eine
    wichtige Mail ginge darin unter.

    **Die Meldung fährt NACH der Antwort** (``BackgroundTask``): Der Versand
    geht über das Netz, und ein Nutzer soll nicht darauf warten, dass wir
    unsere Mail loswerden.

    **Der Traceback bleibt im Log.** Ohne das ``logger.exception`` hier ginge
    er verloren — bisher schrieb ihn Starlettes Standard-Handler, und den
    ersetzen wir gerade.

    **Der Sammler darf die Antwort nie mit umbringen.** Jeder Schritt ist
    einzeln abgesichert; im schlimmsten Fall gibt es den 500er wie vorher, nur
    ohne Eintrag.
    """
    logger.exception("Unbehandelter Fehler bei %s %s", request.method, request.url.path)

    # Der Weg selbst steht in `fehlersammler.py` — dort benutzt ihn auch ein
    # Strom, dessen Fehler diesen Handler nie erreicht (Lottis Fenster).
    from .fehlersammler import sammeln

    route = getattr(request.scope.get("route"), "path", None)
    # Im Threadpool, nicht auf der Event-Loop: `sammeln` öffnet den Store und
    # schreibt. Hält ein Cron gerade die Schreibsperre, wartet das bis zu 5 s
    # (busy_timeout) — gemessen am 09.10.2026 stand in dieser Zeit der GANZE
    # Dienst, auch jeder Strom, weil der Handler `async` ist.
    melden = await run_in_threadpool(sammeln, exc, request.method, route, request.url.path)
    hintergrund = BackgroundTask(melden) if melden else None

    return JSONResponse(
        status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
        content={"detail": "Da ist etwas schiefgegangen. Wir wissen davon."},
        background=hintergrund,
    )


@app.exception_handler(WartungAktiv)
async def wartung_aktiv(request: Request, exc: WartungAktiv) -> JSONResponse:
    """Während der Release-Wartung (kern/maintenance.py) ein 503, kein 500.

    Die Marke steht bei einem Prod-Deploy rund zwei Minuten: vom Übertragen des
    Codes über den Build bis nach der Migration. Bis 12/2026 lief jeder
    Datenbankzugriff in dieser Zeit in den allgemeinen 500er-Handler oben:
    „Da ist etwas schiefgegangen" für jeden Nutzer und ein Versuch des
    Fehlersammlers, in eine gesperrte Datenbank zu schreiben. Jetzt sagt die
    Antwort, was los ist. ``wartung: true`` erkennt das Frontend (lib/api.ts)
    und zeigt die Wartungsseite. ``Retry-After`` gilt für alle anderen Clients.
    """
    return JSONResponse(
        status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
        content={"detail": "Ratslotse wird gerade gewartet. In ein, zwei Minuten geht es weiter.",
                 "wartung": True},
        headers={"Retry-After": "30", "Cache-Control": "no-store"},
    )


@app.exception_handler(OverflowError)
async def overflow_exception_handler(request: Request, exc: OverflowError) -> JSONResponse:
    """Absurd große Zahlen in der URL sind ein 404, kein Serverfehler.

    Python rechnet beliebig groß, SQLite nur 64 Bit: ``/api/council/decision/
    99999999999999999999`` kam bis in die Abfrage und starb dort mit
    ``OverflowError: Python int too large to convert to SQLite INTEGER`` — also
    mit einem 500 samt Traceback im Log. Das betraf **jeden** Zahl-Parameter
    (decision, session, topic, quiz …), und seit die Beschluss-Seiten öffentlich
    sind, löst das jeder Crawler aus, der an einer URL herumprobiert.

    Semantisch ist es ein 404: Die id ist syntaktisch in Ordnung, ein Datensatz
    mit ihr kann aber nicht existieren — dieselbe Antwort wie bei ``id=-1``.
    Zentral statt an jedem Endpunkt, damit es auch für künftige gilt.
    """
    logger.info("Zahl außerhalb des speicherbaren Bereichs: %s", request.url.path)
    return JSONResponse(
        status_code=status.HTTP_404_NOT_FOUND,
        content={"detail": "Nicht gefunden."},
    )


@app.exception_handler(RequestValidationError)
async def validation_exception_handler(request: Request, exc: RequestValidationError) -> JSONResponse:
    """Strip client ``input`` values from 422 error details before returning.

    Avoids leaking sensitive fields (passwords, tokens) and prevents echoing
    oversized request bodies back into the response.
    """
    errors = []
    for raw in exc.errors():
        e = {k: v for k, v in raw.items() if k != "input"}
        # `ctx` trägt bei einem `ValueError` aus einem Validator das Exception-
        # Objekt selbst — das lässt sich nicht als JSON ausgeben, und aus der
        # 422 wurde ein 500 (gesehen 10/2026 beim Host-Check geteilter Links).
        if "ctx" in e:
            e["ctx"] = {k: str(v) for k, v in (e.get("ctx") or {}).items()}
        errors.append(e)
    return JSONResponse(
        status_code=status.HTTP_422_UNPROCESSABLE_ENTITY,
        content={"detail": errors},
    )


# Die beiden Fehlerwege geben eine `JSONResponse` zurück, nicht die deklarierte
# Form: So kommt der Status 503 zustande, den der Deploy und die Rauchprobe
# lesen. FastAPI lässt eine `Response` bewusst unverändert durch, die
# Annotation bleibt trotzdem `Health` — sie ist es, aus der `/openapi.json`
# den Vertrag baut. Ein Typprüfer kann diese FastAPI-Eigenheit nicht kennen;
# darum hier eine benannte Ausnahme statt einer aufgeweichten Annotation.
@app.get("/api/health")
def health() -> Health:
    from kern.store import Store
    from council.store import CouncilStore

    try:
        s = Store(settings.ratslotse_db, einmal=True)
        s._conn.execute("SELECT 1")
        s.close()
    except Exception:
        return JSONResponse(  # pyright: ignore[reportReturnType] — siehe oben
            {"status": "error", "db": "ratslotse"}, status_code=503)
    try:
        c = CouncilStore(settings.council_db, einmal=True)
        c._conn.execute("SELECT 1")
        c.close()
    except Exception:
        return JSONResponse(  # pyright: ignore[reportReturnType] — siehe oben
            {"status": "error", "db": "council"}, status_code=503)
    return {"status": "ok"}


@app.get("/api/ready")
def ready() -> Ready:
    from council import ml_client
    from council.store import CouncilStore
    from kern.store import Store

    ws = system_monitor.warmup_status()
    warmup_done = bool(ws.get("warmup_done"))
    emb = sys.modules.get("council.embeddings")
    live_fallback = bool(
        emb is not None
        and (
            getattr(emb, "_model", None) is not None
            or getattr(emb, "_reranker", None) is not None
        )
    )
    local_fallback_loaded = bool(ws.get("local_fallback_loaded") or live_fallback)
    ml_configured = bool(ml_client.configured_url())
    ml_ready = bool(ws.get("ml_ready")) if ml_configured else bool(ws.get("ok"))

    current_settings = get_settings()
    try:
        s = Store(current_settings.ratslotse_db, einmal=True)
        try:
            s._conn.execute("SELECT 1")
        finally:
            s.close()
        c = CouncilStore(current_settings.council_db, einmal=True)
        try:
            c._conn.execute("SELECT 1")
        finally:
            c.close()
    except Exception:
        return JSONResponse(  # pyright: ignore[reportReturnType] — siehe health()
            {
                "status": "degraded",
                "warmup_done": warmup_done,
                "ml_ready": False,
                "local_fallback_loaded": local_fallback_loaded,
            },
            status_code=503,
        )

    if not warmup_done:
        return JSONResponse(  # pyright: ignore[reportReturnType] — siehe health()
            {
                "status": "warming",
                "warmup_done": False,
                "ml_ready": False,
                "local_fallback_loaded": local_fallback_loaded,
            },
            status_code=503,
        )

    healthy = bool(ws.get("ok")) and (
        not ml_configured or (ml_ready and not local_fallback_loaded)
    )
    if healthy:
        return {
            "status": "ready",
            "warmup_done": True,
            "ml_ready": ml_ready,
            "local_fallback_loaded": local_fallback_loaded,
        }
    return JSONResponse(  # pyright: ignore[reportReturnType] — siehe health()
        {
            "status": "degraded",
            "warmup_done": True,
            "ml_ready": ml_ready,
            "local_fallback_loaded": local_fallback_loaded,
        },
        status_code=503,
    )


def _naechste_wahl() -> AppElectionOut | None:
    """Die Wahl im Fokus, klein genug für jede Seite.

    Die Regel steht in ``election.elections.focus`` — an EINER Stelle, weil
    außer dieser Antwort auch die Übersicht unter ``/wahlen`` sie braucht.
    Wirft nie: Ohne ``/api/app-config`` startet die native App gar nicht, und
    eine unlesbare Registry darf das nicht auslösen.
    """
    from .election import archive, elections

    try:
        wahl = elections.focus()
        return AppElectionOut(slug=wahl.slug, short_title=wahl.short_title, date=wahl.date,
                              polls_close=wahl.polls_close.isoformat(), kind=wahl.kind,
                              path=elections.path_of(wahl), prominent=elections.prominent(wahl),
                              result_status=archive.result_status(wahl))
    except Exception:
        logging.getLogger("ratslotse.web").exception("app-config: Wahl nicht lesbar")
        return None


@app.get("/api/app-config", response_model=AppConfigOut)
def app_config() -> AppConfigOut:
    """Small public compatibility contract for installed native builds."""
    from kern import features as schalter

    return AppConfigOut(
        min_build=max(0, settings.app_min_build),
        note=settings.app_update_notice.strip() or None,
        features=schalter.aktive(),
        election=_naechste_wahl(),
    )
