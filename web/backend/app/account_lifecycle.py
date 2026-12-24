"""What several ways into (and out of) an account have in common."""
from __future__ import annotations

import secrets

from kern.store import Store

from .security import hash_password


def random_password_hash() -> str:
    """The hash of a password nobody knows — for accounts without one."""
    return hash_password(secrets.token_urlsafe(32))


def take_over_unconfirmed(store: Store, user_id: int) -> None:
    """**An unconfirmed account belongs to nobody yet.**

    Whoever registers somebody else's address with a password of their own gets
    no further than the wall that asks for the confirmation — until the real
    person proves the mailbox another way (Sign in with Apple, a link from a
    mail). Until 10/2026 the stranger's password and session went on being
    valid after that, for 90 days, and they read along. So: the password
    becomes a random value (a new one goes through the reset), all sessions end
    — with them the push devices, open reset links and the calendar address —
    and the passkeys go, each of them would be a way back in. The name goes as
    well: the stranger chose it, and every mail would greet the owner with it.

    The caller then confirms the address and activates the account.
    """
    store.update_password_hash(user_id, random_password_hash())
    store.increment_token_version(user_id)
    store.delete_web_passkeys(user_id)
    store.set_display_name(user_id, None)


def confirm_address(store: Store, user: dict) -> None:
    """The mailbox is proven: confirmed, and active — unless an admin locked
    the account. ``pending`` is lifted here, ``disabled`` never."""
    store.set_email_verified(user["id"])
    if user.get("status") == "pending":
        store.set_web_user_status(user["id"], "active")


def delete_everywhere(user_id: int, store: Store, council, cities) -> None:
    """Delete an account and everything keyed to it, in all three databases —
    there are no foreign keys between them (``council.sqlite`` knows which
    sessions an account was told about, ``cities.sqlite`` its feedback)."""
    council.delete_owner_data(user_id)
    cities.delete_owner_data(user_id)
    store.delete_web_user(user_id)
