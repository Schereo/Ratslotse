"""Registration, login, logout, current user."""
from __future__ import annotations

import hashlib
import html as _html
import logging
import secrets
import sqlite3
from datetime import datetime, timedelta

from fastapi import APIRouter, BackgroundTasks, Depends, HTTPException, Request, Response, status
from fastapi.responses import JSONResponse
from starlette.background import BackgroundTask

from kern import features, roles as kern_roles
from kern.disposable_email import domain_of, is_disposable
from kern.store import Store
from kern.digest_email import knopf, render_html_email
from kern.email import send_email

from ..clients import client_kind, is_app_client
from ..config import get_settings
from ..mailprotokoll import protokolliere
from ..antworten import MagicLinkPreview, Ok
from ..deps import get_current_user, get_store, kein_fremder_aufruf
from ..ratelimit import (email_code_issue_target_limiter, forgot_password_limiter,
                         login_fail_limiter, login_limiter, register_duplicate_limiter,
                         register_limiter, register_notice_limiter, verify_code_ip_limiter,
                         verify_code_limiter, verify_code_target_limiter, verify_email_limiter)
from ..schemas import (
    NAME_FEHLT,
    NAME_UNZULAESSIG,
    ForgotPasswordRequest,
    LoginRequest,
    MagicLinkRequest,
    RegisterRequest,
    ResetPasswordRequest,
    UserOut,
    VerifyCodeRequest,
    VerifyEmailRequest,
    name_zulaessig,
)
from ..security import (
    DUMMY_PASSWORD_HASH, VIA_LINK, create_access_token, decode_magic_token, hash_password,
    magic_grund, verify_password,
)
from ..session import clear_session_cookie, set_session_cookie

# Email-verification links stay valid for 24h (more forgiving than the 1h reset link).
_VERIFY_TTL_HOURS = 24

logger = logging.getLogger("ratslotse.web.auth")

router = APIRouter(prefix="/api/auth", tags=["auth"])

# Ops-Hinweis für Deployments ohne E-Mail-Versand (dort gibt es keinen
# Bestätigungslink, über den sich der erste Admin selbst freischalten könnte).
_GRANT_ADMIN_CMD = ".venv/bin/python scripts/grant_admin.py %s"


def _configured_admin_email(settings) -> str:  # noqa: ANN001 — Settings ODER Test-Fake
    """``WEB_ADMIN_EMAIL`` so normalisiert, wie Adressen gespeichert werden."""
    return str(getattr(settings, "web_admin_email", "") or "").strip().lower()


def _has_admin(store: Store) -> bool:
    """Gibt es in diesem Deployment überhaupt (noch) eine Adminrolle?"""
    return any("admin" in (u.get("roles") or []) for u in store.list_web_users())


def _promote_configured_admin(store: Store, user: dict) -> dict:
    """Ersten Admin einrichten — aber erst gegen eine *nachgewiesene* Adresse.

    Wird von ``verify_email`` aufgerufen, nachdem der einmalige Token verbraucht
    und die Adresse als bestätigt markiert wurde. Die Registrierung selbst vergibt
    keine Rolle mehr: sonst würde, wer ``WEB_ADMIN_EMAIL`` als Erstes ins
    Registrierungsformular tippt, das Deployment übernehmen, ohne je bewiesen zu
    haben, dass ihm dieses Postfach gehört.

    Befördert nur, wenn alles davon gilt:
      * ``WEB_ADMIN_EMAIL`` ist gesetzt und ist genau die Adresse dieses Kontos,
      * das Konto ist noch exakt das, was Registrierung + Bestätigung hinterlassen
        (Rolle ``user``, Status ``active``),
      * im Deployment existiert überhaupt keine Adminrolle.

    Die letzte Bedingung ist Absicht: sie verhindert, dass ein Konto, dem ein Admin
    die Rechte bewusst entzogen (oder das er gesperrt) hat, sie sich über einen
    weiteren Bestätigungslink still zurückholt.
    """
    configured = _configured_admin_email(get_settings())
    if not configured or str(user.get("email") or "").strip().lower() != configured:
        return user
    # Gegen die ROLLENLISTE, nicht gegen die abgeleitete Spalte: Seit es
    # mehrere Rollen gibt, hieße `role != "user"` auch „ist Ratsmitglied" — und
    # das wäre kein Grund, die Erst-Einrichtung zu verweigern.
    if user.get("roles") or user.get("status") != "active":
        return user
    if _has_admin(store):
        return user
    store.add_web_user_role(int(user["id"]), "admin")
    logger.info("WEB_ADMIN_EMAIL %s bestätigt — Konto %s ist jetzt Admin (Erst-Einrichtung).",
                configured, user["id"])
    return store.get_web_user_by_id(int(user["id"])) or user


def _notify_admins_registration(new_email: str) -> None:
    """Background task: FYI-email to every admin that a new (verified) account
    just activated itself — accounts no longer need manual approval."""
    settings = get_settings()
    if not settings.resend_api_key:
        return
    store = Store(settings.ratslotse_db, einmal=True)
    try:
        admins = [
            (int(u["id"]), u["email"]) for u in store.list_web_users()
            if "admin" in (u.get("roles") or []) and not str(u.get("email", "")).endswith("@local")
        ]
    except Exception:
        store.close()
        raise
    if not admins:
        store.close()
        return

    admin_url = f"{settings.app_base_url.rstrip('/')}/admin"
    safe_email = _html.escape(new_email)
    subject = "Ratslotse – neue Registrierung"
    body = render_html_email(
        subject,
        "<p style='margin:0'>Eine neue Person hat sich registriert, die E-Mail-Adresse "
        "bestätigt und ist jetzt aktiv:</p>"
        f"<p style='margin:10px 0 0;font-weight:600'>{safe_email}</p>"
        + knopf(admin_url, "Im Admin-Bereich ansehen"),
        held=None,
        kicker="Für dich als Admin",
        title="Neue Registrierung",
        fusszeile="Nur zur Info — es ist nichts zu tun. Du bekommst diese E-Mail, "
                  "weil dein Ratslotse-Konto Admin-Rechte hat.",
    )
    text = (
        f"Neue Registrierung (bestätigt & aktiv): {new_email}\n\n"
        f"Im Admin-Bereich ansehen: {admin_url}\n"
    )
    try:
        for owner_id, addr in admins:
            try:
                mid = send_email(addr, subject, body, text=text,
                                 api_key=settings.resend_api_key, sender=settings.email_from)
                store.protokolliere_mail(owner_id, "admin_fyi", subject, message_id=mid)
            except Exception:
                logger.exception("admin pending-registration notice failed for %s", addr)
                store.protokolliere_mail(owner_id, "admin_fyi", subject, ok=False)
    finally:
        store.close()


def _set_auth_cookie(response: Response, user: dict, request: Request) -> None:
    """Das Sitzungs-Cookie — nur für Browser.

    Die App meldet sich per Bearer-Token an, das sie in der Keychain hält. Ein
    Cookie dazu landete in ihrem Cookie-Speicher im Klartext, mit Backup, und
    überlebte ein gescheitertes Abmelden (zweite Prüfung 10/2026, F12).
    """
    if _is_app_client(request):
        return
    set_session_cookie(response, create_access_token(
        user["id"], user.get("token_version", 0), via=_herkunft(user)))


def _herkunft(sitzung: dict) -> str | None:
    """Das ``via`` für ein Token, das aus einer bestehenden Sitzung entsteht.

    Eine Sitzung aus einem Anmeldelink (``deps.get_current_user`` setzt dann
    ``per_link``) bleibt eine — auch im frisch ausgestellten Token. Bis 11/2026
    stellte ``_app_access_token`` es ohne ``via`` aus: ``GET /api/auth/me`` mit
    ``X-Client: ios`` machte aus der eingeschränkten Sitzung eine volle, und
    ``require_volle_anmeldung`` ließ Adresswechsel und Löschen wieder durch.
    """
    return VIA_LINK if sitzung.get("per_link") else None


def _is_app_client(request: Request) -> bool:
    """Kommt der Request aus einer App-Hülle? (Browser schicken keinen Header.)

    Seit die Clients ihre Plattform mitschicken (``ios``/``android``) darf das
    hier NICHT mehr auf ``== "app"`` prüfen: Die native iOS-App bekäme sonst bei
    der Anmeldung kein Bearer-Token mehr in den Rumpf gelegt und stünde nach dem
    nächsten Start abgemeldet da. ``app.clients`` kennt beide Schreibweisen.
    """
    return is_app_client(request)


def _app_access_token(request: Request, user: dict,
                      sitzung: dict | None = None) -> str | None:
    """Mint a long-lived bearer token for native-app clients to store on-device.

    Browsers rely on the httpOnly cookie set by ``_set_auth_cookie`` and get
    ``None`` here (the token is never exposed to page JS). The app can't persist
    cross-site cookies reliably, so it carries the token in the Authorization
    header instead — which ``deps.get_current_user`` already accepts.

    The token keeps the origin of the session it is minted from (``sitzung``,
    else ``user`` itself — see ``_herkunft``): a session from a sign-in link
    gets a link token back, never a full one. Pass ``sitzung`` whenever
    ``user`` was re-read from the store, because that copy has lost the flag.
    """
    if not _is_app_client(request):
        return None
    settings = get_settings()
    return create_access_token(
        user["id"], user.get("token_version", 0), settings.app_access_token_expire_minutes,
        via=_herkunft(sitzung if sitzung is not None else user),
    )


def _to_out(user: dict, access_token: str | None = None,
            pending_email: str | None = None) -> UserOut:
    # Rollen und Rechte kommen aus `kern.roles` und nicht aus der Spalte:
    # `role` daneben ist nur die stärkste davon, für die ausgelieferte App.
    rollen_des_kontos = kern_roles.known_roles(user.get("roles"))
    return UserOut(
        id=user["id"],
        email=user["email"],
        role=kern_roles.primary_role(rollen_des_kontos),
        roles=rollen_des_kontos,
        permissions=sorted(kern_roles.permissions_for(rollen_des_kontos)),
        status=user.get("status", "active"),
        delivery_channel=user.get("delivery_channel", "email"),
        email_verified=bool(user.get("email_verified")),
        apple_linked=bool(user.get("apple_sub")),
        has_password=bool(user.get("password_set", 1)),
        display_name=user.get("display_name"),
        saves_conversations=user.get("saves_conversations"),
        access_token=access_token,
        pending_email=pending_email,
    )


#: Ein Link aus einer Mail wurde in einer Sitzung geöffnet, die einem ANDEREN
#: Konto gehört. Abgelehnt, ohne den Link zu verbrennen.
LINK_FREMDES_KONTO = (
    "Dieser Link gehört zu einem anderen Konto als dem, mit dem du gerade "
    "angemeldet bist. Melde dich ab und öffne ihn dann erneut.")

#: Die Erstbestätigung braucht die Sitzung des Kontos selbst.
ERST_ANMELDEN = "Bitte melde dich an und öffne den Link dann noch einmal."


#: So viele Fehlversuche verträgt ein Bestätigungscode, dann gilt er nicht mehr.
#: Sechs Ziffern sind eine Million Möglichkeiten; fünf Versuche je Code und
#: das Limit auf neue Codes halten das Raten aussichtslos.
CODE_VERSUCHE = 5


def _neuer_code() -> str:
    return f"{secrets.randbelow(1_000_000):06d}"


def _code_hash(user_id: int, code: str) -> str:
    """Den Code nie im Klartext speichern — an das Konto gebunden gehasht."""
    return hashlib.sha256(f"{int(user_id)}:{code}".encode()).hexdigest()


def _code_html(code: str) -> str:
    """Der Code als Block in der Mail — groß, mit Lücke in der Mitte lesbar."""
    return ("<p style='margin:18px 0 6px'>Oder gib diesen Code dort ein, wo du bei "
            "Ratslotse angemeldet bist:</p>"
            "<p style='margin:0;font-size:26px;font-weight:700;letter-spacing:4px'>"
            f"{code[:3]} {code[3:]}</p>")


def _sitzungskonto(request: Request, store: Store) -> dict | None:
    """Das Konto der Sitzung, die diesen Request schickt — gleich welcher Status.

    Anders als ``optional_user`` zählt hier auch ein unbestätigtes Konto: Genau
    das ist es, das seinen Bestätigungslink öffnet.
    """
    if not (request.headers.get("Authorization", "").startswith("Bearer ")
            or request.cookies.get("access_token")):
        return None
    try:
        return get_current_user(request, store)
    except HTTPException:
        return None


def anmeldedaten_pruefen(request: Request, store: Store, email_roh: str,
                         name_roh: str | None) -> tuple[str, str] | JSONResponse:
    """Name und Dublette — für die Registrierung mit Passwort und mit Passkey
    dieselben Prüfungen. Gibt Adresse und Namen zurück, bei
    einer vorhandenen Adresse die fertige 409-Antwort (samt Hinweis an die
    Besitzerin). Die Bremse ``register_limiter`` zählt der Aufrufer."""
    email = str(email_roh).lower().strip()
    # Der Name ist Pflicht — geprüft HIER und nicht als `min_length` im Schema:
    # Eine Pydantic-Verletzung käme als englischer Text („String should have at
    # least 1 character") aus dem Vertrag, und die ausgelieferte App zeigt genau
    # diesen `msg` an. Ein eigener Abbruch liefert stattdessen einen deutschen
    # Satz, den jeder Client unverändert anzeigen kann — auch die App im Store,
    # deren Feld noch „optional" heißt.
    display_name = (name_roh or "").strip()
    if not display_name:
        raise HTTPException(status.HTTP_422_UNPROCESSABLE_CONTENT, NAME_FEHLT)
    if not name_zulaessig(display_name):
        raise HTTPException(status.HTTP_422_UNPROCESSABLE_CONTENT, NAME_UNZULAESSIG)
    # Wegwerf-Adressen werden hier NICHT abgewiesen (Tim, 24.11.2026): Das
    # Konto entsteht wie jedes andere, nur bekommt es nie eine Mail und bleibt
    # damit unbestätigt — s. `konto_anlegen` und kern/disposable_email.py.
    vorhanden = store.get_web_user_by_email(email)
    if vorhanden:
        store.record_signup_rejection("duplicate_email")
        # Die Antwort verrät, dass es das Konto gibt — anders geht es nicht,
        # solange die Registrierung sofort anmeldet (Tims Entscheidung
        # 08.10.2026: abmildern statt den Ablauf umbauen). Abgemildert wird
        # zweifach (zweite Prüfung 10/2026, F16): Wer so abfragt, wird je
        # Netzadresse strenger gebremst als bei der Registrierung, und die
        # Besitzerin erfährt davon — höchstens einmal je Stunde.
        register_duplicate_limiter.check(request)
        hinweis = None
        if not register_notice_limiter.ist_voll(subject=email):
            register_notice_limiter.zaehlen(subject=email)
            # Als Hintergrund-Aufgabe DIESER Antwort: Aufgaben aus
            # `BackgroundTasks` laufen nach einer HTTPException nicht.
            hinweis = BackgroundTask(_send_duplicate_notice, email, int(vorhanden["id"]),
                                     mail_only=not store.has_sign_in(vorhanden["id"]))
        return JSONResponse(
            {"detail": "E-Mail ist bereits registriert."},
            status_code=status.HTTP_409_CONFLICT, background=hinweis)
    return email, display_name


def konto_anlegen(request: Request, background: BackgroundTasks, store: Store, email: str,
                  display_name: str, password_hash: str, *, mit_passwort: bool = True) -> dict:
    """Das Konto anlegen — für Passwort und Passkey gleich: unbestätigt, bis
    Link oder Code aus der Mail eingelöst sind (Tim 11.11.2026: auch beim
    Passkey, sonst ließe sich eine fremde Adresse eintragen). Das Cookie setzt
    der Aufrufer. ``mit_passwort=False``: Im Hash steht ein Zufallswert, das
    Konto gilt als passwortlos (wie ein Apple-Konto)."""
    settings = get_settings()
    # Registration hands out no role at all: everything it could decide on comes
    # from this unauthenticated request body. Even the configured WEB_ADMIN_EMAIL
    # starts as a plain user and is only promoted once it has proven control of
    # the mailbox (_promote_configured_admin, called from verify_email).
    role = "user"
    # Confirming the email address activates the account — no manual admin
    # approval anymore. Only the no-email case skips verification, since we
    # can't send a link then (the account could never be confirmed).
    can_send_email = bool(settings.resend_api_key)
    # Eine Wegwerf-Adresse bekommt keine Mail (kern.email.send_email lässt sie
    # fallen), also auch keinen Bestätigungslink — und gilt deshalb auch ohne
    # Mail-Versand nie als bestätigt. Sonst wäre sie lokal und auf jedem
    # Server ohne Resend-Schlüssel sofort ein aktives Konto.
    wegwerf = is_disposable(email)
    verified = not can_send_email and not wegwerf
    user_status = "active" if verified else "pending"
    if getattr(settings, "signup_requires_approval", False):
        # Manual approval (dev): the account waits as `disabled` until an admin
        # unlocks it — the same switch the panel already uses to lock one.
        user_status = "disabled"
    user_id = store.create_web_user(
        email, password_hash, role, user_status, email_verified=verified,
        display_name=display_name,
        # Womit dieses Konto entstanden ist — Browser oder App (Admin 20a).
        signup_client=client_kind(request),
    )
    if not mit_passwort:
        store.set_password_set(user_id, False)
    # Der Zustellweg wird NICHT vorbelegt, wenn der Assistent im Browser gleich
    # danach fragt: „Soll Lotti sich melden?" stand über einem Schalter,
    # der längst an war, und die Antwort dort änderte nichts (Tim, 03.09.2026:
    # „das sollte ja meine Entscheidung sein"). Ein Konto ohne Zustellweg
    # bekommt bis zur Zusage keine Benachrichtigungen — die einmalige
    # Erinnerung an die halbfertige Einrichtung geht trotzdem raus
    # (`Store.setups_to_remind`), sie ist eine Service-Mail zum eigenen Konto
    # und keine Ratsmeldung.
    #
    # Die native App fragt in ihrem Assistenten NUR nach Push. Dort bliebe ein
    # „off" also stehen, wenn jemand die Systemabfrage ablehnt — deshalb
    # behält sie die bisherige Vorbelegung.
    store.set_delivery_channel(user_id, "email" if is_app_client(request) else "off")
    created_user = store.get_web_user_by_id(user_id)
    assert created_user is not None
    if wegwerf:
        # Still: Die Antwort ist dieselbe wie bei jeder Registrierung. Es gibt
        # keinen Link, keinen Code und keine Zeile im Mail-Protokoll — eine
        # Zeile „Bestätigung verschickt" behauptete etwas, das nicht geschah.
        # Gezählt wird trotzdem, unter demselben Grund wie früher die
        # Abweisung: Für den Herzschlag ist es dasselbe Signal.
        logger.info("Registrierung mit Wegwerf-Domain %s — Konto %s bleibt unbestätigt",
                    domain_of(email), user_id)
        store.record_signup_rejection("disposable_email")
    elif user_status == "pending":
        # Send a verification link; confirming it activates the account and
        # pings the admins (FYI) once the address is confirmed real.
        raw = secrets.token_urlsafe(32)
        token_hash = hashlib.sha256(raw.encode()).hexdigest()
        expires = (datetime.utcnow() + timedelta(hours=_VERIFY_TTL_HOURS)).isoformat(timespec="seconds")
        code = _neuer_code()
        email_code_issue_target_limiter.zaehlen(subject=email)
        store.create_email_verification(user_id, token_hash, expires,
                                        code_hash=_code_hash(user_id, code))
        background.add_task(_send_verification_email, email, raw, display_name, user_id, code)
    elif email == _configured_admin_email(settings) and not _has_admin(store):
        # Ohne E-Mail-Versand gibt es keinen Link zum Bestätigen — der Weg über
        # verify_email() kann dieses Konto also nicht zum Admin machen. Laut sagen,
        # statt das Deployment stillschweigend ohne Admin zu lassen.
        logger.warning(
            "WEB_ADMIN_EMAIL %s hat sich registriert, aber ohne RESEND_API_KEY gibt es "
            "keinen Bestätigungslink — das Konto bleibt ein normales Nutzerkonto. "
            "Adminrechte von Hand vergeben: " + _GRANT_ADMIN_CMD,
            email, email,
        )
    return created_user


@router.post("/register", response_model=UserOut, status_code=status.HTTP_201_CREATED)
def register(
    request: Request,
    body: RegisterRequest,
    response: Response,
    background: BackgroundTasks,
    store: Store = Depends(get_store),
) -> UserOut:
    # Die Bremse zählt ihren Treffer mit: Ein Skript, das hier hängenbleibt,
    # hinterließ sonst nirgends eine Spur — „niemand hat es versucht" sah aus
    # wie „500 haben es versucht".
    try:
        register_limiter.check(request)
    except HTTPException:
        store.record_signup_rejection("rate_limit")
        raise
    geprueft = anmeldedaten_pruefen(request, store, str(body.email), body.display_name)
    if isinstance(geprueft, JSONResponse):
        return geprueft  # pyright: ignore[reportReturnType] — wie /api/health
    email, display_name = geprueft
    created_user = konto_anlegen(request, background, store, email, display_name,
                                 hash_password(body.password))
    _set_auth_cookie(response, created_user, request)
    return _to_out(created_user, _app_access_token(request, created_user))


@router.post("/login", response_model=UserOut)
def login(
    request: Request,
    body: LoginRequest,
    response: Response,
    store: Store = Depends(get_store),
) -> UserOut:
    login_limiter.check(request)
    konto = str(body.email).lower().strip()
    if login_fail_limiter.ist_voll(subject=konto):
        raise HTTPException(
            status.HTTP_429_TOO_MANY_REQUESTS,
            "Zu viele Fehlversuche für dieses Konto. Bitte warte eine Viertelstunde "
            "oder setze dein Passwort über „Passwort vergessen“ neu.",
            headers={"Retry-After": "900"})
    user = store.get_web_user_by_email(str(body.email))
    # Verify unconditionally — against a dummy hash when the email has no account.
    # Short-circuiting here would skip scrypt for unknown emails and turn the
    # response time into an account-existence oracle (CWE-208).
    stored = user["password_hash"] if user else DUMMY_PASSWORD_HASH
    password_ok = verify_password(body.password, stored)
    if not user or not password_ok:
        login_fail_limiter.zaehlen(subject=konto)
        raise HTTPException(status.HTTP_401_UNAUTHORIZED, "E-Mail oder Passwort falsch.")
    _set_auth_cookie(response, user, request)
    return _to_out(user, _app_access_token(request, user))


def _magic_pruefen(store: Store, token: str) -> tuple[dict | None, str | None]:
    """Prüft ein Anmeldelink-Token ohne Sitzung anzulegen.

    Liefert ``(user, None)`` bei gültigem Link, sonst ``(None, grund)``.
    """
    decoded = decode_magic_token(token)
    uid = int(decoded[0]) if decoded and decoded[0].isdigit() else None
    user = store.get_web_user_by_id(uid) if uid is not None else None
    grund = (magic_grund(token) if not decoded
             else "kein_konto" if not user
             else "widerrufen" if decoded[1] != user.get("token_version", 0)
             else "gesperrt" if user.get("status") != "active" else None)
    if grund or not user:
        return None, grund or "kein_konto"
    return user, None


def _zugangslinks_an() -> None:
    if not features.an("zugangslinks"):
        raise HTTPException(status.HTTP_404_NOT_FOUND, "Nicht gefunden.")


@router.post("/magic/preview", dependencies=[Depends(kein_fremder_aufruf)])
def magic_vorschau(
    request: Request,
    body: MagicLinkRequest,
    store: Store = Depends(get_store),
) -> MagicLinkPreview:
    """Einen Anmeldelink prüfen, ohne anzumelden — für den Bestätigungsdialog.

    Ein automatisch eingelöster Link aus der Adresse ließe sich für
    Login-CSRF nutzen (F20): Wer ein eigenes Token verschickt, meldete die
    Empfängerin still in ein fremdes Konto an. Die Oberfläche fragt deshalb
    zuerst hier nach dem Zielkonto (POST statt GET, damit kein Token im
    Access-Log oder Referer landet) und ruft ``POST /api/auth/magic`` erst nach
    einem Klick auf „Anmelden“ auf.
    """
    _zugangslinks_an()
    login_limiter.check(request)
    if _is_app_client(request):
        raise HTTPException(status.HTTP_400_BAD_REQUEST, "Anmeldelinks gelten nur im Browser.")
    user, grund = _magic_pruefen(store, body.token)
    if grund or not user:
        _link_fehler_merken(store, grund or "kein_konto")
        return {"valid": False, "display_name": None, "email": None}
    name = (user.get("display_name") or "").strip() or None
    email = str(user.get("email") or "").strip() or None
    return {"valid": True, "display_name": name, "email": email}


@router.post("/magic", response_model=UserOut, dependencies=[Depends(kein_fremder_aufruf)])
def magic_einloesen(
    request: Request,
    body: MagicLinkRequest,
    response: Response,
    store: Store = Depends(get_store),
) -> UserOut:
    """Einen Anmeldelink aus einer Mail einlösen — erst nach Bestätigung.

    Die Oberfläche ruft diesen Endpunkt erst nach einem ausdrücklichen Klick
    auf „Anmelden“ im Bestätigungsdialog auf (vorher prüft ``/magic/preview``
    das Zielkonto, ohne anzumelden). Ein POST statt GET verhindert zugleich,
    dass Link-Vorschauen oder Mail-Scanner Sitzungen auslösen. Die Sitzung
    trägt ``via: magic`` und darf nichts, was das Konto übernimmt
    (``deps.require_volle_anmeldung``).

    Abgelaufen, widerrufen (``token_version``) oder gesperrt: 401. Bei uns
    landet der Fall im Fehlersammler (``_link_fehler_merken``), gruppiert nach
    Grund, ohne Token und ohne Konto: Häufen sich abgelaufene Links, sind zehn
    Tage zu kurz; häufen sich ungültige, stimmt etwas am Bau der Links nicht.
    """
    _zugangslinks_an()
    login_limiter.check(request)
    if _is_app_client(request):
        # Die App meldet sich per Bearer an und kennt keine Mail-Links.
        raise HTTPException(status.HTTP_400_BAD_REQUEST, "Anmeldelinks gelten nur im Browser.")
    user, grund = _magic_pruefen(store, body.token)
    if grund or not user:
        _link_fehler_merken(store, grund or "kein_konto")
        raise HTTPException(status.HTTP_401_UNAUTHORIZED,
                            "Der Link ist abgelaufen oder gilt nicht mehr. Melde dich bitte an.")
    set_session_cookie(response, create_access_token(
        user["id"], user.get("token_version", 0), via=VIA_LINK))
    return _to_out(user)


def _link_fehler_merken(store: Store, grund: str) -> None:
    """Einen nicht einlösbaren Anmeldelink im Fehlersammler zählen — je Grund
    eine Gruppe, ohne Token, Konto oder Adresse. Ohne Alarm-Mail: Abgelaufene
    Links sind erwartbar; gezählt wird, damit man sieht, wie oft."""
    import hashlib

    logger.info("Anmeldelink nicht eingelöst: %s", grund)
    store.merke_request_fehler({
        "fingerprint": hashlib.sha1(f"magic|{grund}".encode(), usedforsecurity=False).hexdigest()[:16],
        "exc_type": "AnmeldelinkNichtEingeloest",
        "message": f"Anmeldelink aus einer Mail nicht eingelöst: {grund}",
        "route": "/api/auth/magic",
        "method": "POST",
        "trace": "",
        "quelle": "server",
    })


@router.post("/logout")
def logout(response: Response) -> Ok:
    clear_session_cookie(response)
    return {"ok": True}


@router.get("/me", response_model=UserOut)
def me(request: Request, user: dict = Depends(get_current_user),
       store: Store = Depends(get_store)) -> UserOut:
    """Das aktuelle Konto — und für die App gleich ein frisches Token.

    Die App fragt diesen Endpunkt bei jedem Start. Das Token, das sie dabei
    zurückbekommt, läuft wieder die volle Laufzeit — wer die App benutzt,
    bleibt also angemeldet. Das Gegenstück zur stillen Cookie-Verlängerung im
    Browser (``app/session.py``), die für Bearer-Clients nicht funktioniert.
    """
    now = datetime.utcnow().isoformat(timespec="seconds")
    return _to_out(user, _app_access_token(request, user),
                   store.pending_email_change(int(user["id"]), now))


def _send_duplicate_notice(email: str, owner_id: int, *, mail_only: bool = False) -> None:
    """Background task: Hinweis an eine Adresse, mit der sich jemand erneut
    registrieren wollte. Ohne Namen und ohne Link aufs Konto — nur der Weg
    über „Passwort vergessen", falls man selbst es war.

    ``mail_only``: the address only follows topics by mail so far
    (``routers/follow.py``). For that reader registering is the next step, not
    a mistake; the same page gives the account its first password."""
    settings = get_settings()
    if not settings.resend_api_key:
        return
    reset_url = f"{settings.app_base_url.rstrip('/')}/forgot-password"
    if mail_only:
        subject = "Ratslotse – leg noch ein Passwort fest"
        kicker, title, label = "Dein Konto", "Ein Passwort fehlt noch", "Passwort festlegen"
        satz = ("An diese Adresse gehen bisher nur E-Mails zu den Themen, die du verfolgst. Mit einem "
                "Passwort kannst du dich auch anmelden; deine Themen bleiben.")
        frage = ""
    else:
        subject = "Ratslotse – Registrierung mit deiner Adresse versucht"
        kicker, title, label = "Dein Konto", "Registrierung versucht", "Passwort zurücksetzen"
        satz = ("Gerade wollte sich jemand mit dieser E-Mail-Adresse bei Ratslotse registrieren. Zu "
                "dieser Adresse gibt es aber schon ein Konto, deshalb ist nichts passiert.")
        frage = "Warst du das und kommst nicht mehr hinein? Dann setz dein Passwort neu:"
    body = render_html_email(
        subject,
        f"<p style='margin:0'>{satz}</p>"
        + (f"<p style='margin:10px 0 0'>{frage}</p>" if frage else "")
        + knopf(reset_url, label),
        anlass="duplicate_signup",
        held="passwort",
        kicker=kicker,
        title=title,
        fusszeile="Warst du das nicht, musst du nichts tun — "
                  + ("es bleibt alles, wie es ist." if mail_only else "dein Konto bleibt, wie es ist."),
    )
    text = "\n\n".join(filter(None, (satz, frage, f"{label}: {reset_url}"))) + "\n"
    try:
        mid = send_email(email, subject, body, text=text,
                         api_key=settings.resend_api_key, sender=settings.email_from)
        protokolliere(owner_id, "duplicate_signup", subject, message_id=mid)
    except Exception:  # noqa: BLE001 — ein Hinweis, kein Muss
        logger.exception("duplicate-signup notice failed for %s", email)
        protokolliere(owner_id, "duplicate_signup", subject, ok=False)


def _send_reset_email(email: str, raw_token: str, display_name: str | None = None,
                      owner_id: int | None = None, *, email_verified: bool = True) -> None:
    """Background task: email a one-hour password-reset link (best-effort)."""
    settings = get_settings()
    if not settings.resend_api_key:
        return
    link = f"{settings.app_base_url.rstrip('/')}/reset-password?token={raw_token}"
    subject = "Ratslotse – Passwort zurücksetzen"
    body = render_html_email(
        subject,
        "<p style='margin:0'>Du hast angefordert, dein Passwort zurückzusetzen. "
        "Über den Knopf vergibst du ein neues — der Link ist <b>1 Stunde</b> gültig:</p>"
        + knopf(link, "Neues Passwort setzen"),
        anlass="password_reset",
        # An unbestätigte Adressen nie mit dem selbst gewählten Namen grüßen:
        # Den Namen hat eingetragen, wer das Konto angelegt hat — womöglich ein
        # Fremder (F27).
        greeting_name=display_name if email_verified else None,
        held="passwort",
        kicker="Dein Konto",
        title="Passwort zurücksetzen",
        fusszeile="Wenn du das nicht warst, ignoriere diese E-Mail — "
                  "dein Passwort bleibt unverändert.",
    )
    text = (
        "Passwort zurücksetzen bei Ratslotse.\n\n"
        f"Neues Passwort setzen (1 Stunde gültig): {link}\n\n"
        "Wenn du das nicht warst, ignoriere diese E-Mail.\n"
    )
    try:
        mid = send_email(email, subject, body, text=text,
                         api_key=settings.resend_api_key, sender=settings.email_from)
        protokolliere(owner_id, "password_reset", subject, message_id=mid)
    except Exception:
        logger.exception("password-reset email failed for %s", email)
        protokolliere(owner_id, "password_reset", subject, ok=False)


@router.post("/forgot-password")
def forgot_password(
    request: Request,
    body: ForgotPasswordRequest,
    background: BackgroundTasks,
    store: Store = Depends(get_store),
) -> Ok:
    """Start a password reset. Always returns 200 — never reveals whether an account
    exists (no enumeration). A one-hour, single-use token is emailed if it does."""
    forgot_password_limiter.check(request)
    email = str(body.email).lower().strip()
    user = store.get_web_user_by_email(email)
    # Skip synthetic Telegram-only accounts (tg-…@local have no real inbox).
    # Eine Wegwerf-Adresse bekommt ohnehin nichts (kern.email.send_email) —
    # hier schon aussortiert, damit kein Token entsteht und keine Zeile
    # „Reset verschickt" im Mail-Protokoll. Der Reset bestätigt die Adresse
    # mit; ginge er raus, käme ein still angelegtes Konto darüber herein.
    if user and not email.endswith("@local") and not is_disposable(email):
        raw = secrets.token_urlsafe(32)
        token_hash = hashlib.sha256(raw.encode()).hexdigest()
        expires = (datetime.utcnow() + timedelta(hours=1)).isoformat(timespec="seconds")
        store.create_password_reset(int(user["id"]), token_hash, expires)
        bestaetigt = bool(user.get("email_verified"))
        background.add_task(_send_reset_email, email, raw,
                            user.get("display_name") if bestaetigt else None,
                            int(user["id"]), email_verified=bestaetigt)
    return {"ok": True}


@router.post("/reset-password", response_model=UserOut)
def reset_password(
    request: Request,
    body: ResetPasswordRequest,
    response: Response,
    background: BackgroundTasks,
    store: Store = Depends(get_store),
) -> UserOut:
    """Set a new password from a valid reset token, then invalidate all sessions.

    **Ein Reset-Link ist kein Login für Fremde** (Sicherheitsprüfung 10/2026,
    F3). Wer gerade als ein ANDERES Konto angemeldet ist, bekommt eine
    Ablehnung, und der Link bleibt gültig: Sonst schickte jemand seinen eigenen
    Link herum, und die App wechselte still in sein Konto — wo er später alles
    mitliest, was dort eingegeben wird.

    **Und er bestätigt die Adresse.** Der Link kam über das Postfach, das ist
    derselbe Beweis wie der Bestätigungslink. Ein Konto, das ein Fremder auf
    diese Adresse angelegt hat, holt sich die Besitzerin damit zurück: neues
    Passwort, alle älteren Sitzungen beendet, Konto aktiv (F1).
    """
    token_hash = hashlib.sha256(body.token.encode()).hexdigest()
    now = datetime.utcnow().isoformat(timespec="seconds")
    besitzer = store.peek_password_reset(token_hash, now)
    if besitzer is None:
        raise HTTPException(status.HTTP_400_BAD_REQUEST,
                            "Der Link ist ungültig oder abgelaufen. Bitte fordere einen neuen an.")
    aufrufer = _sitzungskonto(request, store)
    if aufrufer and int(aufrufer["id"]) != besitzer:
        raise HTTPException(status.HTTP_409_CONFLICT, LINK_FREMDES_KONTO)
    user_id = store.consume_password_reset(token_hash, now)
    if user_id is None:
        raise HTTPException(status.HTTP_400_BAD_REQUEST,
                            "Der Link ist ungültig oder abgelaufen. Bitte fordere einen neuen an.")
    vorher = store.get_web_user_by_id(user_id) or {}
    store.update_password_hash(user_id, hash_password(body.new_password))
    store.increment_token_version(user_id)
    if not vorher.get("email_verified"):
        store.set_email_verified(user_id, True)
        # Ein unbestätigtes Konto mit Passkey hat womöglich ein Fremder auf
        # diese Adresse angelegt — sein Passkey bliebe sonst ein zweiter Weg
        # hinein, nachdem die Besitzerin es sich zurückgeholt hat. Den Namen hat
        # dann auch der Fremde gewählt; sonst grüßte jede Mail damit.
        store.delete_web_passkeys(user_id)
        store.set_display_name(user_id, None)
        if vorher.get("status") == "pending":
            store.set_web_user_status(user_id, "active")
            background.add_task(_notify_admins_registration, str(vorher.get("email", "")))
    user = store.get_web_user_by_id(user_id)
    if user and not vorher.get("email_verified"):
        user = _promote_configured_admin(store, user)
    # Angemeldet wird nur, wer schon die Sitzung DIESES Kontos trägt (zweite
    # Prüfung 10/2026, F9). Ohne Sitzung meldete der Link vorher an — wer
    # seinen eigenen Reset-Link herumschickte, hatte danach eine fremde App
    # oder einen fremden Browser in seinem Konto. Mit dem neuen Passwort meldet
    # man sich jetzt einmal selbst an.
    if aufrufer is None:
        return _to_out(user, None)
    # Bewusst eine VOLLE Sitzung, auch wenn ``aufrufer`` aus einem Anmeldelink
    # stammt: Wer hier ankommt, hat eben das Passwort neu gesetzt — das wiegt
    # so viel wie eine Anmeldung damit. ``user`` ist frisch gelesen und trägt
    # deshalb kein ``per_link``.
    _set_auth_cookie(response, user, request)
    # Reset links can open directly in the native app. Returning the refreshed
    # account and its app token avoids an unnecessary login immediately after
    # invalidating every previous token.
    return _to_out(user, _app_access_token(request, user))


def _send_verification_email(email: str, raw_token: str, display_name: str | None = None,
                             owner_id: int | None = None, code: str | None = None) -> None:
    """Background task: email a verification link (valid 24h, best-effort)."""
    settings = get_settings()
    if not settings.resend_api_key:
        return
    link = f"{settings.app_base_url.rstrip('/')}/verify-email?token={raw_token}"
    subject = "Ratslotse – E-Mail bestätigen"
    body = render_html_email(
        subject,
        "<p style='margin:0'>Ein Klick noch, dann ist dein Konto startklar: "
        "Bestätige bitte deine E-Mail-Adresse — der Link ist <b>24 Stunden</b> gültig.</p>"
        + knopf(link, "E-Mail bestätigen") + (_code_html(code) if code else ""),
        anlass="verify_email",
        # Keine Anrede mit dem Namen: Die Adresse ist unbestätigt, und den
        # Namen hat eingegeben, wer die Adresse eingegeben hat — womöglich ein
        # Fremder (zweite Prüfung 10/2026, F15).
        greeting_name=None,
        held="willkommen",
        kicker="Willkommen an Bord",
        title="Schön, dass du da bist!",
        fusszeile="Wenn du dich nicht registriert hast, ignoriere diese E-Mail — "
                  "dann passiert nichts.",
    )
    text = (
        "Willkommen bei Ratslotse.\n\n"
        f"Bitte bestätige deine E-Mail (24 Stunden gültig): {link}\n\n"
        + (f"Oder gib diesen Code ein, wo du angemeldet bist: {code}\n\n" if code else "")
        + "Wenn du dich nicht registriert hast, ignoriere diese E-Mail.\n"
    )
    try:
        mid = send_email(email, subject, body, text=text,
                         api_key=settings.resend_api_key, sender=settings.email_from)
        protokolliere(owner_id, "verify_email", subject, message_id=mid)
    except Exception:
        logger.exception("verification email failed for %s", email)
        protokolliere(owner_id, "verify_email", subject, ok=False)


def _send_email_change_link(neue_adresse: str, raw_token: str,
                            display_name: str | None = None,
                            owner_id: int | None = None, code: str | None = None) -> None:
    """Background task: der Bestätigungslink an die NEUE Adresse (24 h).

    Bewusst derselbe Pfad wie die Erstbestätigung — ``/verify-email`` kennt
    die im App Store ausgelieferte App, jeder andere Pfad landete dort in
    Safari. ``change=1`` steuert nur den Erfolgstext der Webseite; ob ein
    Wechsel dahintersteht, sagt allein der Token.
    """
    settings = get_settings()
    if not settings.resend_api_key:
        return
    link = f"{settings.app_base_url.rstrip('/')}/verify-email?token={raw_token}&change=1"
    subject = "Ratslotse – neue E-Mail-Adresse bestätigen"
    body = render_html_email(
        subject,
        "<p style='margin:0'>Diese Adresse soll künftig zu deinem "
        "Ratslotse-Konto gehören. Ein Klick, dann ist der Wechsel erledigt — "
        "der Link ist <b>24 Stunden</b> gültig.</p>"
        + knopf(link, "Neue Adresse bestätigen") + (_code_html(code) if code else ""),
        anlass="email_change",
        greeting_name=None,  # unbestätigte Adresse — s. _send_verification_email
        held="willkommen",
        kicker="Dein Konto",
        title="Neue Adresse bestätigen",
        fusszeile="Wenn du das nicht angefordert hast, ignoriere diese E-Mail — "
                  "dann bleibt alles, wie es ist.",
    )
    text = (
        "Bestätige deine neue E-Mail-Adresse bei Ratslotse.\n\n"
        f"Neue Adresse bestätigen (24 Stunden gültig): {link}\n\n"
        + (f"Oder gib diesen Code ein, wo du angemeldet bist: {code}\n\n" if code else "")
        + "Wenn du das nicht angefordert hast, ignoriere diese E-Mail.\n"
    )
    try:
        mid = send_email(neue_adresse, subject, body, text=text,
                         api_key=settings.resend_api_key, sender=settings.email_from)
        protokolliere(owner_id, "email_change", subject, message_id=mid)
    except Exception:  # noqa: BLE001 — best effort, „Erneut senden" ist der Ausweg
        logger.exception("email-change link failed for %s", neue_adresse)
        protokolliere(owner_id, "email_change", subject, ok=False)


def _send_email_change_notice(alte_adresse: str, neue_adresse: str,
                              display_name: str | None = None,
                              owner_id: int | None = None) -> None:
    """Background task: Warnung an die ALTE Adresse, dass ein Wechsel läuft.

    Der wirksame Moment: Solange der Wechsel schwebt, gehen „Passwort
    vergessen"-Mails noch hierher. Wer das hier liest und es nicht selbst war,
    kann das Konto also noch selbst zurückholen — nach dem Wechsel nicht mehr.
    """
    settings = get_settings()
    if not settings.resend_api_key:
        return
    reset_url = f"{settings.app_base_url.rstrip('/')}/forgot-password"
    subject = "Ratslotse – Änderung deiner E-Mail-Adresse angefordert"
    ziel = _html.escape(neue_adresse)
    body = render_html_email(
        subject,
        "<p style='margin:0'>Für dein Ratslotse-Konto wurde gerade angefordert, "
        f"die E-Mail-Adresse zu ändern in:</p><p style='margin:10px 0 0;font-weight:600'>{ziel}</p>"
        "<p style='margin:10px 0 0'>Der Wechsel gilt erst, wenn der Link in der "
        "E-Mail an die neue Adresse angeklickt wurde. Bis dahin ändert sich nichts.</p>"
        "<p style='margin:10px 0 0'><b>Warst du das nicht?</b> Dann ändere jetzt dein "
        "Passwort — damit wird der Wechsel hinfällig und alle offenen Sitzungen enden.</p>"
        + knopf(reset_url, "Passwort ändern"),
        anlass="email_change_info",
        greeting_name=display_name,
        held="passwort",
        kicker="Dein Konto",
        title="Adresse soll geändert werden",
        fusszeile="Diese E-Mail geht an deine bisherige Adresse, damit ein Wechsel "
                  "dir nie entgeht.",
    )
    text = (
        f"Für dein Ratslotse-Konto wurde angefordert, die E-Mail-Adresse zu ändern in: {neue_adresse}\n\n"
        "Der Wechsel gilt erst, wenn der Link in der E-Mail an die neue Adresse angeklickt wurde.\n\n"
        f"Warst du das nicht? Dann ändere jetzt dein Passwort: {reset_url}\n"
    )
    try:
        mid = send_email(alte_adresse, subject, body, text=text,
                         api_key=settings.resend_api_key, sender=settings.email_from)
        protokolliere(owner_id, "email_change_info", subject, message_id=mid)
    except Exception:  # noqa: BLE001 — der Wechsel hängt nicht an dieser Mail
        logger.exception("email-change notice failed for %s", alte_adresse)
        protokolliere(owner_id, "email_change_info", subject, ok=False)


def _send_email_change_conflict_notice(email: str, owner_id: int) -> None:
    """Background task: Hinweis an eine bereits registrierte Adresse, auf die
    ein anderes Konto wechseln wollte (F14). Ohne Namen und ohne Hinweis auf
    das auslösende Konto — nur die Information, dass nichts passiert ist."""
    settings = get_settings()
    if not settings.resend_api_key:
        return
    subject = "Ratslotse – Adresswechsel mit deiner Adresse versucht"
    body = render_html_email(
        subject,
        "<p style='margin:0'>Gerade hat jemand versucht, die E-Mail-Adresse eines "
        "anderen Ratslotse-Kontos auf diese Adresse zu ändern. Zu dieser Adresse "
        "gibt es aber schon ein Konto, deshalb ist nichts passiert.</p>",
        anlass="email_change_info",
        greeting_name=None,
        held="passwort",
        kicker="Dein Konto",
        title="Adresswechsel versucht",
        fusszeile="Du musst nichts tun — dein Konto bleibt unverändert.",
    )
    text = (
        "Gerade hat jemand versucht, die E-Mail-Adresse eines anderen Ratslotse-Kontos "
        "auf diese Adresse zu ändern. Es gibt schon ein Konto dazu, deshalb ist nichts passiert.\n\n"
        "Du musst nichts tun — dein Konto bleibt unverändert.\n"
    )
    try:
        mid = send_email(email, subject, body, text=text,
                         api_key=settings.resend_api_key, sender=settings.email_from)
        protokolliere(owner_id, "email_change_info", subject, message_id=mid)
    except Exception:  # noqa: BLE001 — ein Hinweis, kein Muss
        logger.exception("email-change-conflict notice failed for %s", email)
        protokolliere(owner_id, "email_change_info", subject, ok=False)


def _send_email_changed_notice(alte_adresse: str, neue_adresse: str,
                               display_name: str | None = None,
                               owner_id: int | None = None) -> None:
    """Background task: Quittung an die alte Adresse, nachdem der Wechsel gilt."""
    settings = get_settings()
    if not settings.resend_api_key:
        return
    ziel = _html.escape(neue_adresse)
    subject = "Ratslotse – deine E-Mail-Adresse wurde geändert"
    body = render_html_email(
        subject,
        "<p style='margin:0'>Die E-Mail-Adresse deines Ratslotse-Kontos lautet ab "
        f"sofort:</p><p style='margin:10px 0 0;font-weight:600'>{ziel}</p>"
        "<p style='margin:10px 0 0'>Anmeldung, Benachrichtigungen und „Passwort "
        "vergessen“ laufen ab jetzt über die neue Adresse. An diese hier schicken "
        "wir nichts mehr.</p>",
        anlass="email_change_info",
        greeting_name=display_name,
        held="passwort",
        kicker="Dein Konto",
        title="Adresse geändert",
        fusszeile="Warst du das nicht? Dann antworte bitte umgehend auf diese E-Mail — "
                  "über diese Adresse erreichst du uns weiterhin.",
    )
    text = (
        f"Die E-Mail-Adresse deines Ratslotse-Kontos lautet ab sofort: {neue_adresse}\n\n"
        "Anmeldung, Benachrichtigungen und „Passwort vergessen“ laufen ab jetzt über "
        "die neue Adresse.\n\n"
        "Warst du das nicht? Dann antworte bitte umgehend auf diese E-Mail.\n"
    )
    try:
        mid = send_email(alte_adresse, subject, body, text=text,
                         reply_to=settings.feedback_email or settings.web_admin_email or None,
                         api_key=settings.resend_api_key, sender=settings.email_from)
        protokolliere(owner_id, "email_change_info", subject, message_id=mid)
    except Exception:  # noqa: BLE001 — der Wechsel ist durch, die Mail ist Kür
        logger.exception("email-changed notice failed for %s", alte_adresse)
        protokolliere(owner_id, "email_change_info", subject, ok=False)


@router.post("/verify-email", response_model=UserOut)
def verify_email(
    request: Request,
    body: VerifyEmailRequest,
    background: BackgroundTasks,
    store: Store = Depends(get_store),
) -> UserOut:
    """Confirm an email address from a valid verification token.

    Derselbe Endpunkt schließt BEIDES ab: die Erstbestätigung nach der
    Registrierung und einen Adresswechsel. Was von beidem, sagt der Token
    (``new_email``) — nicht die URL und nicht der Kontostand.

    **Wer den Link öffnet, zählt** (Sicherheitsprüfung 10/2026, F1/F3):

    * **Angemeldet als ein anderes Konto:** abgelehnt, der Link bleibt gültig.
      Sonst schickte jemand den Link SEINES Kontos herum, und die App wechselte
      still dorthin — mit allem, was danach eingegeben wird.
    * **Erstbestätigung ohne Sitzung des Kontos:** abgelehnt, bitte erst
      anmelden. Die Registrierung prüft nicht, wem die Adresse gehört: Wer
      eine fremde Adresse einträgt, legt das Passwort fest und hält eine
      Sitzung. Bestätigte die Besitzerin dieses Konto mit einem Klick, gehörte
      es danach beiden. Mit dieser Regel bestätigt nur, wer das Passwort
      kennt; die Besitzerin der Adresse geht über „Passwort vergessen“ — das
      setzt ein neues Passwort, beendet jede ältere Sitzung und bestätigt die
      Adresse mit (``reset_password``).
    * **Adresswechsel ohne Sitzung:** geht durch (der Wechsel wurde mit dem
      Passwort angestoßen), aber ohne neues Token.

    Ein Token für die App gibt es nur, wenn der Request schon die Sitzung
    genau dieses Kontos trägt.
    """
    token_hash = hashlib.sha256(body.token.encode()).hexdigest()
    now = datetime.utcnow().isoformat(timespec="seconds")
    ungueltig = HTTPException(status.HTTP_400_BAD_REQUEST,
                              "Der Bestätigungslink ist ungültig oder abgelaufen. "
                              "Bitte fordere einen neuen an.")
    vorab = store.peek_email_verification(token_hash, now)
    if vorab is None:
        raise ungueltig
    aufrufer = _sitzungskonto(request, store)
    if aufrufer and int(aufrufer["id"]) != vorab["user_id"]:
        raise HTTPException(status.HTTP_409_CONFLICT, LINK_FREMDES_KONTO)
    # Auch der Adresswechsel braucht die Sitzung des Kontos (zweite Prüfung
    # 10/2026, F10). Bis dahin galt ein Wechsel-Link für jeden, der ihn
    # öffnete: Ein Konto stieß den Wechsel auf eine FREMDE Adresse an, deren
    # Besitzerin klickte den Link — und die Adresse stand bestätigt im Konto
    # des Angreifers. „Mit Apple anmelden" mit dieser Adresse landete danach
    # dort. Wer auf einem anderen Gerät liest, nimmt den Code aus der Mail.
    if aufrufer is None:
        raise HTTPException(status.HTTP_401_UNAUTHORIZED, ERST_ANMELDEN)
    treffer = store.consume_email_verification(token_hash, now)
    if treffer is None:
        raise ungueltig
    return _bestaetigung_abschliessen(request, background, store, treffer, aufrufer)


def _bestaetigung_abschliessen(request: Request, background: BackgroundTasks, store: Store,
                               treffer: dict, aufrufer: dict | None) -> UserOut:
    """Was nach einem eingelösten Link ODER Code passiert — für beide gleich."""
    user_id = treffer["user_id"]
    neue_adresse = treffer["new_email"]
    vorher = store.get_web_user_by_id(user_id)
    # Zweiter Riegel: Eine Wegwerf-Adresse wird nie bestätigt. Erreichbar ist
    # das eigentlich nicht — sie bekommt weder Link noch Code (kern.email,
    # und beim Wechsel entsteht gar kein Code) —, aber eine Bestätigung darf
    # nicht daran hängen, dass ein 32-Byte-Token nie erraten wird. Dieselbe
    # Antwort wie bei einem verfallenen Link: Nichts verrät die Sperre.
    if is_disposable(neue_adresse or str((vorher or {}).get("email", ""))):
        logger.info("Bestätigung einer Wegwerf-Adresse abgewiesen (Konto %s)", user_id)
        raise HTTPException(status.HTTP_400_BAD_REQUEST,
                            "Der Bestätigungslink ist ungültig oder abgelaufen. "
                            "Bitte fordere einen neuen an.")
    # VOR dem Umschreiben merken. Seit `disabled` ein eigener Status ist,
    # trägt das Modell die Unterscheidung selbst — der Merker ist damit der
    # zweite Riegel, nicht mehr der einzige. Er bleibt für den Alt-Bestand:
    # Eine Datenbank, die die Migration auf `disabled` noch nicht gesehen hat,
    # trägt abgeschaltete Konten weiter als bestätigtes `pending`, und ohne
    # ihn schaltete ein Wechsel-Link sie frei.
    war_unbestaetigt = not (vorher or {}).get("email_verified")
    alte_adresse = str((vorher or {}).get("email", ""))

    if neue_adresse:
        if store.get_web_user_by_email(neue_adresse):
            raise HTTPException(
                status.HTTP_409_CONFLICT,
                "Diese E-Mail-Adresse ist inzwischen vergeben. Bitte fordere den "
                "Wechsel mit einer anderen Adresse erneut an.")
        try:
            store.update_email(user_id, neue_adresse)
        except sqlite3.IntegrityError:
            # Wettlauf zwischen Prüfung und UPDATE — jemand hat die Adresse in
            # genau diesem Moment registriert. Der UNIQUE-Index ist die einzige
            # Instanz, die das sicher entscheidet.
            raise HTTPException(
                status.HTTP_409_CONFLICT,
                "Diese E-Mail-Adresse ist inzwischen vergeben. Bitte fordere den "
                "Wechsel mit einer anderen Adresse erneut an.") from None
        if alte_adresse and not alte_adresse.endswith("@local"):
            background.add_task(_send_email_changed_notice, alte_adresse, neue_adresse,
                                None if war_unbestaetigt else (vorher or {}).get("display_name"),
                                user_id)
    else:
        store.set_email_verified(user_id, True)

    user = store.get_web_user_by_id(user_id)
    # A confirmed address activates the account — no manual admin approval.
    # Nur für ein Konto, das VORHER unbestätigt war (s. o.): Ein abgeschaltetes
    # darf sich hier nicht selbst zurückholen.
    if user and war_unbestaetigt and user.get("status") == "pending":
        store.set_web_user_status(user_id, "active")
        user = store.get_web_user_by_id(user_id)
        background.add_task(_notify_admins_registration, user["email"])
    if user and not neue_adresse:
        # Erst hier — nach verbranntem Token und bestätigter Adresse — kann das
        # konfigurierte Admin-Konto seine Rolle bekommen (Erst-Einrichtung).
        # Nur für die Adresse, mit der das Konto registriert wurde, nie nach
        # einem Wechsel: Sonst zog ein Konto per Wechsel auf WEB_ADMIN_EMAIL
        # um und war Admin (F10).
        user = _promote_configured_admin(store, user)
    # Die App bekommt ihr frisches Token nur, wenn sie schon als genau dieses
    # Konto angemeldet ist (s. o.) — ein Link aus einer Mail meldet niemanden an.
    return _to_out(user, _app_access_token(request, user, aufrufer) if aufrufer else None)


@router.post("/verify-code", response_model=UserOut)
def verify_code(
    request: Request,
    body: VerifyCodeRequest,
    background: BackgroundTasks,
    user: dict = Depends(get_current_user),
    store: Store = Depends(get_store),
) -> UserOut:
    """Die Adresse mit dem sechsstelligen Code aus der Mail bestätigen.

    Für den Fall, dass Mail und Sitzung auf verschiedenen Geräten liegen
    (registriert am Laptop, Mail am Handy): Den Code tippt man dort ein, wo man
    schon angemeldet ist. Er gehört zur Sitzung, nicht zum Gerät, auf dem die
    Mail liegt — wer ein Konto auf eine fremde Adresse angelegt hat, sieht ihn
    nie. Gilt für die Erstbestätigung wie für einen Adresswechsel; derselbe
    Token, der Link aus derselben Mail ist danach verbraucht.
    """
    verify_code_limiter.check(request, subject=user["id"])
    verify_code_ip_limiter.check(request)
    now = datetime.utcnow().isoformat(timespec="seconds")
    info = store.pending_email_code_info(int(user["id"]), now)
    wechsel = info["new_email"] if info else None
    if wechsel and not user.get("email_verified"):
        # Unbestätigte Konten können einen Adresswechsel nur über den Link
        # abschließen, nie per 6-stelligem Code (F8/F33).
        raise HTTPException(
            status.HTTP_400_BAD_REQUEST,
            "Für einen Adresswechsel vor der Erstbestätigung nutze bitte den Link in der E-Mail.",
        )
    ziel = (wechsel or str(user.get("email", ""))).lower().strip()
    # Echte Codes teilen sich das Zieladressen-Limit (`ziel`), damit paralleles
    # Raten über Konten hinweg bei 10 Versuchen/h stoppt (F8). Schein-Zeilen
    # (`unbestaetigbar:%`) zählen getrennt unter `decoy:{ziel}`: so können
    # fremde Schein-Versuche die echte Besitzerin nie aussperren, während ein
    # Angreifer dennoch dasselbe Limit-Verhalten sieht (kein F14-Orakel).
    ziel_schluessel = (
        ziel if (ziel and info and info["hat_echten_code"])
        else f"decoy:{ziel}" if (ziel and info and info["schein"])
        else None
    )
    if ziel_schluessel and verify_code_target_limiter.ist_voll(subject=ziel_schluessel):
        raise HTTPException(
            status.HTTP_429_TOO_MANY_REQUESTS,
            "Zu viele Fehlversuche für diese E-Mail-Adresse. Bitte warte etwas "
            "oder nutze den Bestätigungslink aus der E-Mail.",
            headers={"Retry-After": str(verify_code_target_limiter.window)},
        )
    code = "".join(z for z in body.code if z.isdigit())
    if len(code) != 6:
        raise HTTPException(status.HTTP_400_BAD_REQUEST, "Der Code hat sechs Ziffern.")
    ergebnis = store.consume_email_code(int(user["id"]), _code_hash(int(user["id"]), code),
                                        now, CODE_VERSUCHE)
    if ergebnis == "keiner":
        raise HTTPException(status.HTTP_400_BAD_REQUEST,
                            "Es gibt keinen offenen Code — fordere eine neue E-Mail an.")
    if ergebnis == "gesperrt":
        if ziel_schluessel:
            verify_code_target_limiter.zaehlen(subject=ziel_schluessel)
        raise HTTPException(status.HTTP_429_TOO_MANY_REQUESTS,
                            "Zu viele Fehlversuche — fordere eine neue E-Mail an.")
    if ergebnis == "falsch":
        if ziel_schluessel:
            verify_code_target_limiter.zaehlen(subject=ziel_schluessel)
        raise HTTPException(status.HTTP_400_BAD_REQUEST, "Der Code stimmt nicht.")
    assert isinstance(ergebnis, dict)
    return _bestaetigung_abschliessen(request, background, store, ergebnis, user)


@router.post("/resend-verification")
def resend_verification(
    request: Request,
    background: BackgroundTasks,
    user: dict = Depends(get_current_user),
    store: Store = Depends(get_store),
) -> Ok:
    """Re-send the verification link — an die Adresse, um die es gerade geht.

    Schwebt ein ADRESSWECHSEL, geht der Link an die neue Adresse; sonst an die
    eigene, noch unbestätigte. Beides über denselben Endpunkt, damit das
    Banner am unbestätigten Konto und der Knopf in der Konto-Karte dasselbe
    tun. Und weil `create_email_verification` alle älteren Tokens des Kontos
    verwirft, hätte ein zweiter Endpunkt hier sonst den schwebenden Wechsel
    stillschweigend gelöscht.
    """
    verify_email_limiter.check(request)
    settings = get_settings()
    now = datetime.utcnow().isoformat(timespec="seconds")
    wechsel = store.pending_email_change(int(user["id"]), now)
    if not wechsel and user.get("email_verified"):
        return {"ok": True}  # already verified, kein Wechsel offen — no-op
    email = (wechsel or str(user["email"])).lower().strip()
    if not settings.resend_api_key or email.endswith("@local"):
        raise HTTPException(status.HTTP_503_SERVICE_UNAVAILABLE,
                            "E-Mail-Versand ist nicht konfiguriert.")
    if is_disposable(email):
        # Dieselbe Antwort wie sonst, nur ohne Mail — s. kern/disposable_email.py.
        # Ohne neuen Token und ohne Protokollzeile: Es geht ja nichts raus.
        logger.info("Erneut senden an Wegwerf-Domain %s (Konto %s) — keine Mail",
                    domain_of(email), user["id"])
        return {"ok": True}
    expires = (datetime.utcnow() + timedelta(hours=_VERIFY_TTL_HOURS)).isoformat(timespec="seconds")
    unbestaetigt = not user.get("email_verified")
    if wechsel and (store.get_web_user_by_email(email)
                    or store.has_other_pending_email_change(email, int(user["id"]), now)):
        if not unbestaetigt:
            email_code_issue_target_limiter.check(request, subject=f"decoy:{email}")
        # Adresse ist bereits vergeben oder von einem anderen Wechsel belegt:
        # Schein-Token erneuern ohne Mail und ohne einlösbaren Code, damit die
        # Antwort und das anschließende verify-code-Verhalten nichts verraten (F8/F14).
        store.create_email_verification(
            int(user["id"]),
            f"gesperrt:{secrets.token_hex(24)}",
            expires,
            new_email=wechsel,
            code_hash=None if unbestaetigt else f"unbestaetigbar:{secrets.token_hex(16)}",
        )
        return {"ok": True}
    raw = secrets.token_urlsafe(32)
    token_hash = hashlib.sha256(raw.encode()).hexdigest()
    # Unbestätigte Konten bekommen bei einem Adresswechsel nur den Link,
    # keinen 6-stelligen Code (F8/F33).
    code = None if (wechsel and unbestaetigt) else _neuer_code()
    if code is not None:
        # Nur echte 6-stellige Codes zählen gegen das Zieladressen-Limit (F8).
        email_code_issue_target_limiter.check(request, subject=email)
    store.create_email_verification(
        int(user["id"]), token_hash, expires, new_email=wechsel,
        code_hash=None if code is None else _code_hash(int(user["id"]), code),
    )
    # Am Aufruf verzweigen statt die Funktion in eine Variable zu wählen: Die
    # beiden Versender haben verschiedene Parameternamen, eine gemeinsame
    # Variable wäre ein Union-Typ, den `add_task` nicht mehr prüfen kann.
    if wechsel:
        background.add_task(_send_email_change_link, email, raw, None,
                            int(user["id"]), code)
    else:
        background.add_task(_send_verification_email, email, raw, user.get("display_name"),
                            int(user["id"]), code)
    return {"ok": True}
