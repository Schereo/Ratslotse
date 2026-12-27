"""Channel-aware notification delivery: email and/or push.

Centralises the per-owner delivery decision so the cron jobs don't each
re-implement it. An owner is a dict with at least ``delivery_channel``,
``email`` and ``push_tokens`` (as returned by the store's owner queries).

Channels: ``email``, ``push``, ``both`` (= email + push) — oder ``off``: gar
nicht. A former Telegram channel was removed; push notifications replace it.

``off`` fällt hier durch beide Prüfungen, weil es in keiner der beiden Listen
steht. Das ist die letzte Bastion, nicht die erste: Wer abgeschaltet hat, kommt
über ``kern.notify.gewuenscht()`` gar nicht erst bis in die Warteschlange. Diese
Schicht greift für die wenigen Wege, die direkt zustellen — der Test-Knopf in
den Einstellungen etwa.
"""
from __future__ import annotations

import logging
import re

from .email import email_ready, send_email
from .push import push_ready, send_push
from . import unsubscribe, zugangslink
from .digest_email import APP_BASE_URL, render_html_email

logger = logging.getLogger("kern.delivery")


def is_synthetic_email(email: str | None) -> bool:
    """True for the sentinel address of a legacy account without a real email."""
    return bool(email) and email.startswith("tg-") and email.endswith("@local")


#: Tags, an deren Kante im Fließtext eine Lücke gehört. Inline-Auszeichnung
#: (``<b>``, ``<a>``) steht bewusst NICHT drin: „Thema <b>X</b>:" soll nicht zu
#: „Thema X :" werden.
_BLOCK_TAGS = r"(?:p|div|li|ul|ol|br|h[1-6]|table|tr|td|blockquote)"


def _plain(text_html: str, limit: int = 180) -> str:
    """Collapse HTML to a short plain-text push body.

    Block-Kanten werden zu Leerzeichen, nicht ersatzlos gestrichen: Seit die
    N3-Meldung unter dem Titel eine Zeile „Gremium · Datum" trägt, klebte die
    Push-Vorschau sonst beides aneinander („… der GSSchulausschuss · 7. März
    2026").
    """
    t = re.sub(rf"(?i)</?{_BLOCK_TAGS}\b[^>]*>", " ", text_html or "")
    t = re.sub(r"<[^>]+>", "", t)
    t = re.sub(r"\s+", " ", t).strip()
    return (t[: limit - 1] + "…") if len(t) > limit else t


def _send_push_and_prune(devices: list[dict], title: str, body: str, data: dict[str, str]) -> bool:
    """Send a push; did at least one device get it?

    Also drops the device tokens APNs/FCM reported as gone (app
    deleted, token rotated), so future sends stop retrying them. Opens its own
    Store handle — same RATSLOTSE_DB-env/repo default as the cron scripts — because
    callers only pass owner dicts, not their DB connection. Best-effort."""
    accepted: list[str] = []
    stale = send_push(devices, title, body, data, accepted)
    if not stale:
        return bool(accepted)
    try:
        import os
        from pathlib import Path

        from .store import Store

        db = os.environ.get("RATSLOTSE_DB") or str(
            Path(__file__).resolve().parent.parent / "data" / "ratslotse.sqlite"
        )
        store = Store(db)
        try:
            for token in stale:
                store.remove_push_token(token)
        finally:
            store.close()
        logger.info("pruned %d stale push token(s)", len(stale))
    except Exception:
        logger.exception("pruning stale push tokens failed")
    return bool(accepted)


def wants_email(owner: dict) -> bool:
    return (
        owner.get("delivery_channel", "email") in ("email", "both")
        and not is_synthetic_email(owner.get("email"))
        and bool(owner.get("email"))
        and email_ready()
    )


def wants_push(owner: dict) -> bool:
    """Push notifications on the user's registered app devices. Requires ≥1 device
    token and configured APNs/FCM credentials."""
    return (
        owner.get("delivery_channel", "email") in ("push", "both")
        and bool(owner.get("push_tokens"))
        and push_ready()
    )


def push_quittung(owner: dict, title: str, text: str, url: str) -> bool:
    """Push OHNE Warteschlange — für die **Quittung einer Handlung** des Nutzers
    („deine Recherche ist fertig"), nicht für einen Ratsvorgang.

    Die Grenzen aus 30a gelten hier bewusst nicht, und zwar aus demselben Grund,
    aus dem es sie gibt: Sie zähmen Meldungen, die *wir* anfangen. Diese hier hat
    der Nutzer selbst vor ein paar Minuten ausgelöst. Bis 7 Uhr früh liegen zu
    bleiben wäre sinnlos, und von zwei Sitzungsmeldungen verdrängt zu werden erst
    recht. Auch der Zustellweg entscheidet nicht mit: Wer „nur E-Mail" gewählt
    hat, meinte Neuigkeiten aus dem Rat — nicht die Antwort auf seinen eigenen
    Auftrag. Eine E-Mail gibt es dafür nicht; ein Zwei-Minuten-Job ist kein
    Briefanlass.

    Einzige Ausnahme ist das ausdrückliche ``off``: Wer alles abgeschaltet hat,
    hört auch hier nichts. Rückgabe: hat mindestens ein Gerät ihn bekommen?
    """
    if owner.get("delivery_channel") == "off":
        return False
    devices = owner.get("push_tokens") or []
    if not devices or not push_ready():
        return False
    return _send_push_and_prune(devices, title, text, {"url": url})


def _protokoll(store, owner: dict, anlass: str | None, subject: str,
               ok: bool, message_id: str | None) -> None:
    """Die Mail ins Protokoll — nur, wenn der Aufrufer einen Store mitgibt.

    Ohne Store passiert nichts: ``deliver_message`` läuft auch aus dem Watcher
    und aus Skripten, und ein Protokoll ist nie ein Grund, eine Zustellung
    scheitern zu lassen.
    """
    if store is None or not anlass:
        return
    owner_id = owner.get("owner_id") or owner.get("id")
    if owner_id is None:
        return
    store.protokolliere_mail(int(owner_id), anlass, subject, ok=ok, message_id=message_id)


def deliver_message(owner: dict, message_html: str, email_subject: str,
                    push_url: str = "/dashboard", push_text: str | None = None,
                    anlass: str | None = None, store=None) -> list[str]:
    """Deliver a single formatted message (HTML) to the owner's channel(s).
    Used for the weekly digest and council notifications. The same text is
    wrapped in the email shell for email delivery and stripped to plain text for
    the push body — es sei denn, der Anlass bringt einen eigenen ``push_text``
    mit (Tims Wunsch 18.08.: die Vorschau soll die Sache nennen, nicht Datum
    und Sitzungsort aus dem Mail-Kopf).

    ``anlass`` (ein Wert aus ``kern.store.MAIL_ANLAESSE``) tut zweierlei: Er
    markiert die Links in der Mail (``?von=…``, siehe ``kern/mail_links.py``)
    und wird zusammen mit ``store`` ins Mail-Protokoll geschrieben. Beides ist
    optional — ohne die zwei verhält sich die Zustellung wie vorher, nur
    unprotokolliert. Der GESCHEITERTE Versand wird dabei ebenso festgehalten
    wie der gelungene: Er ist die Zeile, die erklärt, warum jemand nichts
    bekommen hat."""
    sent: list[str] = []
    if wants_email(owner):
        try:
            owner_id = owner.get("owner_id") or owner.get("id")
            # Der Weg hinaus ohne Anmeldung (kern/unsubscribe.py): im Fuß und
            # als Kopfzeile, aus der Mail-Programme ihren Knopf bauen.
            tok = unsubscribe.token_for(owner_id, anlass)
            html = render_html_email(email_subject, message_html,
                                     greeting_name=owner.get("display_name"), anlass=anlass,
                                     vorschau=push_text,
                                     abmelde_url=unsubscribe.page_url(tok, APP_BASE_URL) if tok else None)
            # Anmeldelinks je Empfänger*in (kern/zugangslink.py) — nach der
            # Hülle, damit auch ihr Fuß sie trägt.
            html = zugangslink.fuer_mail(store, owner_id, anlass, html, APP_BASE_URL)
            message_id = send_email(owner["email"], email_subject, html, text=None,
                                    headers=unsubscribe.headers(tok, APP_BASE_URL) if tok else None)
            sent.append("email")
            _protokoll(store, owner, anlass, email_subject, True, message_id)
        except Exception:
            logger.exception("email message send failed for %s", owner.get("email"))
            _protokoll(store, owner, anlass, email_subject, False, None)
    if wants_push(owner) and _send_push_and_prune(
            owner["push_tokens"], email_subject,
            push_text or _plain(message_html), {"url": push_url}):
        sent.append("push")
    return sent
