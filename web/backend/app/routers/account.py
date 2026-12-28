"""Account self-service: delivery channel, password, account deletion."""
from __future__ import annotations

import hashlib
import logging
import secrets
import sqlite3
from datetime import datetime, timedelta
from typing import cast

from pydantic import BaseModel, Field
from fastapi import APIRouter, BackgroundTasks, Depends, HTTPException, Request, Response, status

from kern.digest_email import render_html_email
from kern.email import send_email
from kern.disposable_email import domain_of, is_disposable
from kern.store import Store
from council.cities.store import CitiesStore
from council.store import CouncilStore

from ..account_lifecycle import delete_everywhere
from ..config import get_settings
from ..antworten import DeliveryAsk, NotifySettings, Ok, TestDelivery
from ..deps import (
    get_cities_store, get_council_store, get_current_user, get_store, ist_admin, require_active,
    require_volle_anmeldung,
)
from ..ratelimit import (change_email_ip_limiter, change_email_limiter,
                         change_email_notice_limiter, email_code_issue_target_limiter,
                         reauth_limiter)
from ..schemas import (NAME_FEHLT, NAME_UNZULAESSIG, ChangeEmailRequest, ChangePasswordRequest,
                       DeleteAccountRequest, DeliveryUpdate, NotifyPrefsIn, PasskeyAssertion, UserOut,
                       name_zulaessig)
from ..security import hash_password, verify_password
from .auth import (_VERIFY_TTL_HOURS, _app_access_token, _code_hash, _neuer_code,
                   _send_email_change_conflict_notice, _send_email_change_link,
                   _send_email_change_notice, _set_auth_cookie, _to_out)
from .topics import new_topic_decisions

logger = logging.getLogger("ratslotse.web.account")

router = APIRouter(prefix="/api/account", tags=["account"])


def _send_goodbye_email(email: str) -> None:
    """Best-effort: schriftliche Bestätigung der Löschung (Nachweis für die
    Person, Warnung bei Fremdauslösung). Läuft nach der Löschung — ein
    Mail-Fehler ändert nichts mehr."""
    settings = get_settings()
    if not settings.resend_api_key or not email or email.endswith("@local"):
        return
    body = render_html_email(
        "Konto gelöscht",
        "<p style='margin:0'>Dein Ratslotse-Konto und alle zugehörigen Daten "
        "(Themen, Treffer, Abos, Geräte) wurden endgültig gelöscht.</p>"
        "<p style='margin:10px 0 0'>Danke, dass du dabei warst — du bist jederzeit "
        "wieder willkommen.</p>",
        held="abschied",
        kicker="Dein Konto",
        title="Tschüss — und danke!",
        fusszeile="Falls du diese Löschung nicht selbst ausgelöst hast, "
                  "antworte bitte umgehend auf diese E-Mail.",
        anlass="account_deleted",
    )
    text = (
        "Dein Ratslotse-Konto und alle zugehörigen Daten wurden endgültig gelöscht.\n\n"
        "Falls du diese Löschung nicht selbst ausgelöst hast, antworte bitte umgehend auf diese E-Mail.\n"
    )
    try:
        send_email(
            email, "Ratslotse – dein Konto wurde gelöscht", body, text=text,
            reply_to=settings.feedback_email or settings.web_admin_email or None,
            api_key=settings.resend_api_key, sender=settings.email_from,
        )
    except Exception:  # noqa: BLE001 — die Löschung ist durch, die Mail ist Kür
        logger.exception("goodbye email failed for %s", email)


def _frisch(store: Store, user_id: int) -> dict:
    """Das Konto neu aus der Datenbank — mit gesicherter Nicht-Null-Zusage.

    ``get_web_user_by_id`` gibt ``dict | None`` zurück. Hier kann es nicht
    ``None`` sein: Der Request ist durch ``get_current_user`` gekommen, die
    Zeile lag also gerade noch vor. Bliebe sie offen, schleppte jeder Aufrufer
    einen Fall mit, den es nicht gibt — und pyright zählte ihn mit.
    """
    konto = store.get_web_user_by_id(user_id)
    if konto is None:  # pragma: no cover — nur bei Löschung mitten im Request
        raise HTTPException(status.HTTP_401_UNAUTHORIZED, "Konto nicht gefunden.")
    return konto


def _reauth(request: Request, user: dict, current_password: str,
            apple_identity_token: str, passkey: PasskeyAssertion | None = None,
            store: Store | None = None) -> None:
    """Frische Bestätigung der Identität — oder ``HTTPException``.

    Der gemeinsame Kern von „Konto löschen" und „Adresse ändern": Beides sind
    Schritte, die eine offen liegende Sitzung allein nicht auslösen können
    darf (fremdes Gerät, gestohlenes Cookie). Konten mit Passwort bestätigen
    mit dem Passwort, Apple-only-Konten mit einem frischen Apple-Identity-Token,
    dessen ``sub`` zu genau diesem Konto gehören muss.

    Der Widerruf der Apple-Autorisierung gehört NICHT hierher — er ist nur beim
    Löschen richtig, und ein Adresswechsel würde damit die Anmeldung kappen.
    """
    reauth_limiter.check(request, subject=user["id"])
    if passkey is not None and store is not None:
        # Konten ohne Passwort (seit 11/2026 auch per Passkey) bestätigen mit
        # einem Passkey DIESES Kontos. Ein 401 aus der Prüfung wird hier zum
        # 400 — sonst hielte das Frontend die Sitzung für abgelaufen.
        from ..passkeys import anmeldung_pruefen
        try:
            geprueft = anmeldung_pruefen(store, passkey.model_dump())
        except HTTPException as exc:
            raise HTTPException(status.HTTP_400_BAD_REQUEST, exc.detail) from None
        if int(geprueft["owner_id"]) != int(user["id"]):
            raise HTTPException(status.HTTP_400_BAD_REQUEST, "Dieser Passkey gehört zu einem anderen Konto.")
        return
    if apple_identity_token and user.get("apple_sub"):
        from .auth_apple import verify_apple_identity_token
        claims = verify_apple_identity_token(apple_identity_token)
        if str(claims.get("sub")) != str(user["apple_sub"]):
            raise HTTPException(status.HTTP_400_BAD_REQUEST,
                                "Apple-Bestätigung gehört zu einem anderen Konto.")
        return
    if not verify_password(current_password, user["password_hash"]):
        raise HTTPException(
            status.HTTP_400_BAD_REQUEST,
            "Aktuelles Passwort ist falsch." if user.get("password_set", 1)
            else "Dieses Konto nutzt Apple — bitte in der App per Apple bestätigen "
                 "oder zuerst über „Passwort vergessen“ ein Passwort setzen." if user.get("apple_sub")
            else "Bitte mit deinem Passkey bestätigen.")


class DisplayNameIn(BaseModel):
    #: Weiter ``str | None`` wie bei der Registrierung, damit ein leeres Feld
    #: aus einem älteren Client unseren deutschen Satz zurückbekommt und keine
    #: englische Pydantic-Meldung.
    display_name: str | None = Field(default=None, max_length=60)


@router.post("/display-name")
def set_display_name(
    body: DisplayNameIn,
    user: dict = Depends(require_active),
    store: Store = Depends(get_store),
) -> Ok:
    """Anzeigename setzen/ändern — auch für Apple-Konten und Alt-Bestand,
    die bei der Registrierung keinen angeben konnten.

    Leeren geht nicht mehr: Seit der Name bei der Registrierung Pflicht ist,
    wäre dieser Endpunkt sonst die Hintertür, durch die ein Konto wieder ohne
    Namen dasteht — und die Anrede in Mails und Übersicht fiele still auf
    „Moin!" zurück.
    """
    name = (body.display_name or "").strip()
    if not name:
        raise HTTPException(status.HTTP_422_UNPROCESSABLE_CONTENT, NAME_FEHLT)
    if not name_zulaessig(name):
        raise HTTPException(status.HTTP_422_UNPROCESSABLE_CONTENT, NAME_UNZULAESSIG)
    store.set_display_name(user["id"], name)
    return {"ok": True}


@router.put("/delivery", response_model=UserOut)
def set_delivery(
    body: DeliveryUpdate,
    user: dict = Depends(require_active),
    store: Store = Depends(get_store),
) -> UserOut:
    """Wohin Benachrichtigungen gehen: ``email``, ``push``, ``both`` — oder
    ``off`` für gar nicht.

    ``off`` räumt zusätzlich die Warteschlange leer. Was dort liegt, war für
    ein Einverständnis gedacht, das gerade widerrufen wurde; es später
    nachzuliefern wäre genau das, was man mit dem Abschalten verhindern wollte.
    """
    channel = body.delivery_channel
    if channel in ("email", "both"):
        email = str(user.get("email", ""))
        if email.startswith("tg-") and email.endswith("@local"):
            raise HTTPException(status.HTTP_400_BAD_REQUEST, "Keine E-Mail-Adresse hinterlegt.")
    store.set_delivery_channel(user["id"], channel)
    # Wer hier ankommt, hat gewählt — auch „off". Die Nachfrage in der App
    # (`GET /account/delivery-ask`) ist damit für dieses Konto erledigt.
    store.mark_delivery_decided(user["id"])
    if channel == "off":
        store.drop_pending_notifications(user["id"])
    return _to_out(store.get_web_user_by_id(user["id"]))


@router.get("/delivery-ask")
def delivery_ask(
    user: dict = Depends(require_active),
    store: Store = Depends(get_store),
    council: CouncilStore = Depends(get_council_store),
) -> DeliveryAsk:
    """Soll die App fragen, ob Meldungen per E-Mail kommen dürfen?

    Nur für das eigene Konto. ``ask`` ist wahr, solange jemand Themen oder
    Abos hat, der Zustellweg aber auf ``off`` steht, ohne dass er das je selbst
    gewählt hätte — die Regel steht in ``Store.delivery_ask``. Beantwortet wird
    die Frage über ``PUT /account/delivery`` (``email`` oder ``off``).
    """
    # `cast` wie bei den Admin-Zahlen: Der Store baut ein `dict`, die Form hält
    # `DeliveryAsk` in `antworten.py` fest — `kern/` kennt `app` nicht.
    ask = store.delivery_ask(user["id"])
    if ask["missed"]:  # the same number as in the menu
        ask["missed"] = len(new_topic_decisions(store, council, user["id"]))
    return cast("DeliveryAsk", ask)


@router.get("/notifications")
def get_notifications(
    user: dict = Depends(require_active),
    store: Store = Depends(get_store),
) -> NotifySettings:
    """Was diese Person wovon hören will (Design 30a/E).

    Liefert die Anlässe mitsamt Beschriftung und Vorgabe, damit die Oberfläche
    keine zweite Liste pflegen muss — eine vergessene Art fällt sonst erst auf,
    wenn sich jemand über eine unabschaltbare Meldung ärgert.
    """
    from kern import features
    from kern.notify import (NACHTRUHE_AB, NACHTRUHE_BIS, NOTIFY_DEFAULTS, NOTIFY_FEATURE,
                             NOTIFY_GROUP, NOTIFY_LABELS, NOTIFY_PARENT, NOTIFY_SAMPLE,
                             TAGESGRENZE, vorgaben_fuer)

    gesetzt = store.get_notify_prefs(user["id"])
    # Vorgaben je Konto, nicht je Deployment: Ein Ratsmandat schaltet die
    # Tagesordnungen ab Werk an (kern.notify.vorgaben_fuer).
    vorgaben = vorgaben_fuer(store, user["id"])
    return {
        "kinds": [
            {"key": k, "label": NOTIFY_LABELS[k][0], "hint": NOTIFY_LABELS[k][1],
             "default": vorgaben[k], "enabled": bool(gesetzt.get(k, vorgaben[k])),
             # Unter-Option: wirkt nur, solange der Eltern-Anlass an ist — die
             # Oberfläche rückt sie ein und graut sie entsprechend aus.
             "parent": NOTIFY_PARENT.get(k),
             "group": NOTIFY_GROUP[k],
             "when": NOTIFY_SAMPLE[k][0],
             "sample": {"title": NOTIFY_SAMPLE[k][1], "body": NOTIFY_SAMPLE[k][2]}}
            for k in NOTIFY_DEFAULTS
            if k not in NOTIFY_FEATURE or features.an(NOTIFY_FEATURE[k])
        ],
        "limits": {"per_day": TAGESGRENZE, "quiet_from": NACHTRUHE_AB, "quiet_to": NACHTRUHE_BIS},
    }


@router.put("/notifications")
def set_notifications(
    body: NotifyPrefsIn,
    user: dict = Depends(require_active),
    store: Store = Depends(get_store),
) -> NotifySettings:
    # Merged, not replaced: a client only sends the switches it knows, and a
    # kind behind a feature flag is not among them.
    store.set_notify_prefs(user["id"], {**store.get_notify_prefs(user["id"]), **body.prefs})
    return get_notifications(user=user, store=store)


@router.post("/change-password", response_model=UserOut, dependencies=[Depends(require_volle_anmeldung)])
def change_password(
    request: Request,
    body: ChangePasswordRequest,
    response: Response,
    user: dict = Depends(require_active),
    store: Store = Depends(get_store),
) -> UserOut:
    reauth_limiter.check(request, subject=user["id"])
    if not verify_password(body.current_password, user["password_hash"]):
        raise HTTPException(status.HTTP_400_BAD_REQUEST, "Aktuelles Passwort ist falsch.")
    store.update_password_hash(user["id"], hash_password(body.new_password))
    store.increment_token_version(user["id"])
    updated = store.get_web_user_by_id(user["id"])
    _set_auth_cookie(response, updated, request)
    # Browser bekommen weiter nur das httpOnly-Cookie. Native Clients brauchen
    # nach der token_version-Erhöhung sofort einen neuen Bearer-Token; der alte
    # ist ab dieser Zeile absichtlich ungültig.
    return _to_out(updated, _app_access_token(request, updated))


@router.post("/change-email", response_model=UserOut, dependencies=[Depends(require_volle_anmeldung)])
def change_email(
    request: Request,
    body: ChangeEmailRequest,
    background: BackgroundTasks,
    # Bewusst `get_current_user` statt `require_active`: Der häufigste echte
    # Fall ist der Tippfehler bei der Registrierung — also genau das
    # unbestätigte Konto, das `require_active` aussperrt. Der Status wird
    # deshalb hier von Hand geprüft.
    user: dict = Depends(get_current_user),
    store: Store = Depends(get_store),
) -> UserOut:
    """Einen Adresswechsel anstoßen: Passwort jetzt, Link an die neue Adresse.

    Bis der Link geklickt ist, ändert sich **nichts** — Anmeldung,
    Benachrichtigungen und „Passwort vergessen“ laufen weiter über die
    bisherige Adresse. Das ist der Grund, warum die alte Adresse schon jetzt
    eine Warnung bekommt: Solange der Wechsel schwebt, kann sie das Konto noch
    selbst zurückholen.
    """
    change_email_limiter.check(request, subject=user["id"])
    change_email_ip_limiter.check(request)
    # Unbestätigt darf wechseln (der Tippfehler bei der Registrierung),
    # abgeschaltet nicht. Seit die beiden Wartezustände getrennte Werte haben,
    # steht das hier als das, was es ist — vorher war es ein Umkehrschluss
    # über `email_verified`. Geprüft wird gegen „nicht aktiv und nicht
    # unbestätigt": Ein Konto, das die Migration auf `disabled` verfehlt hat,
    # bleibt damit ebenfalls draußen.
    if user.get("status") == "disabled" or (
            not ist_admin(user) and user.get("status") not in ("active", "pending")):
        raise HTTPException(status.HTTP_403_FORBIDDEN, "Dein Konto ist derzeit deaktiviert.")
    if not ist_admin(user) and user.get("status") == "pending" and user.get("email_verified"):
        # Alt-Bestand vor der Trennung: bestätigt UND pending hieß abgeschaltet.
        raise HTTPException(status.HTTP_403_FORBIDDEN, "Dein Konto ist derzeit deaktiviert.")
    _reauth(request, user, body.current_password, body.apple_identity_token, body.passkey, store)

    neu = str(body.new_email).lower().strip()
    alt = str(user.get("email", ""))
    if neu == alt:
        raise HTTPException(status.HTTP_400_BAD_REQUEST, "Das ist bereits deine Adresse.")
    if neu.endswith("@local"):
        # `…@local` sind die synthetischen Adressen des Telegram-Altbestands.
        # Sie haben kein Postfach — ein Konto dorthin zu wechseln hieße, es
        # unerreichbar zu machen.
        #
        # Heute kommt hier nichts an: `EmailStr` weist eine Domain ohne Punkt
        # schon mit 422 ab. Der Riegel bleibt trotzdem stehen, weil die
        # Erreichbarkeit des Kontos nicht still an einer fremden
        # Validierungsregel hängen soll — er kostet nichts und beschreibt die
        # Absicht an der Stelle, an der sie gilt.
        raise HTTPException(status.HTTP_400_BAD_REQUEST, "Diese Adresse ist nicht zulässig.")

    now = datetime.utcnow().isoformat(timespec="seconds")
    # Eine Wegwerf-Adresse wird nicht abgewiesen, sondern bekommt den Link
    # nie (dieselbe Regel wie bei der Registrierung, s.
    # kern/disposable_email.py) — sonst wäre der Wechsel der Umweg darum
    # herum: erst mit echter Adresse anmelden, dann umziehen. Der Wechsel
    # schwebt also, bis er verfällt; „Erneut senden" schickt ebenso nichts.
    wegwerf = is_disposable(neu)
    # Bereits vergebene Adresse oder laufender Wechsel eines anderen Kontos:
    # kein 409, das die Existenz verriete (F14), und kein zweiter echter
    # Wechsel auf dieselbe Zieladresse (F8).
    vorhanden = store.get_web_user_by_email(neu)
    anderer_wechsel = store.has_other_pending_email_change(neu, int(user["id"]), now)
    settings = get_settings()
    if not settings.resend_api_key and not wegwerf and not vorhanden and not anderer_wechsel:
        # Ohne Mail-Versand gibt es keinen Bestätigungslink — dieselbe Regel
        # wie bei der Registrierung (dort: `verified = not can_send_email`).
        # Sonst ließe sich der Wechsel auf dev, auf feature und in den
        # Browsertests überhaupt nicht ausprobieren.
        try:
            store.update_email(user["id"], neu)
            return _to_out(_frisch(store, user["id"]), _app_access_token(request, user))
        except sqlite3.IntegrityError:
            vorhanden = store.get_web_user_by_email(neu) or {"id": 0}

    expires = (datetime.utcnow() + timedelta(hours=_VERIFY_TTL_HOURS)).isoformat(timespec="seconds")
    unbestaetigt = not user.get("email_verified")
    if vorhanden or anderer_wechsel:
        if not unbestaetigt and not wegwerf and settings.resend_api_key:
            # Schein-Wechsel bestätigter Konten zählen getrennt vom echten
            # Zieladressen-Eimer: fremde Schein-Anfragen können so weder die
            # echte Besitzerin aussperren noch über ein fehlendes 429 die
            # Existenz der Adresse verraten (F8/F14).
            email_code_issue_target_limiter.check(request, subject=f"decoy:{neu}")
        # Schein-Zeile (`gesperrt:…`): `/auth/me` zeigt `pending_email=neu`,
        # aber weder Link noch Code sind einlösbar, und andere Konten werden
        # nicht blockiert. Bei einer bereits registrierten Adresse erfährt die
        # Besitzerin davon höchstens einmal je Stunde.
        store.create_email_verification(
            int(user["id"]),
            f"gesperrt:{secrets.token_hex(24)}",
            expires,
            new_email=neu,
            code_hash=None if (wegwerf or unbestaetigt) else f"unbestaetigbar:{secrets.token_hex(16)}",
        )
        if (vorhanden and vorhanden.get("id") and not wegwerf
                and settings.resend_api_key and not neu.endswith("@local")
                and not change_email_notice_limiter.ist_voll(subject=neu)):
            change_email_notice_limiter.zaehlen(subject=neu)
            background.add_task(_send_email_change_conflict_notice, neu, int(vorhanden["id"]))
    else:
        raw = secrets.token_urlsafe(32)
        token_hash = hashlib.sha256(raw.encode()).hexdigest()
        # Für Wegwerf-Adressen und unbestätigte Konten gibt es keinen
        # 6-stelligen Code: Wegwerf-Adressen bleiben unbestätigbar, und
        # unbestätigte Konten schließen einen Adresswechsel nur über den
        # 256-Bit-Link ab (F8/F33).
        code = None if (wegwerf or unbestaetigt) else _neuer_code()
        if code is not None:
            # Nur echte 6-stellige Codes zählen gegen das Zieladressen-Limit
            # (3/h über alle Konten, F8). Unbestätigte Link-only-Wechsel sind
            # bereits über Konto- und IP-Limit gebremst und können das Limit
            # einer fremden Zieladresse nicht füllen.
            email_code_issue_target_limiter.check(request, subject=neu)
        store.create_email_verification(
            int(user["id"]), token_hash, expires, new_email=neu,
            code_hash=None if code is None else _code_hash(int(user["id"]), code),
        )
        if wegwerf:
            logger.info("Adresswechsel auf Wegwerf-Domain %s (Konto %s) — kein Link",
                        domain_of(neu), user["id"])
        else:
            background.add_task(_send_email_change_link, neu, raw, None,
                                int(user["id"]), code)
    if alt and not alt.endswith("@local"):
        background.add_task(
            _send_email_change_notice, alt, neu,
            user.get("display_name") if user.get("email_verified") else None,
            int(user["id"]),
        )
    return _to_out(user, _app_access_token(request, user), pending_email=neu)


@router.delete("/change-email", response_model=UserOut, dependencies=[Depends(require_volle_anmeldung)])
def cancel_change_email(
    request: Request,
    user: dict = Depends(get_current_user),
    store: Store = Depends(get_store),
) -> UserOut:
    """Einen schwebenden Adresswechsel verwerfen — der Link wird ungültig.

    Braucht keine erneute Bestätigung: Abbrechen stellt den Zustand her, der
    ohnehin gilt, und wer die Sitzung hat, könnte den Link sowieso nie
    einlösen (er liegt im fremden Postfach).
    """
    store.cancel_email_change(int(user["id"]))
    return _to_out(_frisch(store, user["id"]), _app_access_token(request, user))


@router.post("/test-notification")
def test_notification(
    user: dict = Depends(require_active),
    store: Store = Depends(get_store),
) -> TestDelivery:
    """RL-702: Test-Benachrichtigung über die aktiven Kanäle — damit man prüfen
    kann, ob E-Mail/Push wirklich ankommen. Nutzt exakt den Cron-Versandpfad
    (deliver_message); ohne RESEND_API_KEY wird E-Mail still übersprungen."""
    from kern.delivery import deliver_message
    owner = {
        "owner_id": user["id"],
        "email": user["email"],
        "delivery_channel": user.get("delivery_channel") or "email",
        "push_tokens": store.get_push_tokens_for_owner(user["id"]),
    }
    sent = deliver_message(
        owner,
        "<p>Moin! Das ist eine <b>Test-Benachrichtigung</b> von Ratslotse — "
        "genau so sehen Hinweise zu deinen Themen und Tagesordnungen aus.</p>",
        email_subject="Ratslotse – Test-Benachrichtigung",
        anlass="probe", store=store,
    )
    return {"sent": sent}


@router.delete("", status_code=status.HTTP_204_NO_CONTENT, dependencies=[Depends(require_volle_anmeldung)])
def delete_account(
    request: Request,
    body: DeleteAccountRequest,
    response: Response,
    background: BackgroundTasks,
    user: dict = Depends(require_active),
    store: Store = Depends(get_store),
    council: CouncilStore = Depends(get_council_store),
    cities: CitiesStore = Depends(get_cities_store),
) -> None:
    """Permanently delete the account and all data keyed to it (DSGVO right to
    erasure). Verlangt eine frische Bestätigung — eine Session allein (offener
    Laptop, gestohlenes Cookie) darf das Konto nicht zerstören können:
    Passwort-Konten bestätigen mit dem Passwort, Apple-only-Konten mit einem
    frischen Apple-Identity-Token (Re-Auth in der App, RL-1002).

    Geräumt werden **alle drei** Datenbanken. Zwischen ihnen gibt es keine
    Fremdschlüssel, und in ``council.sqlite`` steht mit
    ``committee_notifications``/``session_followups_sent``, welche Sitzungen
    diesem Konto gemeldet wurden — eine Verhaltensspur, die mit weg muss. In
    ``cities.sqlite`` liegen die Rückmeldungen zu den Städte-Urteilen samt
    Freitext (``CITIES_USER_OWNED_TABLES``)."""
    _reauth(request, user, body.current_password, body.apple_identity_token, body.passkey, store)
    # Nur beim Löschen: Apple die Autorisierung zurückgeben. Steht bewusst
    # außerhalb von `_reauth` — beim Adresswechsel würde derselbe Aufruf die
    # Anmeldung des Kontos kappen, das gerade weiterlaufen soll.
    if body.apple_identity_token and user.get("apple_sub") and body.apple_authorization_code:
        from .auth_apple import revoke_apple_authorization_code
        background.add_task(
            revoke_apple_authorization_code,
            body.apple_authorization_code,
            get_settings().apple_bundle_id,
        )
    email = str(user.get("email", ""))
    delete_everywhere(int(user["id"]), store, council, cities)
    background.add_task(_send_goodbye_email, email)
    settings = get_settings()
    response.delete_cookie("access_token", path="/", httponly=True,
                           secure=settings.cookie_secure, samesite="lax")
