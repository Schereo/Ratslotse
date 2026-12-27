"""Transactional email via Resend.

Env-driven and requests-based. The Resend API key is a *sending-only* key and
lives only in ``.env`` / 1Password — never in the repo.

Set ``RESEND_API_KEY`` to enable sending. ``EMAIL_FROM`` overrides the
default sender (must be on a domain verified in the Resend dashboard).
"""
from __future__ import annotations

import logging
import os

import requests

from .disposable_email import domain_of, is_disposable

logger = logging.getLogger("kern.email")

RESEND_API = "https://api.resend.com/emails"

# Default sender. Override via EMAIL_FROM once ratslotse.de is verified in
# Resend. Until then, Resend's shared sandbox sender only delivers to your own
# Resend account address.
DEFAULT_FROM = "Ratslotse <noreply@ratslotse.de>"


def email_ready() -> bool:
    """True if an API key is configured, i.e. sending is possible."""
    return bool(os.environ.get("RESEND_API_KEY"))


def _sender() -> str:
    return os.environ.get("EMAIL_FROM", DEFAULT_FROM)


def _antwort_an() -> str | None:
    """Wohin eine Antwort geht, wenn der Aufruf keine eigene nennt.

    Der Absender ist ``noreply@…`` — eine Antwort darauf kam bei niemandem an,
    und Antworten auf die Release-Mail sind genau die Rückmeldungen, um die sie
    bittet (Tim 08.11.2026). Die Adresse steht in der ``.env``
    (``EMAIL_REPLY_TO``), nicht im öffentlichen Repo. Wer ``reply_to`` selbst
    setzt (etwa das Feedback-Formular mit der Adresse der Person), gewinnt.
    """
    return os.environ.get("EMAIL_REPLY_TO") or None


def send_email(
    to: str | list[str],
    subject: str,
    html: str,
    *,
    text: str | None = None,
    reply_to: str | None = None,
    api_key: str | None = None,
    sender: str | None = None,
    headers: dict[str, str] | None = None,
) -> str | None:
    """Send a single transactional email. Returns the Resend message id, or
    ``None`` if email is not configured or every recipient is a disposable
    address (those are dropped silently, see ``kern/disposable_email.py``).

    ``headers`` are extra headers of the mail itself — the way out for mail
    programs (``List-Unsubscribe``, see ``kern/unsubscribe.py``).

    ``api_key`` / ``sender`` override the ``RESEND_API_KEY`` / ``EMAIL_FROM``
    env vars — the cron jobs rely on the env (via ``load_dotenv``) and omit
    them; the web backend passes them explicitly from its pydantic settings so
    it doesn't depend on the process environment.

    Raises ``requests.HTTPError`` on a non-2xx response so callers can decide
    whether a failed digest send is fatal (cron) or should surface to the user
    (verification flow).
    """
    api_key = api_key or os.environ.get("RESEND_API_KEY")
    if not api_key:
        logger.warning("RESEND_API_KEY not set — skipping email to %s", to)
        return None

    # An Wegwerf-Adressen geht nichts raus — egal aus welchem Anlass. Das ist
    # die ganze „stille Abweisung" (s. kern/disposable_email.py): Konto und
    # Antwort sehen aus wie immer, nur kommt keine Mail an. Hier und nicht an
    # der Registrierung, weil auch „Passwort vergessen" die Adresse bestätigt.
    # Im Log nur die Domain — dieselbe Haltung wie bei den Abweisungen.
    empfaenger = [to] if isinstance(to, str) else list(to)
    wegwerf = [a for a in empfaenger if is_disposable(a)]
    if wegwerf:
        logger.info("Wegwerf-Adresse — keine Mail an %s",
                    ", ".join(sorted({domain_of(a) for a in wegwerf})))
        empfaenger = [a for a in empfaenger if a not in wegwerf]
        if not empfaenger:
            return None

    payload: dict = {
        "from": sender or _sender(),
        "to": empfaenger,
        "subject": subject,
        "html": html,
    }
    if text:
        payload["text"] = text
    reply_to = reply_to or _antwort_an()
    if reply_to:
        payload["reply_to"] = reply_to
    if headers:
        payload["headers"] = headers

    resp = requests.post(
        RESEND_API,
        headers={"Authorization": f"Bearer {api_key}"},
        json=payload,
        timeout=15,
    )
    resp.raise_for_status()
    message_id = resp.json().get("id")
    logger.info("Sent email to %s (id=%s)", payload["to"], message_id)
    return message_id
