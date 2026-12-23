"""Switching mails off from a link in the mail, without signing in.

What the token is and what it may do is written down in
``kern/unsubscribe.py``. Three ways in:

* the page ``/abmelden`` asks what the link stands for (``preview``) and then
  switches off one kind of mail or all of them — on a click, never by loading
  the page: mail scanners open links on their own;
* the mailbox provider calls ``one-click`` by POST when somebody uses the
  unsubscribe button of their mail program (RFC 8058). It has no rate limit:
  a handful of provider addresses speak for all their customers, and a call
  costs one signature check;
* mail programs without that button open the same address by GET, which only
  leads to the page.
"""
from __future__ import annotations

import logging

from fastapi import APIRouter, Depends, HTTPException, Request, status
from fastapi.responses import RedirectResponse

from council.cities.store import CitiesStore
from council.store import CouncilStore
from kern import notify, unsubscribe
from kern.digest_email import APP_BASE_URL
from kern.notify import NOTIFY_LABELS
from kern.store import Store

from ..account_lifecycle import delete_everywhere
from ..antworten import UnsubscribePreview, UnsubscribeResult
from ..deps import get_cities_store, get_council_store, get_store, kein_fremder_aufruf
from ..ratelimit import unsubscribe_limiter
from ..schemas import UnsubscribePreviewRequest, UnsubscribeRequest
from ..security import decode_unsubscribe_token

logger = logging.getLogger("ratslotse.web.unsubscribe")

router = APIRouter(prefix="/api/mail/unsubscribe", tags=["mail"])


def _account(store: Store, token: str) -> tuple[int, str] | None:
    """Account and kind of mail — ``None`` for a broken link and for an account
    that no longer exists; both look the same from outside."""
    decoded = decode_unsubscribe_token(token)
    if not decoded or not store.get_web_user_by_id(decoded[0]):
        return None
    return decoded


def _or_404(store: Store, token: str) -> tuple[int, str]:
    found = _account(store, token)
    if not found:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "Dieser Link gilt nicht mehr.")
    return found


def _delete_if_mail_only(store: Store, council: CouncilStore, cities: CitiesStore, owner_id: int) -> None:
    """An account that only followed topics by mail (``routers/follow.py``) and
    now wants none: nobody can sign in to it, so nothing is left to keep the
    address for. A locked one stays, or an old mail would lift the lock: the
    address could simply follow again."""
    user = store.get_web_user_by_id(owner_id) or {}
    if user.get("status") != "active" or store.has_sign_in(owner_id):
        return
    if store.get_delivery_channel(owner_id) == notify.KANAL_AUS:
        delete_everywhere(owner_id, store, council, cities)
        logger.info("mail-only account %s deleted after unsubscribing", owner_id)


@router.post("/preview", dependencies=[Depends(kein_fremder_aufruf)])
def preview(
    request: Request,
    body: UnsubscribePreviewRequest,
    store: Store = Depends(get_store),
) -> UnsubscribePreview:
    """What the link stands for. Changes nothing."""
    unsubscribe_limiter.check(request)
    found = _account(store, body.token)
    if not found:
        return {"valid": False, "kind_label": None}
    kind = unsubscribe.single_kind(found[1])
    return {"valid": True, "kind_label": NOTIFY_LABELS[kind][0] if kind else None}


@router.post("", dependencies=[Depends(kein_fremder_aufruf)])
def switch_off(
    request: Request,
    body: UnsubscribeRequest,
    store: Store = Depends(get_store),
    council: CouncilStore = Depends(get_council_store),
    cities: CitiesStore = Depends(get_cities_store),
) -> UnsubscribeResult:
    """Switch off one kind of mail or all of them — after a click on the page."""
    unsubscribe_limiter.check(request)
    owner_id, mail_kind = _or_404(store, body.token)
    kind = unsubscribe.single_kind(mail_kind)
    if body.scope == "all":
        unsubscribe.switch_off_all_mail(store, owner_id)
        _delete_if_mail_only(store, council, cities, owner_id)
    elif kind:
        unsubscribe.switch_off_kind(store, owner_id, kind)
    else:
        raise HTTPException(status.HTTP_400_BAD_REQUEST,
                            "In dieser Mail standen mehrere Meldungen. Bestelle alle E-Mails ab.")
    logger.info("mails switched off from a mail: account %s, %s, %s", owner_id, body.scope, mail_kind)
    return {"ok": True}


@router.post("/one-click")
def one_click(
    t: str,
    store: Store = Depends(get_store),
    council: CouncilStore = Depends(get_council_store),
    cities: CitiesStore = Depends(get_cities_store),
) -> UnsubscribeResult:
    """The unsubscribe button of the mail program (RFC 8058)."""
    owner_id, kind = _or_404(store, t)
    unsubscribe.one_click(store, owner_id, kind)
    _delete_if_mail_only(store, council, cities, owner_id)
    logger.info("mails switched off by one-click: account %s, %s", owner_id, kind)
    return {"ok": True}


@router.get("/one-click", response_class=RedirectResponse,
            status_code=status.HTTP_303_SEE_OTHER)
def one_click_page(t: str = "") -> RedirectResponse:
    """The same address opened in a browser: on to the page, nothing changes."""
    target = unsubscribe.page_url(t, APP_BASE_URL) if decode_unsubscribe_token(t) \
        else f"{APP_BASE_URL}{unsubscribe.PAGE}"
    return RedirectResponse(target, status_code=status.HTTP_303_SEE_OTHER)
