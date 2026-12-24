"""Admin: manage web users, moderation and the Telegram whitelist.

Die LLM-Prompts stehen NICHT mehr hier: Sie leben seit 08/2026 nur noch als
Code in `kern/prompts.py`, versioniert und im Pull Request les- und
diskutierbar. Ein Prompt aus der Hüfte zu ändern war zu leicht und die
Wirkung zu schwer abzuschätzen (Tims Entscheidung, 31.08.2026).
"""
from __future__ import annotations

import html as _html
import logging
from datetime import datetime
from typing import cast

import json
import queue
import threading
import time

from fastapi import APIRouter, BackgroundTasks, Depends, HTTPException, Query, Request, status
from fastapi.responses import StreamingResponse

from council.cities.store import CitiesStore
from council.store import CouncilStore
from kern.digest_email import knopf, render_html_email
from kern.disposable_email import is_disposable
from kern.email import send_email
from kern import roles as rollen
from kern.store import Store

from council import stream_stt
from .. import own_committees
from ..config import get_settings
from ..antworten import (AdminDaumenRunter, CityStats, EventStreamResponse, SSE_LIVE_PROBE,
                         AdminAliasDeleted, AdminAliasList, AdminCouncilLink, AdminFeedbackList, AdminFeedbackRead,
                         AdminGrowth, AdminJob, AdminLimits, AdminLlmUsage, AdminPlaceCandidate,
                         AdminEreignisse, AdminKohorten, AdminLotti, AdminMcp, AdminPlaceCandidates, AdminWirkung,
                         AdminQuizStats, AdminRequestFehler, AdminSackgasse,
                         AdminSeitenaufrufe, AdminAnmeldungen, AdminHerkunft,
                         AdminFeedbackNotified,
                         AdminMailRow, AdminMailStats, AdminMailSummary,
                         AdminBetrieb, AdminFehlerAbgelegt, AdminInhalte, AdminKontenMatrix, AdminNutzung, AdminQualitaet,
                         AdminSystem,
                         AdminUeberblick, AdminUnread, AdminUserDetail, AdminUserEmails, AdminUserRow, Ok)
from ..deps import get_cities_store, get_council_store, get_store, kein_fremder_aufruf, require_admin
from ..mailprotokoll import protokolliere
from ..schemas import (CouncilPersonChoice, EntityAliasIn, EntityAliasOut, FeedbackNotifyIn, LimitsUpdate,
                       PlaceReviewIn, RoleInfo, RolesUpdate, RoleUpdate, StatusUpdate,
                       WebUserOut)

logger = logging.getLogger("ratslotse.web.admin")

router = APIRouter(prefix="/api/admin", tags=["admin"])


def _send_activation_email(email: str, owner_id: int | None = None) -> None:
    """Best-effort: tell a user their account was approved (status pending → active)."""
    settings = get_settings()
    if not settings.resend_api_key or not email:
        return
    login = f"{settings.app_base_url.rstrip('/')}/login"
    body = render_html_email(
        "Konto freigeschaltet",
        "<p style='margin:0'>Gute Nachrichten: Dein Konto wurde freigeschaltet — "
        "du kannst dich jetzt anmelden und loslegen.</p>"
        + knopf(login, "Jetzt anmelden"),
        held="freigeschaltet",
        kicker="Dein Konto",
        title="Du bist freigeschaltet!",
        fusszeile="Fragen oder Feedback? Antworte einfach auf diese E-Mail.",
        anlass="account_activated",
    )
    text = (
        "Dein Ratslotse-Konto wurde freigeschaltet.\n\n"
        f"Jetzt anmelden: {login}\n\n"
        "Fragen oder Feedback? Antworte einfach auf diese E-Mail.\n"
    )
    betreff = "Ratslotse – dein Konto ist freigeschaltet"
    try:
        mid = send_email(
            email, betreff, body, text=text,
            reply_to=settings.feedback_email or settings.web_admin_email or None,
            api_key=settings.resend_api_key, sender=settings.email_from,
        )
        protokolliere(owner_id, "account_activated", betreff, message_id=mid)
    except Exception:  # noqa: BLE001 — approval must not fail on a mail hiccup
        logger.exception("activation email failed for %s", email)
        protokolliere(owner_id, "account_activated", betreff, ok=False)


# ---- stats ----
_RANGE_DAYS = {"30d": 30, "90d": 90, "12m": 365, "all": None}


@router.get("/stats/growth")
def stats_growth(
    range: str = "90d",
    _admin: dict = Depends(require_admin),
    store: Store = Depends(get_store),
    council: CouncilStore = Depends(get_council_store),
) -> AdminGrowth:
    """Wachstums-Verläufe + WAU + Ratsinfo-Import für den Statistik-Tab (20a)."""
    days = _RANGE_DAYS.get(range, 90)
    data = store.admin_growth(days)
    data["council"] = council.admin_stats()
    return data


@router.get("/cities")
def cities_stats(
    _admin: dict = Depends(require_admin),
    cities: CitiesStore = Depends(get_cities_store),
) -> list[CityStats]:
    """Was im Städte-Speicher liegt, je Stadt.

    Die Liste ist leer, solange noch nichts geerntet wurde — das ist kein
    Fehler, sondern der Zustand vor dem ersten Lauf von ``check_cities``.
    """
    return cities.stats()


@router.get("/overview")
def ueberblick(
    admin: dict = Depends(require_admin),
    store: Store = Depends(get_store),
    council: CouncilStore = Depends(get_council_store),
) -> AdminUeberblick:
    """What stands out, what is waiting, and the week against the weeks
    before — the start page of the admin area (``app/ueberblick.py``).

    Operator and test accounts are left out of every account figure. Nothing
    here names an account.
    """
    from kern import usage

    from .. import ueberblick as bau

    domains = [d for d in (get_settings().stats_exclude_domains or "").split(",") if d.strip()]
    wochen = store.admin_wochen(8, domains)
    offen = {
        "feedback": store.count_unread_feedback(),
        "errors_open": store.request_fehler_offen(),
        "place_candidates": len(council.location_candidates("pending", limit=500, min_decisions=3)),
        "quiz_reported": _gemeldete_quizfragen(store, council),
    }
    return cast("AdminUeberblick", bau.baue(
        wochen, usage.cost_timeseries(len(wochen["week_ends"]) * 7),
        usage.dashboard(budget_monthly=get_settings().llm_budget_monthly),
        cast("list[dict]", jobs(admin, store)), offen))


def _ausschluss_domains() -> list[str]:
    return [d for d in (get_settings().stats_exclude_domains or "").split(",") if d.strip()]


@router.get("/usage")
def bereich_nutzung(
    days: int = 30,
    _admin: dict = Depends(require_admin),
    store: Store = Depends(get_store),
    council: CouncilStore = Depends(get_council_store),
) -> AdminNutzung:
    """The start page of the usage area (``app/bereiche.py::nutzung``):
    accounts per week, the steps of new accounts, activity by group,
    functions, mail reasons, reach and the topic pages. No account is named."""
    from council import themenakten

    from .. import bereiche

    tage = max(1, min(days, 365))
    domains = _ausschluss_domains()
    return cast("AdminNutzung", bereiche.nutzung(
        store.admin_wochen(8, domains), store.admin_kohorten(8, domains),
        store.admin_konten_nutzung(tage, domains), store.mail_statistik(tage),
        store.traffic_stats(tage),
        bereiche.themenseiten(
            store.topic_page_stats(tage),
            [(themenakten.dossier_page_slug(d), d.title) for d in themenakten.THEMENAKTEN.values()],
            council.entity_name)))


@router.get("/quality")
def bereich_qualitaet(
    days: int = 30,
    _admin: dict = Depends(require_admin),
    store: Store = Depends(get_store),
) -> AdminQualitaet:
    """The start page of the quality area (``app/bereiche.py::qualitaet``)."""
    from kern import benchmarks as bm, usage

    from .. import bereiche
    from .benchmarks import all_runs, current_models

    tage = max(1, min(days, 365))
    domains = _ausschluss_domains()
    letzte = store.list_feedback(limit=1)
    return cast("AdminQualitaet", bereiche.qualitaet(
        store.admin_konten_nutzung(tage, domains),
        bm.overview(all_runs(), current_models=current_models(), usage=usage.per_feature(30)),
        store.sackgassen(tage, limit=1000),
        store.wirkung(tage, ausschluss_domains=domains),
        store.lotti_auswertung(tage, council_db=get_settings().council_db),
        store.mcp_auswertung(tage),
        store.count_unread_feedback(),
        letzte[0]["created_at"] if letzte else None))


@router.get("/content")
def bereich_inhalte(
    _admin: dict = Depends(require_admin),
    store: Store = Depends(get_store),
    council: CouncilStore = Depends(get_council_store),
) -> AdminInhalte:
    """The start page of the content area: open reviews and holdings.
    The place candidates count the same way as on the overview."""
    return {
        "place_candidates": len(council.location_candidates("pending", limit=500, min_decisions=3)),
        "quiz_reported": _gemeldete_quizfragen(store, council),
        "quiz_active": council.quiz_stats_total()["fragen"],
        "district_reports_open": sum(
            1 for g in council.district_report_groups("all") if g["verdict"] is None),
        "aliases": len(council.list_entity_aliases()),
    }


@router.get("/operations")
def bereich_betrieb(
    admin: dict = Depends(require_admin),
    store: Store = Depends(get_store),
) -> AdminBetrieb:
    """The start page of the operations area (``app/bereiche.py::betrieb``):
    the operations rules of the overview, costs per day, open error kinds
    and crawlers."""
    from kern import usage

    from .. import bereiche, ueberblick as bau

    jetzt = datetime.utcnow()
    befunde, ruhig = bau.betrieb_befunde(
        store.admin_wochen(1, _ausschluss_domains()),
        usage.dashboard(budget_monthly=get_settings().llm_budget_monthly),
        cast("list[dict]", jobs(admin, store)), datetime.now().date())
    return cast("AdminBetrieb", bereiche.betrieb(
        befunde, ruhig, usage.cost_timeseries(14),
        store.request_fehler(limit=200, nur_offen=True), store.traffic_stats(30), jetzt))


@router.get("/stats/cohorts")
def stats_cohorts(
    weeks: int = 8,
    _admin: dict = Depends(require_admin),
    store: Store = Depends(get_store),
) -> AdminKohorten:
    """Der Trichter je Registrierungswoche — wer bleibt, und wo es abreißt.

    Betreiber- und Testkonten fallen heraus; welche das sind, entscheidet die
    Adminrolle plus ``STATS_EXCLUDE_DOMAINS``. Ohne diesen Schnitt zeigte die
    Statistik zum großen Teil das eigene Klicken.
    """
    domains = [d for d in (get_settings().stats_exclude_domains or "").split(",") if d.strip()]
    # `cast` wie bei den Fehlern: Der Store baut ein `dict`, die Form hält
    # `AdminKohorten` in `antworten.py` fest, und der Vertragstest prüft sie
    # gegen das Schema. `kern/` darf die Form nicht selbst kennen — es
    # importiert nichts aus `app` (tests/test_schichten.py).
    return cast("AdminKohorten", store.admin_kohorten(max(1, min(weeks, 26)), domains))


@router.get("/stats/page-views")
def stats_page_views(
    days: int = 30,
    _admin: dict = Depends(require_admin),
    store: Store = Depends(get_store),
) -> AdminSeitenaufrufe:
    """Anonyme Seitenaufrufe — die Nutzung, die vorher unsichtbar war.

    Zeigt Aufrufe und Tab-Besuche je Tag, die meistgesehenen Seiten und die
    Aufteilung nach Client. Nichts davon ist einer Person zuzuordnen.
    """
    # `cast` wie bei den Fehlern: Der Store baut ein `dict`, die Form hält
    # `AdminSeitenaufrufe` in `antworten.py` fest, und der Vertragstest prüft
    # sie gegen das Schema. `kern/` darf die Form nicht selbst kennen — es
    # importiert nichts aus `app` (tests/test_schichten.py).
    return cast("AdminSeitenaufrufe", store.seitenaufrufe(max(1, min(days, 365))))


@router.get("/stats/traffic")
def stats_traffic(
    days: int = 30,
    _admin: dict = Depends(require_admin),
    store: Store = Depends(get_store),
) -> AdminHerkunft:
    """Where visits come from and which crawlers read the site.

    Two halves of the question whether search engines and AI services find
    Ratslotse: the people they send (by source) and their own requests (by
    crawler). Categories only — see ``kern/traffic.py``.
    """
    return cast("AdminHerkunft", store.traffic_stats(max(1, min(days, 365))))


@router.get("/stats/signups")
def stats_signups(
    days: int = 30,
    _admin: dict = Depends(require_admin),
    store: Store = Depends(get_store),
) -> AdminAnmeldungen:
    """Neue Konten und abgewiesene Registrierungen — beide Seiten in einem Bild.

    Sichtbar war bis 09/2026 nur, wer durchkam. Wer an der Bremse oder am
    Wegwerf-Riegel hängenblieb, hinterließ nirgends eine Spur, und „es hat
    niemand versucht" war von „es haben 500 versucht" nicht zu unterscheiden.

    Der tägliche Herzschlag (``scripts/check_herzschlag.py``) schlägt bei
    denselben Zahlen Alarm; diese Ansicht ist der Blick dazwischen.
    """
    # `cast` wie bei den Fehlern: Der Store baut ein `dict`, die Form hält
    # `AdminAnmeldungen` in `antworten.py` fest, und der Vertragstest prüft sie
    # gegen das Schema. `kern/` darf die Form nicht selbst kennen — es
    # importiert nichts aus `app` (tests/test_schichten.py).
    return cast("AdminAnmeldungen", store.signup_signals(max(1, min(days, 365))))


@router.get("/stats/events")
def stats_events(
    days: int = 30,
    _admin: dict = Depends(require_admin),
    store: Store = Depends(get_store),
) -> AdminEreignisse:
    """Welche Handlungen wie oft vorkamen — und die beiden Anteile dahinter.

    „Fragen aus einem Vorschlag" und „Antworten ohne Quelle" sind die zwei
    Zahlen, die vorher gar nicht bzw. nur an den gespeicherten Gesprächen
    messbar waren. Zusätzlich hängt der Freischaltungsstand an (Dev/Prod,
    Notizen, Passkeys, iOS-App), damit 0 Nutzung abgeschalteter Funktionen
    nicht als Desinteresse fehlgedeutet wird.
    """
    from kern import features as schalter

    data = store.ereignisse(max(1, min(days, 365)))
    akt = set(schalter.aktive())
    for row in data["events"]:
        flag = schalter.EREIGNIS_SCHALTER.get(row["key"])
        row["feature_flag"] = flag
        row["feature_active"] = (flag in akt) if flag else True
    data["rollout"] = schalter.rollout_status()
    # `cast`: Der Store baut ein `dict`, die Form hält `antworten.py` fest.
    return cast("AdminEreignisse", data)


@router.get("/stats/wirkung")
def stats_wirkung(
    days: int = 30,
    _admin: dict = Depends(require_admin),
    store: Store = Depends(get_store),
) -> AdminWirkung:
    """Bringt ein Feature, wofür es gebaut wurde? Jede Messung aus
    ``kern/wirkung.py`` mit Frage, Ziel, Prüfdatum, Trichter und Ergebnis —
    ohne Betreiber- und Testkonten."""
    domains = [d for d in (get_settings().stats_exclude_domains or "").split(",") if d.strip()]
    return cast("AdminWirkung", store.wirkung(max(1, min(days, 365)), ausschluss_domains=domains))


@router.get("/stats/assistant")
def stats_assistant(
    days: int = 30,
    _admin: dict = Depends(require_admin),
    store: Store = Depends(get_store),
) -> AdminLotti:
    """Wird Lotti angenommen — und wofür?

    Die Fragen kommen aus den gespeicherten Gesprächen, also von den Konten
    mit Einwilligung. Das anonyme Fragenprotokoll aus dem Plan ist gestrichen
    (Tim, 21.09.2026): Ein freier Text, den niemand abgenickt hat, wird nicht
    aufgehoben — auch nicht für eine gute Frage.
    """
    return cast("AdminLotti", store.lotti_auswertung(
        max(1, min(days, 365)), council_db=get_settings().council_db))


@router.get("/stats/mcp")
def stats_mcp(
    days: int = 30,
    _admin: dict = Depends(require_admin),
    store: Store = Depends(get_store),
) -> AdminMcp:
    """Wie Agenten den MCP-Server benutzen: Werkzeuge, Abfolgen, Suchen
    ohne Treffer, Konten.

    Mit Konto und Suchtext (Tims Entscheidung 18.10.2026) — beides sagen die
    Freigabe-Seite und die Einstellungskarte, bevor jemand verbindet. Der
    Suchtext ist gekürzt, Kontaktdaten sind maskiert, nach 90 Tagen ist er
    weg (``Store.purge_mcp_calls``).
    """
    return cast("AdminMcp", store.mcp_auswertung(max(1, min(days, 365))))


@router.get("/stats/dead-ends")
def stats_dead_ends(
    days: int = 30,
    _admin: dict = Depends(require_admin),
    store: Store = Depends(get_store),
) -> list[AdminSackgasse]:
    """Fragen, auf die es keine belegte Antwort gab.

    Die Liste beantwortet, was eine Quote nicht kann: *woran* es scheitert.
    Der bekannteste Fall stand am 09.08.2026 im Bestand — jemand fragte
    zweimal nach „Giftmüll am Fliegerhorst" und bekam „keine Informationen",
    weil die Unterlagen „Sondermüll" und „Schießanlage" sagen. Ein Blick in
    diese Liste hätte das an dem Tag gezeigt, an dem es passierte.
    """
    return cast("list[AdminSackgasse]", store.sackgassen(max(1, min(days, 365))))


@router.get("/stats/thumbs-down")
def stats_thumbs_down(
    days: int = 90,
    _admin: dict = Depends(require_admin),
    council: CouncilStore = Depends(get_council_store),
) -> list[AdminDaumenRunter]:
    """Die Daumen runter aus „Frag den Rat“ — mit Grund und, wo jemand sie
    freigegeben hat, der ganzen Antwort samt Quellen.

    Bis 10/2026 kam ein 👎 nur als Frage und 500 Zeichen an, und die standen
    nirgends im Panel. Ohne Konto und ohne Gesprächs-id (wie die Liste der
    Fragen ohne Antwort): Es geht darum, woran eine Antwort scheiterte.
    """
    return cast("list[AdminDaumenRunter]", council.daumen_runter(max(1, min(days, 365))))


def _gemeldete_quizfragen(store: Store, council: CouncilStore) -> int:
    """Questions rated "schlecht" at least once that are still active.

    Ratings live in ratslotse.sqlite and stay after a question is retired; the
    question itself lives in council.sqlite. Counting the ratings alone kept a
    retired question "reported" forever (prod, 12/2026)."""
    ids = [f["question_id"] for f in store.quiz_flagged_questions(min_bad=1)]
    return len(council.quiz_questions_by_ids(ids))


@router.get("/quiz/stats")
def quiz_stats(
    _admin: dict = Depends(require_admin),
    store: Store = Depends(get_store),
    council: CouncilStore = Depends(get_council_store),
) -> AdminQuizStats:
    """Quiz-Kennzahlen für den Admin-Tab (Design 21a): aktive Fragen, ⌀
    Trefferquote, Meldungen + Gebiete mit wenigen offenen Fragen („bald leer“,
    aufsteigend — Generierung anstoßen)."""
    total = council.quiz_stats_total()
    k = store.quiz_admin_kennzahlen()
    low = council.quiz_counts_below(5)  # < 5 aktive Fragen = bald leer
    gebiete = sorted(
        ({"area_type": at, "area_key": ak, "n": n} for (at, ak), n in low.items()),
        key=lambda g: g["n"],
    )
    return {
        "questions_active": total["fragen"],
        "avg_accuracy": k["avg_accuracy"],
        "reported": _gemeldete_quizfragen(store, council),
        "weak_categories": gebiete,
    }


def _schritt(roh: dict) -> dict:
    """Einen Unterschritt auf die Vertragsform bringen — nachsichtig.

    ``job_runs.stats`` ist freies JSON, geschrieben von einem Cron-Skript. Ein
    Eintrag, dem ein Feld fehlt, darf nicht die **ganze** Übersicht mit einem
    500 aus der Antwortprüfung reißen — ausgerechnet die Ansicht, die stille
    Ausfälle sichtbar machen soll, wäre dann selbst der stille Ausfall. Also
    auffüllen statt vertrauen (der Testfall dazu steht in
    ``tests/test_backend_api.py::test_kennzahlen_bleiben_flach``).
    """
    from kern.alerts import SCHRITT_WARNUNG

    dauer = roh.get("duration_s")
    # Alles, was nicht ``error`` oder ``warn`` heißt, gilt als ``ok``: Der
    # Vertrag kennt drei Werte, das freie JSON könnte jeden tragen.
    status = roh.get("status")
    return {
        "name": str(roh.get("name") or roh.get("script") or "?"),
        "script": str(roh.get("script") or ""),
        "status": status if status in ("error", SCHRITT_WARNUNG) else "ok",
        "duration_s": float(dauer) if isinstance(dauer, (int, float)) else None,
    }


@router.get("/errors")
def request_fehler(
    nur_offen: bool = False,
    limit: int = 100,
    _admin: dict = Depends(require_admin),
    store: Store = Depends(get_store),
) -> list[AdminRequestFehler]:
    """Die Fehlerarten des Web-Backends, zuletzt gesehene zuerst.

    Das Gegenstück zu ``/admin/jobs``: Cron-Abstürze standen immer schon in
    ``job_runs``, ein 500er im Request ging bis 09/2026 nur ins Server-Log.
    """
    # `cast`, weil der Store rohe SQLite-Zeilen als `dict` liefert. Die Form
    # hält `AdminRequestFehler` in `antworten.py` fest, und der Vertrag prüft
    # sie gegen das Schema — hier ist nur die Zusage nachgetragen.
    return cast("list[AdminRequestFehler]",
                store.request_fehler(limit=min(limit, 200), nur_offen=nur_offen))


@router.get("/errors/open-count")
def request_fehler_offen(
    _admin: dict = Depends(require_admin),
    store: Store = Depends(get_store),
) -> AdminUnread:
    """Für das Abzeichen am Reiter — dieselbe Bauform wie beim Feedback."""
    return {"total": store.request_fehler_offen()}


@router.post("/errors/resolve-older")
def request_fehler_ablegen(
    _admin: dict = Depends(require_admin),
    store: Store = Depends(get_store),
) -> AdminFehlerAbgelegt:
    """Check off every open error kind without an occurrence for
    ``bereiche.FEHLER_ALT_TAGE`` days — the group on the operations page.
    One that occurs again is open again."""
    from datetime import timedelta

    from .. import bereiche

    grenze = datetime.utcnow() - timedelta(days=bereiche.FEHLER_ALT_TAGE)
    return {"resolved": store.request_fehler_ablegen(grenze.isoformat(timespec="seconds"))}


@router.post("/errors/{fehler_id}/resolve")
def request_fehler_abhaken(
    fehler_id: int,
    abgehakt: bool = True,
    _admin: dict = Depends(require_admin),
    store: Store = Depends(get_store),
) -> Ok:
    """Abhaken heißt „angesehen und behandelt".

    Taucht die Fehlerart danach WIEDER auf, setzt der Sammler den Haken
    zurück und meldet erneut — ein Haken auf etwas, das weiter passiert, wäre
    eine Lüge.
    """
    if not store.request_fehler_abhaken(fehler_id, abgehakt):
        raise HTTPException(status.HTTP_404_NOT_FOUND, "Fehlerart nicht gefunden.")
    return {"ok": True}


@router.get("/jobs")
def jobs(_admin: dict = Depends(require_admin), store: Store = Depends(get_store)) -> list[AdminJob]:
    """Cron-Übersicht: je Job der letzte Lauf (Status, Dauer, Kennzahlen) plus
    kurze Historie. Der Zustand vergleicht das Alter des letzten Laufs mit dem
    erwarteten Takt aus der Registry (kern/jobs.py) — so fällt ein stiller
    Ausfall auf, auch wenn keine Fehler-Mail kam (Job lief ja gar nicht)."""
    from datetime import datetime

    from kern.alerts import SCHRITTE_SCHLUESSEL
    from kern.jobs import JOBS, zustand

    runs = store.job_runs(limit=500)
    by_job: dict[str, list[dict]] = {}
    for r in runs:
        by_job.setdefault(r["job"], []).append(r)

    now = datetime.utcnow()
    out = []
    for job in JOBS:
        history = by_job.get(job["key"], [])  # neueste zuerst
        last = history[0] if history else None
        # Dieselbe Regel, die `scripts/check_herzschlag.py` für die Mail
        # benutzt — zwei Fassungen liefen unweigerlich auseinander.
        state, age_h = zustand(job, last, now)
        # Die Schritt-Liste aus den Kennzahlen herauslösen: Sie ist ein
        # eigenes, getyptes Feld, und in der Chip-Zeile des Panels stünde sie
        # sonst als „[object Object]". `last` wird dafür kopiert — die Zeile
        # aus `job_runs` gehört dem Store, nicht diesem Router.
        steps: list[dict] = []
        if last and isinstance(last.get("stats"), dict):
            roh = last["stats"].get(SCHRITTE_SCHLUESSEL)
            if isinstance(roh, list):
                steps = [_schritt(e) for e in roh if isinstance(e, dict)]
            if SCHRITTE_SCHLUESSEL in last["stats"]:
                last = {**last,
                        "stats": {k: v for k, v in last["stats"].items()
                                  if k != SCHRITTE_SCHLUESSEL}}
        out.append({
            **{k: job[k] for k in ("key", "label", "description", "schedule")},
            "state": state,
            "age_h": age_h,
            "last": last,
            "steps": steps,
            # Älteste zuerst, damit der Verlauf links→rechts in der Zeit läuft.
            "history": [
                {
                    "started_at": h["started_at"],
                    "status": h["status"],
                    "duration_s": h["duration_s"],
                    "max_rss_mb": h.get("max_rss_mb"),
                    "cpu_s": h.get("cpu_s"),
                }
                for h in reversed(history[:12])
            ],
        })
    return out


@router.get("/system")
def system_metrics(
    hours: int = Query(24, ge=1, le=336),
    _admin: dict = Depends(require_admin),
    store: Store = Depends(get_store),
) -> AdminSystem:
    """Live-Snapshot plus gespeicherte Ressourcen-Zeitreihe, Spitzen, Routen-Latenzen und Cron-Verbrauch."""
    from pathlib import Path

    from .. import system_monitor

    data_dir = Path(get_settings().ratslotse_db).parent
    live = system_monitor.live_snapshot(data_dir)
    hist = store.admin_system_series(hours=hours)
    return cast("AdminSystem", {**hist, "live": live})


@router.get("/llm-usage")
def llm_usage(_admin: dict = Depends(require_admin)) -> AdminLlmUsage:
    """LLM-Kosten-Dashboard (Design 21a): per-Feature-Aggregat + 30-Tage-Verlauf,
    Monatskosten mit Hochrechnung und Budget-Ampel (aus llm_usage in ratslotse.sqlite)."""
    from kern import usage
    return usage.dashboard(budget_monthly=get_settings().llm_budget_monthly)


# ---- Feedback ----
@router.get("/feedback")
def list_feedback(
    only_unread: bool = False,
    limit: int = Query(100, ge=1, le=500),
    _admin: dict = Depends(require_admin),
    store: Store = Depends(get_store),
) -> AdminFeedbackList:
    """Eingegangenes Nutzer-Feedback, neueste zuerst — plus die Zahl der
    offenen Einträge für das Zeichen in der Navigation."""
    return {
        "items": store.list_feedback(limit=limit, only_unread=only_unread),
        "unread": store.count_unread_feedback(),
    }


@router.get("/feedback/unread-count")
def feedback_unread_count(
    _admin: dict = Depends(require_admin),
    store: Store = Depends(get_store),
) -> AdminUnread:
    """Schlanker Endpunkt allein für das Zeichen in der Navigation — die
    Sidebar liegt auf jeder Seite an und soll dafür nicht die ganze Liste holen."""
    return {"total": store.count_unread_feedback()}


@router.post("/feedback/{feedback_id}/read")
def mark_feedback_read(
    feedback_id: int,
    read: bool = True,
    _admin: dict = Depends(require_admin),
    store: Store = Depends(get_store),
) -> AdminFeedbackRead:
    """Als erledigt markieren — `?read=false` macht es wieder rückgängig."""
    if not store.set_feedback_read(feedback_id, read):
        raise HTTPException(status_code=404, detail="Feedback nicht gefunden.")
    return {"ok": True, "unread": store.count_unread_feedback()}


#: Rückmeldung anbieten — aber nicht für alles.
#:
#: ``qa_share`` ist eine **Meldung über fremde Inhalte**, keine Anregung. Wer
#: einen Verstoß meldet, bekommt keine Post „dein Vorschlag ist umgesetzt";
#: das wäre im besten Fall verwirrend und im schlechteren ein Hinweis darauf,
#: dass die Meldung ankam — an jemanden, der das nicht wissen soll.
_RUECKMELDBAR = {"feature", "bug", "other", "konto"}

#: Je Art ein eigener Kernsatz. Ein „Vorschlag umgesetzt" auf eine
#: Fehlermeldung liest sich falsch, und die Karte ist zu kurz, um das
#: wegzuerklären.
_RUECKMELDUNG_TEXTE = {
    "feature": ("Dein Vorschlag ist umgesetzt",
                "Du hattest uns etwas vorgeschlagen — das gibt es jetzt in Ratslotse."),
    "bug": ("Der gemeldete Fehler ist behoben",
            "Du hattest uns einen Fehler gemeldet — er ist behoben."),
    "konto": ("Deine Anfrage ist erledigt",
              "Du hattest uns wegen deines Kontos geschrieben — die Sache ist erledigt."),
    "other": ("Deine Nachricht ist erledigt",
              "Du hattest uns geschrieben — die Sache ist erledigt."),
}


def _send_feedback_reply(empfaenger: str, kind: str, nachricht: str,
                         original: str, owner_id: int | None = None,
                         store: Store | None = None) -> None:
    """Die Rückmeldung an die absendende Person.

    Läuft NICHT über ``kern.notify.einreihen``: Das ist der Weg für
    Ratsmeldungen, die an Aus-Schalter, Nachtruhe und Tagesgrenze hängen. Hier
    antwortet ein Mensch auf eine Nachricht, die dieselbe Person uns geschickt
    hat — wie die Freischalt-Mail darüber und die Abschieds-Mail bei der
    Löschung. Eine Antwort auf die eigene Zuschrift an einer Nachtruhe
    scheitern zu lassen, wäre die falsche Sparsamkeit.

    Wirft bei einem Mailfehler weiter: Der Aufrufer darf ``notified_at`` dann
    nicht setzen, und die Oberfläche soll es sagen statt Erfolg zu behaupten.
    """
    settings = get_settings()
    titel, einleitung = _RUECKMELDUNG_TEXTE.get(kind, _RUECKMELDUNG_TEXTE["other"])
    zitat = original.strip()
    if len(zitat) > 600:
        zitat = zitat[:600].rstrip() + " …"

    teile = [f"<p style='margin:0'>{_html.escape(einleitung)}</p>"]
    if nachricht.strip():
        teile.append(
            "<div style='white-space:pre-wrap;margin:14px 0 0;border-left:3px solid #e2e8f0;"
            f"padding-left:12px;color:#334155;line-height:1.6'>"
            f"{_html.escape(nachricht.strip())}</div>")
    if zitat:
        teile.append(
            "<p style='margin:18px 0 4px;font-size:13px;color:#64748b'>Deine Nachricht damals:</p>"
            "<div style='white-space:pre-wrap;font-size:13px;color:#64748b;"
            f"line-height:1.5'>{_html.escape(zitat)}</div>")
    teile.append(knopf(settings.app_base_url.rstrip("/") + "/dashboard", "Ratslotse öffnen"))

    body = render_html_email(
        titel, "".join(teile),
        held="freigeschaltet",
        kicker="Danke für deinen Hinweis",
        title=titel,
        fusszeile="Du bekommst diese E-Mail, weil du uns über Ratslotse "
                  "geschrieben hast. Antworten geht direkt.",
        anlass="feedback_reply",
    )
    text_teile = [einleitung]
    if nachricht.strip():
        text_teile.append(nachricht.strip())
    if zitat:
        text_teile.append(f"Deine Nachricht damals:\n{zitat}")
    try:
        mid = send_email(
            # Titel unverändert übernehmen: `.lower()` machte aus „Dein Vorschlag"
            # ein „dein vorschlag" — im Deutschen wird das Substantiv großgeschrieben.
            empfaenger, f"Ratslotse – {titel}", body,
            text="\n\n".join(text_teile) + "\n",
            reply_to=settings.feedback_email or settings.web_admin_email or None,
            api_key=settings.resend_api_key, sender=settings.email_from,
        )
    except Exception:
        protokolliere(owner_id, "feedback_reply", f"Ratslotse – {titel}",
                      ok=False, store=store)
        raise
    protokolliere(owner_id, "feedback_reply", f"Ratslotse – {titel}",
                  message_id=mid, store=store)


@router.post("/feedback/{feedback_id}/notify")
def notify_feedback_author(
    feedback_id: int,
    body: FeedbackNotifyIn,
    _admin: dict = Depends(require_admin),
    store: Store = Depends(get_store),
) -> AdminFeedbackNotified:
    """Der absendenden Person Bescheid geben, dass ihre Sache erledigt ist.

    Bewusst ein eigener Aufruf und nicht ein Nebeneffekt von „Erledigt":
    Vieles wird abgehakt, ohne dass es etwas zu berichten gäbe, und eine
    gemeldete Share-Verletzung darf nie Post auslösen. Die Oberfläche fragt
    deshalb nach dem Abhaken, statt selbst zu entscheiden.
    """
    eintrag = store.get_feedback(feedback_id)
    if not eintrag:
        raise HTTPException(status_code=404, detail="Feedback nicht gefunden.")
    empfaenger = (eintrag.get("email") or "").strip()
    if "@" not in empfaenger or empfaenger.endswith("@local"):
        raise HTTPException(status.HTTP_400_BAD_REQUEST,
                            "Zu dieser Rückmeldung ist keine E-Mail-Adresse hinterlegt.")
    if eintrag.get("kind") not in _RUECKMELDBAR:
        raise HTTPException(status.HTTP_400_BAD_REQUEST,
                            "Für diese Art von Meldung gibt es keine Rückmeldung.")
    if eintrag.get("notified_at"):
        # Kein zweites Mal. „Wieder öffnen" und erneut „Erledigt" ist ein
        # üblicher Handgriff im Panel; er darf niemandem dieselbe Mail
        # nachschicken.
        raise HTTPException(status.HTTP_409_CONFLICT,
                            "Diese Person wurde bereits benachrichtigt.")
    settings = get_settings()
    if not settings.resend_api_key:
        raise HTTPException(status.HTTP_503_SERVICE_UNAVAILABLE,
                            "E-Mail-Versand ist nicht konfiguriert.")

    # Bewusst NICHT als Hintergrund-Aufgabe: Der Admin soll erfahren, ob die
    # Mail wirklich rausging. Ein „unterwegs", das nie ankommt, ist bei einer
    # Antwort an eine fremde Person die schlechtere Auskunft.
    try:
        _send_feedback_reply(empfaenger, str(eintrag["kind"]), body.message,
                             str(eintrag["message"]),
                             owner_id=int(eintrag.get("owner_id") or 0) or None,
                             store=store)
    except Exception as fehler:  # noqa: BLE001 — dem Admin sagen, was war
        logger.exception("Rückmeldung an %s fehlgeschlagen", empfaenger)
        raise HTTPException(status.HTTP_502_BAD_GATEWAY,
                            "Die E-Mail ließ sich nicht versenden.") from fehler

    store.mark_feedback_notified(feedback_id)
    store.set_feedback_read(feedback_id, True)
    frisch = store.get_feedback(feedback_id) or {}
    return {"ok": True, "recipient": empfaenger,
            "notified_at": str(frisch.get("notified_at") or ""),
            "unread": store.count_unread_feedback()}


@router.delete("/qa-shares/{token}", status_code=status.HTTP_204_NO_CONTENT)
def delete_reported_qa_share(
    token: str,
    _admin: dict = Depends(require_admin),
    store: Store = Depends(get_store),
) -> None:
    """Gemeldeten Share entfernen; das öffentliche GET liefert danach 404."""
    if len(token) > 64 or not store.qa_share_delete(token):
        raise HTTPException(status_code=404, detail="Geteilte Antwort nicht gefunden.")


# ---- web users ----
@router.get("/users")
def list_users(_admin: dict = Depends(require_admin), store: Store = Depends(get_store)) -> list[AdminUserRow]:
    """Nutzer-Liste mit Aktivitätssignalen (Design 20a): Themen-/Abo-/Quiz-/
    KI-Frage-Zahl + letzter Aktivitätstag je Konto."""
    return [{**row, "disposable_email": is_disposable(row["email"])}
            for row in store.admin_user_rows()]


@router.get("/accounts/activity")
def konten_matrix(
    days: int = 30,
    _admin: dict = Depends(require_admin),
    store: Store = Depends(get_store),
) -> AdminKontenMatrix:
    """What every account did in the last ``days`` days — the columns of the
    account list. Joined with ``GET /admin/users`` by ``id`` in the panel."""
    return cast("AdminKontenMatrix", store.admin_konten_matrix(max(1, min(days, 90))))


@router.get("/users/{user_id}")
def user_detail(user_id: int, _admin: dict = Depends(require_admin), store: Store = Depends(get_store),
                council: CouncilStore = Depends(get_council_store)) -> AdminUserDetail:
    """Nutzer-Detail (Design 20a): Feature-Nutzung, Angelegtes, 30-Tage-Verlauf."""
    detail = store.admin_user_detail(user_id)
    if not detail:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "Nutzer*in nicht gefunden.")
    user = store.get_web_user_by_id(user_id)
    has_tools = "council_tools" in rollen.permissions_for(detail["roles"])
    return {**detail, "disposable_email": is_disposable(detail["email"]),
            "council_link": own_committees.admin_link(council, user) if user and has_tools else None}


@router.get("/users/{user_id}/emails")
def user_emails(
    user_id: int,
    tage: int = Query(30, ge=1, le=365),
    limit: int = Query(200, ge=1, le=500),
    offset: int = Query(0, ge=0),
    _admin: dict = Depends(require_admin),
    store: Store = Depends(get_store),
) -> AdminUserEmails:
    """Welche Mails diese Person bekommen hat — statt im Resend-Dashboard.

    Eigener Endpunkt und nicht Teil von ``/users/{id}``: Die Liste lädt erst,
    wenn der Reiter geöffnet wird, und die Detail-Antwort bleibt so klein, wie
    sie ist.
    """
    if not store.get_web_user_by_id(user_id):
        raise HTTPException(status.HTTP_404_NOT_FOUND, "Nutzer*in nicht gefunden.")
    return {
        "summary": cast("AdminMailSummary", store.mail_zusammenfassung(user_id, tage=tage)),
        "rows": cast("list[AdminMailRow]", store.mails_fuer_konto(user_id, limit=limit, offset=offset)),
    }


@router.get("/stats/emails")
def stats_emails(
    tage: int = Query(30, ge=1, le=365),
    _admin: dict = Depends(require_admin),
    store: Store = Depends(get_store),
) -> AdminMailStats:
    """Das Mailaufkommen: je Anlass, je Tag, wer am meisten bekommt.

    Die Frage dahinter ist Tims: „müssen wir irgendwo Mails reduzieren?" —
    dafür zählt nicht die Gesamtzahl, sondern was bei einer einzelnen Person
    ankommt. Deshalb steht neben der Summe die Liste der Vielempfänger*innen.
    """
    daten = store.mail_statistik(tage=tage)
    daten["vielempfaenger"] = store.mail_vielempfaenger(tage=tage)
    return cast("AdminMailStats", daten)


@router.get("/roles")
def list_roles(_admin: dict = Depends(require_admin)) -> list[RoleInfo]:
    """Der Rollen-Katalog: welche Rollen es gibt und was sie dürfen.

    Beide Frontends bauen ihre Auswahl daraus, statt Rollennamen und
    Beschriftungen abzuschreiben — eine neue Rolle in ``kern/roles.py``
    erscheint damit im Admin-Panel, ohne dass jemand das Frontend anfasst.
    """
    return [RoleInfo(**r) for r in rollen.catalog()]


def _rollen_setzen(store: Store, admin: dict, user_id: int, gewuenscht: list[str]) -> WebUserOut:
    """Gemeinsamer Kern beider Schreibwege (eine Rolle / die ganze Liste).

    Die beiden Sperren dahinter sind der Grund, warum es die Funktion gibt:
    Sie dürfen nicht an einem der beiden Wege hängen, sonst führt der andere
    daran vorbei.
    """
    unbekannt = [r for r in gewuenscht if r not in rollen.ROLES]
    if unbekannt:
        raise HTTPException(
            status.HTTP_400_BAD_REQUEST,
            f"Unbekannte Rolle(n): {', '.join(sorted(set(unbekannt)))}. "
            f"Bekannt: {', '.join(rollen.ROLE_ORDER)}.")
    target = store.get_web_user_by_id(user_id)
    if not target:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "Nutzer*in nicht gefunden.")
    # Sich selbst auszusperren ist der eine Fehler, den kein Undo mehr
    # aufhebt: Danach kommt niemand mehr ins Panel, und die Reparatur ist ein
    # SSH-Zugang plus `scripts/grant_admin.py`.
    if target["id"] == admin["id"] and "admin" not in gewuenscht:
        raise HTTPException(status.HTTP_400_BAD_REQUEST,
                            "Du kannst dir nicht selbst die Adminrechte entziehen.")
    store.set_web_user_roles(user_id, gewuenscht, granted_by=admin["id"])
    return WebUserOut(**store.get_web_user_by_id(user_id))


@router.put("/users/{user_id}/role", response_model=WebUserOut)
def set_role(
    user_id: int,
    body: RoleUpdate,
    admin: dict = Depends(require_admin),
    store: Store = Depends(get_store),
) -> WebUserOut:
    """Alt-Weg: EINE Rolle setzen — sie ersetzt alle anderen.

    Bleibt bestehen, weil die im App Store ausgelieferte iOS-App genau diesen
    Aufruf schickt (`AdminView.swift`). Ihn zu entfernen hieße dort ein
    Knopf, der wortlos nichts tut. Neue Clients nehmen ``PUT …/roles``.
    """
    return _rollen_setzen(store, admin, user_id,
                          [] if body.role == rollen.DEFAULT_ROLE else [body.role])


@router.put("/users/{user_id}/roles", response_model=WebUserOut)
def set_roles(
    user_id: int,
    body: RolesUpdate,
    admin: dict = Depends(require_admin),
    store: Store = Depends(get_store),
) -> WebUserOut:
    """Die Rollen eines Kontos setzen — die vollständige Liste.

    ``[]`` heißt „nur noch die Standardrolle": Sie hat jedes Konto ohnehin und
    steht deshalb nie in der Liste (siehe ``kern/roles.py``).
    """
    return _rollen_setzen(store, admin, user_id,
                          [r for r in body.roles if r != rollen.DEFAULT_ROLE])


@router.put("/users/{user_id}/status", response_model=WebUserOut)
def set_status(
    user_id: int,
    body: StatusUpdate,
    background: BackgroundTasks,
    admin: dict = Depends(require_admin),
    store: Store = Depends(get_store),
) -> WebUserOut:
    """Ein Konto freischalten ('active') oder abschalten ('disabled').

    ``pending`` wird als ``disabled`` gelesen: Die im App Store ausgelieferte
    Admin-Ansicht schickt beim „Sperren" noch den alten Wert, und ein 400 dort
    hieße, dass Sperren aus der App nicht mehr geht. Gespeichert wird immer der
    neue Wert — sonst entstünde genau der Zustand wieder, den die Trennung
    beseitigt: ein bestätigtes Konto auf ``pending``.
    """
    if body.status not in ("active", "disabled", "pending"):
        raise HTTPException(status.HTTP_400_BAD_REQUEST,
                            "Status muss 'active' oder 'disabled' sein.")
    neuer_stand = "active" if body.status == "active" else "disabled"
    target = store.get_web_user_by_id(user_id)
    if not target:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "Nutzer*in nicht gefunden.")
    if target["id"] == admin["id"] and neuer_stand != "active":
        raise HTTPException(status.HTTP_400_BAD_REQUEST, "Du kannst dich nicht selbst sperren.")
    store.set_web_user_status(user_id, neuer_stand)
    # Notify the user only on the transition into 'active' (not on re-saves/no-ops).
    if neuer_stand == "active" and target.get("status") != "active":
        background.add_task(_send_activation_email, target.get("email", ""),
                            int(target["id"]))
    return WebUserOut(**store.get_web_user_by_id(user_id))


@router.put("/users/{user_id}/limits")
def set_limits(
    user_id: int,
    body: LimitsUpdate,
    _admin: dict = Depends(require_admin),
    store: Store = Depends(get_store),
) -> AdminLimits:
    """Frage-Limits je Konto (Tims Wunsch 10.08.): Recherche-Tageskontingent
    (None = Standard, 0 = unbegrenzt, N = eigenes Limit) und Befreiung von den
    Rate-Limitern der Frage-Endpoints — z. B. für Power-Nutzer oder Tests."""
    if not store.get_web_user_by_id(user_id):
        raise HTTPException(status.HTTP_404_NOT_FOUND, "Nutzer*in nicht gefunden.")
    store.set_web_user_limits(user_id, body.deep_limit, body.limits_unlocked)
    u = store.get_web_user_by_id(user_id)
    return {"deep_limit": u.get("deep_limit"), "limits_unlocked": bool(u.get("limits_unlocked"))}


@router.put("/users/{user_id}/council-person")
def set_council_person(
    user_id: int,
    body: CouncilPersonChoice,
    _admin: dict = Depends(require_admin),
    store: Store = Depends(get_store),
    council: CouncilStore = Depends(get_council_store),
) -> AdminCouncilLink:
    """Which council member an account belongs to, where name and address do
    not say. It only sorts the committees in the tools."""
    user = store.get_web_user_by_id(user_id)
    if not user:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "Nutzer*in nicht gefunden.")
    person = own_committees.person_id(council, body.slug)
    store.set_council_person(user_id, person)
    return own_committees.admin_link(council, {**user, "council_person_id": person})


# ---- Themen-Dubletten (council.aliases) ----
@router.get("/entity-aliases")
def list_entity_aliases(
    _admin: dict = Depends(require_admin),
    store: CouncilStore = Depends(get_council_store),
) -> AdminAliasList:
    """Zusammengeführte Themen mit Quelle und Begründung, für die Durchsicht."""
    return {"aliases": store.list_entity_aliases()}


@router.post("/entity-aliases", response_model=EntityAliasOut)
def set_entity_alias(
    body: EntityAliasIn,
    _admin: dict = Depends(require_admin),
    store: CouncilStore = Depends(get_council_store),
) -> EntityAliasOut:
    """Zwei Themen von Hand zusammenführen.

    Von Hand gesetzte Zuordnungen überschreibt der automatische Lauf nicht mehr.
    Die Themen werden sofort neu abgeleitet, damit die Wirkung sichtbar ist.
    """
    if body.slug == body.canonical_slug:
        raise HTTPException(status.HTTP_400_BAD_REQUEST,
                            "Ein Thema kann nicht auf sich selbst zeigen.")
    known = store.known_entity_slugs()
    for slug in (body.slug, body.canonical_slug):
        if slug not in known:
            raise HTTPException(status.HTTP_404_NOT_FOUND, f"Unbekanntes Thema: {slug}")
    # Erst schreiben, dann auf Zyklen prüfen — resolve_chains verwirft sie, was
    # hier ein stiller Datenverlust wäre.
    store.delete_entity_alias(body.slug)
    store.save_entity_aliases([(body.slug, body.canonical_slug, "manuell",
                                (body.reason or "").strip()[:200],
                                datetime.now().isoformat(timespec="seconds"))])
    if body.slug not in store.entity_aliases():
        store.delete_entity_alias(body.slug)
        raise HTTPException(status.HTTP_400_BAD_REQUEST,
                            "Das ergäbe einen Ringschluss zwischen Themen.")
    store.rebuild_entities_from_obs()
    row = next((r for r in store.list_entity_aliases() if r["slug"] == body.slug), None)
    if not row:
        raise HTTPException(status.HTTP_500_INTERNAL_SERVER_ERROR, "Zuordnung nicht gespeichert.")
    return EntityAliasOut(**row)


@router.delete("/entity-aliases/{slug}")
def delete_entity_alias(
    slug: str,
    _admin: dict = Depends(require_admin),
    store: CouncilStore = Depends(get_council_store),
) -> AdminAliasDeleted:
    """Eine Zusammenführung aufheben — das Thema erscheint wieder eigenständig.

    Möglich, weil die Roh-Beobachtungen unangetastet bleiben und die Themen
    daraus neu abgeleitet werden.
    """
    if not store.delete_entity_alias(slug):
        raise HTTPException(status.HTTP_404_NOT_FOUND, "Zuordnung nicht gefunden.")
    n_entities, _ = store.rebuild_entities_from_obs()
    return {"ok": True, "entities": n_entities}


# ---- Ortskandidaten ---------------------------------------------------------

@router.get("/place-candidates")
def place_candidates(
    review_status: str = Query("pending", alias="status",
                               pattern="^(pending|concrete|approved|alias|rejected|all)$"),
    limit: int = Query(200, ge=1, le=500),
    min_decisions: int = Query(3, ge=1, le=100),
    _admin: dict = Depends(require_admin),
    store: CouncilStore = Depends(get_council_store),
) -> AdminPlaceCandidates:
    """Automatisch gefundene, noch nicht statisch katalogisierte Orte prüfen."""
    items = store.location_candidates(
        review_status, limit=limit, min_decisions=min_decisions)
    return {"candidates": items, "status": review_status}


@router.put("/place-candidates/{location_slug}")
def review_place_candidate(
    location_slug: str,
    body: PlaceReviewIn,
    admin: dict = Depends(require_admin),
    store: CouncilStore = Depends(get_council_store),
) -> AdminPlaceCandidate:
    try:
        return store.review_location_candidate(
            location_slug, status=body.status, place_id=body.place_id,
            name=body.name, kind=body.kind, parent_id=body.parent_id,
            aliases=body.aliases, description=body.description,
            source_url=body.source_url, quiz_enabled=body.quiz_enabled,
            canonical_place_id=body.canonical_place_id, note=body.note,
            updated_by=admin.get("email"),
        )
    except KeyError as exc:
        raise HTTPException(status.HTTP_404_NOT_FOUND,
                            "Ortskandidat nicht gefunden.") from exc
    except ValueError as exc:
        raise HTTPException(status.HTTP_400_BAD_REQUEST, str(exc)) from exc


@router.delete("/place-candidates/{location_slug}")
def reopen_place_candidate(
    location_slug: str,
    _admin: dict = Depends(require_admin),
    store: CouncilStore = Depends(get_council_store),
) -> Ok:
    if not store.delete_location_review(location_slug):
        raise HTTPException(status.HTTP_404_NOT_FOUND, "Prüfung nicht gefunden.")
    return {"ok": True}


# ------------------------------------------------------------- Live-Probe

#: Nur eine Probe zugleich: Jede öffnet einen eigenen Gladia-Strom (0,75 $ je
#: Stunde) und einen ffmpeg-Prozess.
_LIVE_PROBE_LOCK = threading.Lock()
LIVE_PROBE_MAX_SECONDS = 600


@router.get("/live-probe", response_class=EventStreamResponse, responses=SSE_LIVE_PROBE)
def live_probe(request: Request,
               seconds: int = Query(120, ge=10, le=LIVE_PROBE_MAX_SECONDS),
               user: dict = Depends(require_admin)) -> StreamingResponse:
    """Der O1-Stream als Transkript, Äußerung für Äußerung — die Generalprobe
    der Streaming-Transkription (``council/stream_stt``) im Admin-Panel.

    Tims Wunsch 06.09.2026: „auf der dev-Seite mal das Transkript des
    aktuellen O1-Programms anzeigen". Was hier ankommt, kommt genauso in der
    Ratssitzung an: derselbe ffmpeg, derselbe Websocket, dieselbe Wortliste
    (hier ohne Namen — es gibt keine Sitzung). Höchstens zehn Minuten, eine
    Probe zugleich; verlässt der Browser die Seite, endet die Aufnahme.

    Ein GET mit Kosten (Gladia, ffmpeg): Ein Link auf einer fremden Seite
    startete die Probe sonst in der Sitzung des Admins (zweite Prüfung
    10/2026, F14). Das Panel ruft von der eigenen Seite aus.
    """
    kein_fremder_aufruf(request)
    if not stream_stt.configured():
        raise HTTPException(status.HTTP_503_SERVICE_UNAVAILABLE,
                            "GLADIA_API_KEY fehlt — Streaming ist auf diesem Server aus.")
    if not _LIVE_PROBE_LOCK.acquire(blocking=False):
        raise HTTPException(status.HTTP_409_CONFLICT, "Es läuft schon eine Probe.")

    events: queue.Queue = queue.Queue()
    stop = threading.Event()
    t0 = time.monotonic()

    def on_segment(start: float, end: float, text: str) -> None:
        events.put({"type": "segment", "start": round(start, 1), "end": round(end, 1),
                    "text": text, "wall": round(time.monotonic() - t0, 1)})

    def run() -> None:
        try:
            events.put({"type": "status", "text": "verbunden — warte auf die erste Äußerung"})
            segs = stream_stt.record_and_transcribe(
                on_segment=on_segment, max_seconds=seconds, people=[], stop=stop)
            events.put({"type": "done", "segments": len(segs),
                        "seconds": round(time.monotonic() - t0)})
        except Exception as exc:  # noqa: BLE001 — dem Client sagen, dann Schluss
            logger.exception("Live-Probe fehlgeschlagen")
            events.put({"type": "error", "message": str(exc)[:200]})
        finally:
            events.put(None)

    threading.Thread(target=run, daemon=True).start()

    def gen():
        # Vorspann: 2 KB Kommentar. Zwischen Browser und Backend liegen zwei
        # Proxys (Edge-Caddy, Next-Rewrite); ein Puffer, der erst ab ein paar
        # Kilobyte weiterreicht, hielte den 80-Byte-Statusrahmen sonst zurück,
        # bis Minuten später die erste Äußerung kommt — Tims Befund 06.09.
        # auf dev: „dort steht nur verbinde …". Die Frage-Antwort (/council/
        # ask) merkt davon nichts, sie schickt sofort Token für Token.
        yield ":" + " " * 2048 + "\n\n"
        try:
            while True:
                try:
                    ev = events.get(timeout=5)
                except queue.Empty:
                    yield ": ping\n\n"   # hält Proxy und Browser bei der Stange
                    continue
                if ev is None:
                    break
                yield "data: " + json.dumps(ev, ensure_ascii=False) + "\n\n"
        finally:
            stop.set()
            _LIVE_PROBE_LOCK.release()

    return StreamingResponse(gen(), media_type="text/event-stream",
                             headers={"Cache-Control": "no-cache, no-transform",
                                      "X-Accel-Buffering": "no"})
