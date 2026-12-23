"""Switching mails off without signing in.

**Why.** Until 12/2026 the only way out of our notification mails led through
the account settings, and those need a password. Whoever has forgotten it, or
never had one, could only mark the mail as spam — and mailbox providers expect
a one-click way out from everybody who sends regularly (RFC 8058).

**How.** Every notification mail carries a personal token: in the footer link
(``/abmelden#<token>``) and in the ``List-Unsubscribe`` header, which mail
programs show as a button of their own.

**What the token can do** is deliberately tiny:

* It only switches mails **off**. It never signs anybody in, reads nothing but
  the name of the mail's own kind, and switches nothing on. Whoever gets a
  mail forwarded can at worst unsubscribe the sender.
* It carries ``zweck: unsubscribe``, and the backend refuses every token with
  a purpose as a session (``app.security``).
* It never expires and does not depend on ``token_version``: an old mail must
  still be good for unsubscribing after a password change.

The token sits behind ``#`` in the footer link, so it reaches neither an
access log nor a referrer. The header address needs it in the query, because
the mailbox provider calls it directly.
"""
from __future__ import annotations

import os

from kern import notify, zugangslink

#: ``zweck`` in the token — ``app.security.decode_unsubscribe_token`` checks it.
PURPOSE = "unsubscribe"
#: The page with the two choices (``web/frontend/app/abmelden``).
PAGE = "/abmelden"
#: The address in the ``List-Unsubscribe`` header.
ONE_CLICK = "/api/mail/unsubscribe/one-click"
#: Several notifications in one mail (``notify._buendel``): no single kind to
#: switch off, so only "all mails" makes sense.
BUNDLE = "bundel"


def is_covered(kind: str | None) -> bool:
    """Does this kind of mail get a way out? Yes for everything we send on our
    own initiative; no for mails about the account itself (confirmation link,
    password reset) and for the test mail somebody just asked for."""
    return kind == BUNDLE or kind in notify.NOTIFY_DEFAULTS


def token(owner_id: int, kind: str, *, secret: str | None = None) -> str | None:
    """The token for one account and one kind of mail — ``None`` without
    ``WEB_JWT_SECRET`` (then the mail keeps the link to the settings)."""
    secret = secret if secret is not None else os.environ.get("WEB_JWT_SECRET", "")
    if not secret:
        return None
    return zugangslink.signed({"sub": str(owner_id), "art": kind, "zweck": PURPOSE}, secret)


def token_for(owner_id: int | None, kind: str | None) -> str | None:
    """The token for a mail about to go out — ``None`` where none belongs."""
    if not owner_id or not is_covered(kind):
        return None
    return token(int(owner_id), str(kind))


def page_url(tok: str, base: str) -> str:
    return f"{base}{PAGE}#{tok}"


def headers(tok: str, base: str) -> dict[str, str]:
    """The two headers mail programs build their unsubscribe button from."""
    return {
        "List-Unsubscribe": f"<{base}{ONE_CLICK}?t={tok}>",
        "List-Unsubscribe-Post": "List-Unsubscribe=One-Click",
    }


def single_kind(kind: str) -> str | None:
    """The kind that can be switched off on its own — ``None`` for a bundle."""
    return kind if kind in notify.NOTIFY_DEFAULTS else None


def switch_off_kind(store, owner_id: int, kind: str) -> None:
    """Switch one kind off, and drop what of it is still waiting: the queue
    does not ask again before it sends."""
    store.set_notify_prefs(owner_id, {**store.get_notify_prefs(owner_id), kind: False})
    others = tuple(k for k in notify.NOTIFY_DEFAULTS if k != kind)
    store.drop_pending_notifications(owner_id, ausser=others)


def switch_off_all_mail(store, owner_id: int) -> None:
    """No more mails of any kind; push on the phone stays as it is.

    That includes the kinds that otherwise arrive even with notifications
    switched off (``notify.IMMER_PER_MAIL``): somebody who picks "all mails" in
    a mail has said more than somebody who once left a delivery channel off.
    """
    for kind in notify.IMMER_PER_MAIL:
        switch_off_kind(store, owner_id, kind)
    if store.get_delivery_channel(owner_id) in ("both", "push"):
        store.set_delivery_channel(owner_id, "push")
    else:
        store.set_delivery_channel(owner_id, notify.KANAL_AUS)
        store.drop_pending_notifications(owner_id)
    store.mark_delivery_decided(owner_id)


def one_click(store, owner_id: int, kind: str) -> None:
    """The button in the mail program. Nobody sees a choice there, so it does
    what the button says: no more mails. Only the rare kinds that come on top
    of everything else (``IMMER_PER_MAIL``) end alone — declining the release
    news should not silence the council."""
    if kind in notify.IMMER_PER_MAIL:
        switch_off_kind(store, owner_id, kind)
    else:
        switch_off_all_mail(store, owner_id)
