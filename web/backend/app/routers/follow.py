"""Following a topic with nothing but an email address.

A visitor from a search engine reads one decision and leaves. The button
"Kostenlos verfolgen" used to lead to the registration form; hardly anybody
went on from there. Here an address is enough (flag ``folgen-per-mail``):

1. ``POST /api/follow`` sends one mail to the address. It stores nothing and
   answers the same whether there is an account or not.
2. The link in the mail opens ``/folgen#<token>``. Loading the page changes
   nothing: mail scanners open links on their own.
3. ``POST /api/follow/confirm``, on a click there, proves the mailbox. Only now
   something is created: the topic, and for a new address an account without a
   password.

**An account without a way to sign in** is deliberate. It holds the address
and the topics, gets mails about them and nothing else. Whoever wants more
sets a password through "Passwort vergessen" and has an ordinary account with
everything in it. Whoever unsubscribes from all mails has nothing left here
that anybody could reach — then the account goes too
(``routers/unsubscribe.py``).

**No session comes out of the link.** It would sign whoever opens a forwarded
mail into somebody else's account, and following needs none.
"""
from __future__ import annotations

import html
import logging
import sqlite3

from fastapi import APIRouter, BackgroundTasks, Depends, HTTPException, Request, status

from council import follow_topic, themenakten, topic_intel
from council.store import CouncilStore
from kern import features, notify
from kern.digest_email import knopf, render_html_email
from kern.disposable_email import is_disposable
from kern.email import send_email
from kern.store import Store

from ..account_lifecycle import confirm_address, random_password_hash, take_over_unconfirmed
from ..antworten import FollowPreview, Ok
from ..clients import client_kind
from ..config import get_settings
from ..deps import get_council_store, get_store, kein_fremder_aufruf
from ..mailprotokoll import protokolliere
from ..ratelimit import (follow_limiter, follow_link_limiter, follow_target_limiter,
                         follow_total_limiter)
from ..schemas import FollowLinkRequest, FollowRequest
from ..security import FOLLOW_HOURS, create_follow_token, decode_follow_token
from .auth import _notify_admins_registration
from .topics import _erstabgleich_danach

logger = logging.getLogger("ratslotse.web.follow")

router = APIRouter(prefix="/api/follow", tags=["follow"])

#: What "Bescheid geben" promises: on an agenda, and decided.
PROMISED = (notify.N2_THEMA, notify.N3_ERGEBNIS)
#: Kinds that reach every account without anything of its own to go with them.
#: Somebody who left an address for one topic did not ask for these.
NOT_ASKED_FOR = (notify.N6_WOCHE, notify.N7_NEWS, notify.N8_NOTIZ_EINLADUNG)

INVALID = "Dieser Link gilt nicht mehr. Du kannst das Thema auf Ratslotse noch einmal verfolgen."


def _require_flag() -> None:
    if not features.an("folgen-per-mail"):
        raise HTTPException(status.HTTP_404_NOT_FOUND, "Nicht gefunden.")


def _names_on_page(council: CouncilStore, body: FollowRequest) -> list[str]:
    """The topics the named page offers to follow."""
    if body.decision_id is not None:
        decision = council.get_decision(body.decision_id)
        if not decision:
            return []
        topic = follow_topic.topic_of(decision, council.entities_for_decision(body.decision_id))
        return [topic] if topic else []
    if body.topic_slug:
        name = council.entity_name(body.topic_slug)
        if name:
            return [name]
        dossier = themenakten.dossier_for_page(council, body.topic_slug)
        return [dossier.title] if dossier else []
    return []


@router.post("", dependencies=[Depends(kein_fremder_aufruf)])
def request_follow(
    request: Request,
    body: FollowRequest,
    background: BackgroundTasks,
    council: CouncilStore = Depends(get_council_store),
) -> Ok:
    """Send the confirmation mail. The answer never says whether the address
    has an account, or whether a brake held the mail back."""
    _require_flag()
    follow_limiter.check(request)
    wanted = body.name.strip().casefold()
    name = next((n.strip() for n in _names_on_page(council, body) if n.strip().casefold() == wanted), None)
    if not name or topic_intel.looks_like_instruction(name):
        raise HTTPException(status.HTTP_404_NOT_FOUND, "Dieses Thema gibt es auf der Seite nicht.")
    email = str(body.email).lower().strip()
    if is_disposable(email) or email.endswith("@local"):
        return {"ok": True}
    if follow_target_limiter.ist_voll(subject=email):
        logger.info("follow by mail: this address has had its mails for today")
        return {"ok": True}
    if follow_total_limiter.ist_voll(subject="all"):
        logger.warning("follow by mail: hourly limit reached, no mail sent")
        return {"ok": True}
    follow_target_limiter.zaehlen(subject=email)
    follow_total_limiter.zaehlen(subject="all")
    token = create_follow_token(email, name, body.decision_id, None if body.decision_id else body.topic_slug)
    background.add_task(_send_confirmation, email, name, token)
    return {"ok": True}


def _send_confirmation(email: str, name: str, token: str) -> None:
    """Background task: the mail with the link. It says the same with and
    without an account, and carries no name of a person: nobody has proven
    yet whose address this is."""
    settings = get_settings()
    if not settings.resend_api_key:
        return
    link = f"{settings.app_base_url.rstrip('/')}/folgen#{token}"
    subject = f"„{name}“ verfolgen – bitte bestätigen"
    body = render_html_email(
        subject,
        "<p style='margin:0'>Du bekommst eine E-Mail, sobald "
        f"<b>„{html.escape(name)}“</b> im Rat oder in einem Ausschuss auf der Tagesordnung steht "
        "und wenn darüber entschieden wurde.</p>"
        + knopf(link, "Ja, Bescheid geben"),
        anlass="follow_confirm",
        held="willkommen",
        kicker="Ein Klick noch",
        title="Bitte bestätige deine Adresse",
        fusszeile=f"Der Link gilt {FOLLOW_HOURS} Stunden. Warst du das nicht, ignoriere diese "
                  "E-Mail — ohne den Klick speichern wir deine Adresse nicht.",
    )
    text = (
        f"Du bekommst eine E-Mail, sobald „{name}“ im Rat oder in einem Ausschuss auf der "
        "Tagesordnung steht und wenn darüber entschieden wurde.\n\n"
        f"Bitte bestätigen ({FOLLOW_HOURS} Stunden gültig): {link}\n\n"
        "Warst du das nicht, ignoriere diese E-Mail — ohne den Klick speichern wir deine Adresse nicht.\n"
    )
    try:
        mid = send_email(email, subject, body, text=text,
                         api_key=settings.resend_api_key, sender=settings.email_from)
        protokolliere(None, "follow_confirm", subject, message_id=mid)
    except Exception:  # noqa: BLE001 — nobody is waiting for this any more
        logger.exception("follow-by-mail confirmation failed")
        protokolliere(None, "follow_confirm", subject, ok=False)


@router.post("/preview", dependencies=[Depends(kein_fremder_aufruf)])
def preview(request: Request, body: FollowLinkRequest) -> FollowPreview:
    """What the link would follow. Changes nothing."""
    _require_flag()
    follow_link_limiter.check(request)
    wish = decode_follow_token(body.token)
    if not wish:
        return {"valid": False, "name": None, "decision_id": None, "topic_slug": None}
    return {"valid": True, "name": wish["name"], "decision_id": wish["decision_id"],
            "topic_slug": wish["topic_slug"]}


@router.post("/confirm", dependencies=[Depends(kein_fremder_aufruf)])
def confirm(
    request: Request,
    body: FollowLinkRequest,
    background: BackgroundTasks,
    store: Store = Depends(get_store),
) -> Ok:
    """The click on the page: follow the topic, with a new account if need be."""
    _require_flag()
    follow_link_limiter.check(request)
    wish = decode_follow_token(body.token)
    if not wish:
        raise HTTPException(status.HTTP_404_NOT_FOUND, INVALID)
    user, is_fresh = _account_for(store, request, background, wish["email"])
    _promise_mail(store, user["id"], is_fresh)
    if _add_topic(store, background, user["id"], wish["name"]):
        client = client_kind(request)
        store.record_activity(user["id"], "topic_created", client)
        store.record_activity(user["id"], "follow_by_mail", client)
    return {"ok": True}


def _account_for(store: Store, request: Request, background: BackgroundTasks,
                 email: str) -> tuple[dict, bool]:
    """The account of this proven address — found, taken back or created. The
    second value: nobody has settled in here yet, so nothing was chosen."""
    existing = store.get_web_user_by_email(email)
    if existing and existing.get("status") == "disabled":
        raise HTTPException(status.HTTP_403_FORBIDDEN, "Dieses Konto ist gesperrt.")
    if existing is None:
        needs_approval = getattr(get_settings(), "signup_requires_approval", False)
        try:
            user_id = store.create_web_user(
                email, random_password_hash(), "user", "disabled" if needs_approval else "active",
                email_verified=True, signup_client=client_kind(request))
        except sqlite3.IntegrityError:  # clicked in two tabs at once
            existing = store.get_web_user_by_email(email)
            if existing is None:
                raise
            return existing, False
        store.set_password_set(user_id, False)
        # "off" until _promise_mail turns it on, like any new account.
        store.set_delivery_channel(user_id, notify.KANAL_AUS)
        background.add_task(_notify_admins_registration, email)
        user = store.get_web_user_by_id(user_id)
        assert user is not None
        return user, True
    if not existing.get("email_verified"):
        take_over_unconfirmed(store, existing["id"])
        store.set_password_set(existing["id"], False)
        confirm_address(store, existing)
        if existing.get("status") == "pending":
            background.add_task(_notify_admins_registration, email)
        return store.get_web_user_by_id(existing["id"]) or existing, True
    return existing, False


def _promise_mail(store: Store, user_id: int, is_fresh: bool) -> None:
    """Make sure what was promised arrives — and nothing beyond it.

    An account that had mails switched off gets them back for this, without
    the weekly overview coming along uninvited. Push stays push."""
    prefs = store.get_notify_prefs(user_id)
    # Not tied to the channel: an unconfirmed sign-up from the app starts with
    # mails on and is taken over here like any other.
    quiet: tuple[str, ...] = NOT_ASKED_FOR if is_fresh else ()
    if store.get_delivery_channel(user_id) == notify.KANAL_AUS:
        store.set_delivery_channel(user_id, "email")
        quiet = quiet or (notify.N6_WOCHE,)
    prefs = {**dict.fromkeys(quiet, False), **prefs}
    store.set_notify_prefs(user_id, {**prefs, **dict.fromkeys(PROMISED, True)})
    store.mark_delivery_decided(user_id)


def _add_topic(store: Store, background: BackgroundTasks, user_id: int, name: str) -> bool:
    """The topic — ``False`` if the account already follows it."""
    if any(t.name.strip().casefold() == name.casefold() for t in store.get_topics(user_id)):
        return False
    topic = store.add_topic(user_id, name, f"Beschlüsse und Vorhaben der Stadt Oldenburg zu „{name}“.")
    background.add_task(_describe_and_match, user_id, topic.id, name)
    return True


def _describe_and_match(user_id: int, topic_id: int, name: str) -> None:
    """Background task: the sentence the topic is matched by, written from the
    decisions — what the form does while somebody waits. If the model is away,
    the plain sentence stays, and the weekly run matches with that."""
    settings = get_settings()
    try:
        council = CouncilStore(settings.council_db, einmal=True)
        try:
            found = topic_intel.analyse(council, name)
        finally:
            council.close()
        if found.get("description"):
            store = Store(settings.ratslotse_db, einmal=True)
            try:
                if store.get_topic_for_owner(user_id, topic_id) is not None:
                    store.update_topic(topic_id, name, found["description"])
            finally:
                store.close()
    except Exception:  # noqa: BLE001 — the answer is long gone
        logger.warning("follow by mail: no description for topic %s", topic_id, exc_info=True)
    _erstabgleich_danach(user_id, topic_id)
