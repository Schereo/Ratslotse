"""User feedback → email to the operator."""
from __future__ import annotations

import html as _html
import logging

from fastapi import APIRouter, Depends, HTTPException, Request, status

from kern.digest_email import render_html_email

from ..mailprotokoll import protokolliere
from kern.email import send_email
from kern.store import Store

from ..config import get_settings
from ..antworten import Ok
from ..deps import get_council_store, get_store, require_active
from ..ratelimit import (
    client_error_limiter, feedback_limiter, page_view_limiter, support_limiter, ui_event_limiter,
)
from ..clients import client_kind
from ..schemas import (
    ActivityEventIn, ActivityPageIn, BotHitsIn, ClientErrorIn, FeedbackIn, PageViewIn, SupportIn,
)

logger = logging.getLogger("ratslotse.web.feedback")

router = APIRouter(prefix="/api/feedback", tags=["feedback"])

_KIND_LABELS = {
    "feature": "Feature-Vorschlag",
    "bug": "Fehler",
    "other": "Sonstiges",
    "konto": "Konto & Anmeldung",
}

# Anonyme Kontaktanfragen haben kein Konto, `feedback.owner_id` ist aber
# NOT NULL. 0 ist im Schema schon die etablierte „gehört niemandem"-Kennung
# (siehe `topics.owner_id DEFAULT 0`) — und weil `delete_web_user` über echte
# owner_ids löscht, bleibt eine Support-Anfrage erhalten, wenn ihr Absender
# später doch ein Konto anlegt und wieder löscht.
_KEIN_KONTO = 0


def _mail_bauen(title: str, kind_label: str, absender: str, message: str) -> tuple[str, str]:
    """Baut (html, text) für eine Benachrichtigungs-Mail an den Betreiber."""
    msg_html = _html.escape(message).replace("\n", "<br>")
    html_body = render_html_email(
        title,
        f"<p style='margin:0 0 2px'><b>Art:</b> {_html.escape(kind_label)}</p>"
        f"<p style='margin:0 0 14px'><b>Von:</b> {_html.escape(absender)}</p>"
        "<div style='white-space:pre-wrap;border-left:3px solid #e2e8f0;padding-left:12px;"
        f"color:#334155;line-height:1.6'>{msg_html}</div>",
        held="feedback",
        kicker="Posteingang",
        title=title,
        # Nur versprechen, was die Mail hält: reply_to setzen die Aufrufer nur,
        # wenn eine echte Absenderadresse bekannt ist.
        fusszeile=("Antworten geht direkt: Die Antwortadresse dieser E-Mail "
                   "ist die der absendenden Person.") if "@" in absender else "",
    )
    text_body = f"{title} ({kind_label}) von {absender}:\n\n{message}\n"
    return html_body, text_body


@router.post("")
def submit_feedback(
    request: Request,
    body: FeedbackIn,
    user: dict = Depends(require_active),
    store: Store = Depends(get_store),
) -> Ok:
    """Email the operator a piece of user feedback. Reply-to is the user's address so
    the operator can answer directly. Best-effort: never surfaces email config to the user.

    Gebremst je Konto (``feedback_limiter``): Jede Einreichung ist eine Mail."""
    feedback_limiter.check(request, subject=user["id"])
    settings = get_settings()
    recipient = settings.feedback_email or settings.web_admin_email
    kind_label = _KIND_LABELS.get(body.kind, body.kind)
    user_email = (user.get("email") or "").strip()

    # Zuerst ablegen, dann mailen: Der Mailversand ist der unzuverlässige Teil
    # (fremder Dienst, fehlender Key). Andersherum ginge Feedback verloren,
    # sobald Resend zickt — und genau dagegen ist die Kopie im Admin-Panel da.
    try:
        store.add_feedback(user["id"], user_email or None, body.kind, body.message)
    except Exception:  # noqa: BLE001 — Speichern darf den Absender nie scheitern lassen
        logger.exception("feedback konnte nicht gespeichert werden (from=%s)", user_email)

    if not settings.resend_api_key or not recipient:
        logger.warning("feedback received but email not configured (kind=%s, from=%s)", body.kind, user_email)
        return {"ok": True}

    html_body, text_body = _mail_bauen("Neues Feedback", kind_label, user_email or "unbekannt", body.message)
    betreff = f"Ratslotse-Feedback: {kind_label}"
    try:
        mid = send_email(
            recipient, betreff, html_body, text=text_body,
            reply_to=user_email if "@" in user_email else None,
            api_key=settings.resend_api_key, sender=settings.email_from,
        )
        # Ohne Konto-Id: Die Mail geht an den Betrieb, nicht an eine Person mit
        # Konto — sie steht in der Gesamtstatistik, in keiner Personen-Ansicht.
        protokolliere(None, "admin_fyi", betreff, message_id=mid, store=store)
    except Exception:  # noqa: BLE001 — a failed feedback mail must not error the user
        logger.exception("feedback email failed (from=%s)", user_email)
        protokolliere(None, "admin_fyi", betreff, ok=False, store=store)
    return {"ok": True}


@router.post("/contact", status_code=status.HTTP_202_ACCEPTED)
def submit_support(
    request: Request,
    body: SupportIn,
    store: Store = Depends(get_store),
) -> Ok:
    """Kontaktformular der Hilfe-Seite — **ohne Anmeldung**.

    Bewusst öffentlich: Der Feedback-Dialog oben hängt am eingeloggten Konto und
    hilft damit ausgerechnet dem nicht, der sich nicht anmelden kann. Genau
    diesen Weg verlangt Apples Richtlinie 1.5 für die Support-URL.

    Der Preis der Öffentlichkeit sind Bots, dagegen stehen drei Dinge:
    IP-Limit, Honigtopf und die 4000-Zeichen-Grenze aus dem Schema.
    """
    support_limiter.check(request)

    # Honigtopf gefüllt ⇒ Bot. Wir antworten wie im Erfolgsfall, damit das
    # Skript keinen Unterschied misst und nichts zu optimieren hat.
    if body.website.strip():
        logger.info("support-kontakt: honigtopf ausgelöst, verworfen")
        return {"ok": True}

    settings = get_settings()
    recipient = settings.feedback_email or settings.web_admin_email
    kind_label = _KIND_LABELS.get(body.kind, body.kind)
    absender = body.email.strip()

    # Gleiche Reihenfolge wie beim Feedback — und hier wiegt sie schwerer: Eine
    # Support-Anfrage kommt oft von jemandem, der gerade nicht reinkommt. Ginge
    # sie mit einem Resend-Aussetzer verloren, wäre die Person still ausgesperrt.
    try:
        store.add_feedback(_KEIN_KONTO, absender, body.kind, body.message)
    except Exception:  # noqa: BLE001 — Speichern darf den Absender nie scheitern lassen
        logger.exception("support-kontakt konnte nicht gespeichert werden (from=%s)", absender)

    if not settings.resend_api_key or not recipient:
        logger.warning("support-kontakt received but email not configured (kind=%s, from=%s)",
                       body.kind, absender)
        return {"ok": True}

    html_body, text_body = _mail_bauen("Anfrage über die Hilfe-Seite", kind_label, absender, body.message)
    betreff = f"Ratslotse-Hilfe: {kind_label}"
    try:
        mid = send_email(
            recipient, betreff, html_body, text=text_body,
            reply_to=absender,
            api_key=settings.resend_api_key, sender=settings.email_from,
        )
        protokolliere(None, "admin_fyi", betreff, message_id=mid, store=store)
    except Exception:  # noqa: BLE001 — ein gescheiterter Mailversand darf den Absender nicht treffen
        logger.exception("support-kontakt email failed (from=%s)", absender)
        protokolliere(None, "admin_fyi", betreff, ok=False, store=store)
    return {"ok": True}


# Bewusst ein eigener Router ohne das `/api/feedback`-Präfix: Die Meldung ist
# kein Feedback, sie kommt nicht von einem Menschen und braucht kein Konto.
client_errors_router = APIRouter(prefix="/api/client-errors", tags=["client-errors"])


@client_errors_router.post("")
def melden(payload: ClientErrorIn, request: Request,
           store: Store = Depends(get_store)) -> Ok:
    """Ein Fehler aus dem Browser — dieselbe Tabelle wie die des Backends.

    **Warum offen (ohne Konto).** Ein Fehler kann jeden treffen, auch jemanden
    ohne Anmeldung, und gerade der Anmeldebildschirm ist eine Stelle, an der
    etwas kaputtgehen kann. Ein Sammler, der genau dort schweigt, verfehlt
    seinen Zweck.

    **Was das kostet und wie es begrenzt ist.** Offen heißt fremde Eingabe:
    Jeder kann hierher schreiben. Dagegen stehen drei Dinge — die Bremse je
    Adresse, die Längengrenzen im Schema und die Säuberung in
    ``kern/fehler.py``. Eine erfundene Meldung erzeugt eine eigene Zeile im
    Panel und vermischt sich nicht mit echten; mehr Schaden kann sie nicht
    anrichten.

    **Immer 200.** Wer einen Fehler meldet, hat schon einen — ein zweiter
    (weil unsere Bremse greift oder die Nutzlast krumm ist) hilft niemandem
    und erzeugte im Browser nur eine weitere Fehlermeldung, die gemeldet
    werden will.
    """
    try:
        client_error_limiter.check(request)
    except HTTPException:
        return {"ok": True}

    try:
        from kern.fehler import browser_aufbereiten

        store.merke_request_fehler(
            browser_aufbereiten(payload.model_dump(), payload.route or "/"))
    except Exception:  # noqa: BLE001 — der Sammler bleibt folgenlos
        logger.exception("Browser-Fehler ließ sich nicht festhalten")
    return {"ok": True}


# Ebenfalls ein eigener Router ohne Präfix: Ein Seitenaufruf ist kein Feedback.
page_views_router = APIRouter(prefix="/api/page-views", tags=["page-views"])


@page_views_router.post("")
def seitenaufruf(payload: PageViewIn, request: Request,
                 store: Store = Depends(get_store)) -> Ok:
    """Einen Seitenaufruf zählen — anonym, aggregiert, ohne Kennung.

    **Warum offen (ohne Konto).** Genau die Nutzung ohne Anmeldung war bisher
    unsichtbar: Startseite, geteilte Beschlüsse, Changelog. Ein Zähler, der
    erst nach dem Anmelden anspringt, beantwortet die Frage nicht, für die er
    gebaut ist.

    **Was gespeichert wird.** Tag, Seitenmuster aus der Positivliste, Client
    und das Ja/Nein „war jemand angemeldet". Kein Konto, keine Kennung, keine
    Query, kein Referrer, keine IP — ``kern/seitenaufrufe.py`` begründet jedes
    Feld einzeln, ``tests/test_seitenaufrufe.py`` hält die Liste fest. For
    visits without account and referrer the network operator and the browser
    family are counted as sums per day (``visit_networks``).

    **Ohne Cookie, ohne Kontoauflösung.** Ob jemand angemeldet war, sagt der
    Client selbst (``logged_in``); der Server schaut dafür in kein Token und
    in keine Kontotabelle. Das ist strenger als ``optional_user`` und macht
    den Endpunkt zugleich billiger. Ein Client, der lügt, verschiebt eine
    grobe Statistik — Rechte hängen an keiner dieser Zahlen.

    **Immer 200.** Ein Zähler, der einem Browser einen Fehler zurückgibt,
    erzeugt eine Fehlermeldung über eine Zählung — das hilft niemandem.
    """
    try:
        page_view_limiter.check(request)
    except HTTPException:
        return {"ok": True}

    try:
        from kern import seitenaufrufe as sa
        from kern import traffic

        route = sa.normalisieren(payload.route)
        store.merke_seitenaufruf(
            route,
            sa.client_normalisieren(payload.client),
            angemeldet=bool(payload.logged_in),
            erster=bool(payload.first),
        )
        # Where the visit came from — once per tab, as a category only. The
        # referrer host and utm value end here; kern/traffic.py says why.
        if payload.first:
            store.count_visit_source(
                traffic.classify_source(payload.ref_host, payload.utm, from_mail=bool(payload.von)),
                route)
        # Did the visit go on? The first page counts a visit, the second page
        # of the same tab counts it as continued (``visit_depth``). The admin
        # panel shows visits of exactly one page with no referrer next to the
        # main figures, not in them — people with a bookmark and unrecognised
        # programs look alike there.
        if payload.entry and payload.first:
            store.count_visit_depth(payload.entry, angemeldet=bool(payload.logged_in))
            # Without account and referrer also the network and the browser
            # family — the group programs hide in. The address ends in the
            # local lookup, the user agent in its family (``visit_networks``).
            if payload.entry == "direct" and not payload.logged_in:
                from kern import ip_networks
                kind, network = ip_networks.lookup(request.client.host if request.client else None)
                store.count_visit_network(network, kind,
                                          traffic.classify_browser(request.headers.get("user-agent")))
        elif payload.entry and payload.second:
            store.count_visit_depth(payload.entry, angemeldet=bool(payload.entry_logged_in),
                                    second=True)
        # Which topic page — only without an account (``topic_page_visits``).
        # A view that is not the first of its tab came from a page of ours.
        if payload.topic and not payload.logged_in:
            _count_topic_page(store, payload.topic, (
                traffic.classify_source(payload.ref_host, payload.utm, from_mail=bool(payload.von))
                if payload.first else "internal"))
        if payload.topic_entry and (payload.second or route == "/register"):
            e = payload.topic_entry
            quelle = traffic.classify_source(e.ref_host, e.utm, from_mail=e.mail)
            if payload.second:
                _count_topic_page(store, e.topic, quelle, step="continued")
            if route == "/register":
                _count_topic_page(store, e.topic, quelle, step="signup")
        # Kam der Aufruf aus einer Mail, wird er ZUSÄTZLICH gezählt — in einer
        # eigenen Tabelle, wieder ohne Konto. Erst diese Zahl neben der oberen
        # beantwortet, ob die Mails jemanden zurückholen oder ob die Leute
        # ohnehin vorbeikommen.
        if payload.von:
            store.merke_mail_rueckkehr(payload.von, angemeldet=bool(payload.logged_in))
    except Exception:  # noqa: BLE001 — die Zählung bleibt folgenlos
        logger.exception("Seitenaufruf ließ sich nicht zählen")
    return {"ok": True}


def _count_topic_page(store: Store, slug: str, source: str, step: str = "views") -> None:
    """Count a view of a topic page under the topic's own slug: a merged or
    neighbouring slug counts for the page it leads to, a slug nothing in the
    council archive carries is dropped — no foreign text becomes a row."""
    from contextlib import contextmanager

    from council import themenakten

    dossier = themenakten.get_dossier_by_page_slug(slug)
    if dossier is not None:
        store.count_topic_page(themenakten.dossier_page_slug(dossier), source, curated=True, step=step)
        return
    with contextmanager(get_council_store)() as council:
        kanonisch = council.entity_aliases().get(slug, slug)
        if council.entity_name(kanonisch) is None:
            return
        link = themenakten.dossier_link_for_entity(council, kanonisch)
    store.count_topic_page(link["page_slug"] if link else kanonisch, source, curated=bool(link), step=step)


def _from_this_host(request: Request) -> bool:
    """True only for a request that did not pass the reverse proxy.

    Caddy sets ``X-Forwarded-For`` on every request it passes on (it is how
    the rate limits learn the real address), and the backend only listens on
    the loopback interface. A call from the Next.js server to ``BACKEND_URL``
    carries neither — that is the one caller this endpoint is for.
    """
    host = request.client.host if request.client else ""
    return host in ("127.0.0.1", "::1", "localhost") and "x-forwarded-for" not in request.headers


@page_views_router.post("/bots", responses={403: {"description": "Not from this host"}})
def bot_hits(payload: BotHitsIn, request: Request, store: Store = Depends(get_store)) -> Ok:
    """Crawler requests, reported by the Next.js proxy once a minute.

    Crawlers run no JavaScript, so the browser-side counter above never sees
    them. The proxy forwards bot-like user agents with the path and a count;
    here they become a category and a page kind (``kern/traffic.py``), and the
    user agent is dropped. A user agent that matches no category is not
    counted at all.

    **Only from this host.** Everyone else gets 403 — otherwise anyone could
    write crawler numbers. There is no account and no token: the caller is
    the frontend server next door.
    """
    if not _from_this_host(request):
        raise HTTPException(status.HTTP_403_FORBIDDEN, "Nur vom Frontend-Server.")
    from collections import Counter

    from kern import traffic

    summed: Counter[tuple[str, str]] = Counter()
    for hit in payload.hits:
        bot = traffic.classify_bot(hit.ua)
        if bot:
            summed[(bot, traffic.bot_page(hit.path))] += hit.n
    try:
        store.count_bot_hits([(bot, page, n) for (bot, page), n in summed.items()])
    except Exception:  # noqa: BLE001 — a lost minute of crawler counts costs nothing
        logger.exception("Crawler-Abrufe ließen sich nicht zählen")
    return {"ok": True}


# Bereiche je Konto (seit 11/2026, Tims Entscheidung 09.11.): Was ein Konto an
# einem Tag ungefähr gemacht hat, für das Admin-Panel. Eigener Router, weil der
# Seitenaufruf oben bewusst anonym bleibt.
activity_router = APIRouter(prefix="/api/activity", tags=["activity"])


@activity_router.post("/page")
def bereich_gesehen(payload: ActivityPageIn, request: Request,
                    user: dict = Depends(require_active),
                    store: Store = Depends(get_store)) -> Ok:
    """Den Bereich eines Seitenwechsels für dieses Konto zählen.

    Gespeichert wird nur ``area:<bereich>`` je Tag in ``user_activity`` — kein
    Pfad, keine Query, keine Uhrzeit (``kern/activity_areas.py``). Ein Pfad
    ohne Bereich wird nicht gezählt. **Immer 200**, wie der Seitenaufruf: Ein
    Zähler erzeugt keine Fehlermeldung.

    Since 12/2026 the same call carries ``von`` when the account came through
    a link in one of our mails; it is counted as ``mail:<anlass>`` — the kind
    of mail, independent of whether the page has an area
    (``kern/mail_links.py``).
    """
    from kern import activity_areas, mail_links
    from kern.store import mail_anlass

    client = client_kind(request)
    bereich = activity_areas.area_for(payload.route)
    if bereich:
        store.record_activity(user["id"], activity_areas.PREFIX + bereich, client, warten=False)
    if payload.von:
        store.record_activity(user["id"], mail_links.ACTIVITY_PREFIX + mail_anlass(payload.von),
                              client, warten=False)
    return {"ok": True}


#: Was die Oberfläche als Handlung melden darf — und wie es im Zähler heißt.
#: Eine Positivliste, damit die Tabelle nicht mit erfundenen Namen wächst
#: (dieselbe Bauform wie ``ASSISTANT_EVENTS`` für Lottis Fenster).
#:
#: Die Befehlspalette steht zweimal da, weil sie zwei Eingänge hat, die
#: Verschiedenes sagen: Am Schreibtisch öffnet sie ⌘K oder der Knopf neben dem
#: Logo — das ist die Abkürzung für Geübte. Auf dem Telefon öffnet sie die Lupe
#: in der Kopfzeile, und die tippt an, wer schlicht suchen will. In einer Zahl
#: zusammen bliebe Tims Frage vom 22.11.2026 offen („die wird von keinem
#: genutzt").
UI_EVENTS: dict[str, str] = {
    "palette_desktop": "command_palette_desktop",
    "palette_mobile": "command_palette_mobile",
    # Die Frage nach E-Mails: im Assistenten (letzter Schritt) und als
    # Nachfrage in der App. „Gezeigt" gehört dazu — ohne den Nenner sagt
    # die Zahl der Zusagen nichts.
    "setup_mail_shown": "setup_mail_shown",
    "setup_mail_yes": "setup_mail_yes",
    "setup_mail_no": "setup_mail_no",
    "mail_ask_shown": "mail_ask_shown",
    "mail_ask_yes": "mail_ask_yes",
    "mail_ask_no": "mail_ask_no",
    # „Nächstes Mal ohne Passwort?“ after signing in with a password.
    "passkey_ask_shown": "passkey_ask_shown",
    "passkey_ask_yes": "passkey_ask_yes",
    "passkey_ask_no": "passkey_ask_no",
    # Der Hinweis „Klingt nach einer Frage“ in Suche und Befehlspalette
    # (Wirkungsmessung `suche-frage-uebergabe`).
    "search_question_shown": "search_question_shown",
    "search_question_taken": "search_question_taken",
    # A hit of the decision search opened, on its page or in the preview — with
    # words in the field, in the old and the new list (impact measurement
    # `suche-vorgaenge`).
    "search_hit_opened": "search_hit_opened",
    # „Zuletzt geändert" an einer anstehenden Sitzung: gezeigt, zum Punkt
    # gesprungen, neue Anlage geöffnet (Wirkungsmessung `aenderungen-verlinkt`).
    "agenda_changes_shown": "agenda_changes_shown",
    "agenda_change_jump": "agenda_change_jump",
    "agenda_change_attachment": "agenda_change_attachment",
    # A session in the iOS app (impact measurement `app-sitzung`): opened, and
    # an item opened from its agenda.
    "app_session_shown": "app_session_shown",
    "app_session_item": "app_session_item",
    # Following along in the iOS app (impact measurement `app-mitlesen`): the
    # page opened, a transcript of one item saved — never what it says.
    "app_follow_shown": "app_follow_shown",
    "app_transcript_saved": "app_transcript_saved",
    # "Steht an" on the topic cards (impact measurement `themen-steht-an`):
    # shown once per visit with at least one coming item, opened per click.
    "topic_upcoming_shown": "topic_upcoming_shown",
    "topic_upcoming_opened": "topic_upcoming_opened",
    # Start questions about the own topics on the empty question page (impact
    # measurement `themen-fragen`): shown once per visit, taken per tap.
    "topic_question_shown": "topic_question_shown",
    # The page "Parteien" (impact measurement `parteien-seite`): once per visit
    # each — a faction's row opened, a passage of a programme opened.
    "faction_opened": "faction_opened",
    "programme_dispute_opened": "programme_dispute_opened",
    # The page "Trends" (impact measurement `trends-seite`): another
    # topic than the first chosen, another word counted through the years, a
    # decision opened from the piles or from what a chart names.
    "trend_topic_opened": "trend_topic_opened",
    "trend_word_counted": "trend_word_counted",
    "trend_decision_opened": "trend_decision_opened",
    "trend_example_opened": "trend_example_opened",
    # The page "Personen" (impact measurement `personen-uebersicht`): the plates
    # sorted another way, a topic chosen, somebody's page opened from a plate.
    "roster_regrouped": "roster_regrouped",
    "roster_topic_chosen": "roster_topic_chosen",
    "roster_person_opened": "roster_person_opened",
    # The page "Pläne" (impact measurement `plaene`): a row opened, a decision
    # opened from the time band, the prepared question taken.
    "plan_row_opened": "plan_row_opened",
    "plan_mark_opened": "plan_mark_opened",
    "plan_question_taken": "plan_question_taken",
    "topic_question_taken": "topic_question_taken",
    # The agenda as a list (impact measurement `tagesordnung-liste`): shown,
    # an item opened from it, and the search over the agenda used.
    "agenda_list_shown": "agenda_list_shown",
    "agenda_list_opened": "agenda_list_opened",
    "agenda_searched": "agenda_searched",
    # „Heute" (impact measurement `heute-neu`): the page, the line with new
    # hits, and the three ways on from there.
    "today_shown": "today_shown",
    "today_opened": "today_opened",
    "today_hits_shown": "today_hits_shown",
    "today_hits_opened": "today_hits_opened",
    "today_question_asked": "today_question_asked",
    "today_topic_opened": "today_topic_opened",
    # The bell "Bescheid" (impact measurement `bescheid`): drawn for an account,
    # once per page load, and a report switched on there.
    "bescheid_shown": "bescheid_shown",
    "bescheid_on": "bescheid_on",
    # The page of a decision with its tabs (impact measurement `beschluss-kopf`):
    # opened; from there another tab or a source; a source alone. Once per page
    # view each — never which tab, never which document.
    "decision_page_shown": "decision_page_shown",
    "decision_page_more": "decision_page_more",
    "decision_page_source": "decision_page_source",
    # Where an agenda item comes from and goes to (impact measurement
    # `sitzung-vorbereitung`): shown once per item page that has any of it, and
    # followed — a station, a template named in the text, the topic page.
    "item_path_shown": "item_path_shown",
    "item_path_opened": "item_path_opened",
    # The list "Mehr dazu" under an answer (impact measurement
    # `antwort-aufgeraeumt`): shown once per answer, and which block was opened.
    "answer_more_shown": "answer_more_shown",
    "answer_more_timeline": "answer_more_timeline",
    "answer_more_parties": "answer_more_parties",
    "answer_more_chart": "answer_more_chart",
    "answer_more_money": "answer_more_money",
    "answer_more_outlook": "answer_more_outlook",
    "answer_more_map": "answer_more_map",
    "answer_more_speeches": "answer_more_speeches",
    "answer_more_attachments": "answer_more_attachments",
    "answer_more_press": "answer_more_press",
}


@activity_router.post("/event")
def ui_event(payload: ActivityEventIn, request: Request,
             user: dict = Depends(require_active),
             store: Store = Depends(get_store)) -> Ok:
    """Eine Handlung in der Oberfläche zählen — je Konto und Tag.

    **Was NICHT mitgeht:** kein Zeitpunkt, keine Seite, keine Eingabe. Nur
    welche Handlung es war. Ein unbekannter Name wird abgewiesen statt still
    gezählt: Sonst entstünde aus einem Tippfehler eine Zeile, die in keiner
    Auswertung auftaucht und trotzdem wie ein Wert aussieht.
    """
    feature = UI_EVENTS.get(payload.kind)
    if not feature:
        raise HTTPException(status.HTTP_422_UNPROCESSABLE_ENTITY,
                            f"Unbekanntes Ereignis: {payload.kind!r}")
    ui_event_limiter.check(request, subject=user["id"])
    # The write waits for the write lock (19.12.2026). Until then it gave up at
    # once, like the session counter — but that one carries its count over to
    # the next request, and an event happens once. The setup assistant stores
    # its step and reports "asked about e-mail" in the same instant; on prod 4
    # of 44 accepted events between 09.12. and 18.12.2026 were never stored,
    # and the funnel showed four accounts saying yes to a question that only
    # three had seen. Reproduced locally: 19 of 250 lost, each answered 200.
    store.record_activity(user["id"], feature, client_kind(request))
    return {"ok": True}
