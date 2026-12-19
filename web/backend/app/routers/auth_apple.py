"""Sign in with Apple (RL-1002): Identity-Token verifizieren, Konto verknüpfen.

Die native App holt über das Apple-SDK ein RS256-signiertes Identity-Token und
schickt es hierher. Verifiziert wird gegen Apples JWKS (Signatur, iss, aud,
exp); danach gilt:

- ``apple_sub`` bekannt → Anmeldung in dieses Konto.
- sonst: gleiche (von Apple bestätigte) E-Mail vorhanden → Konto verknüpfen —
  auch Private-Relay-Adressen sind normale Mailadressen.
- sonst: neues Konto, sofort aktiv (Apple bestätigt die Adresse), ohne eigenes
  Passwort (``password_set = 0``; über „Passwort vergessen" nachrüstbar).
"""
from __future__ import annotations

import json
import logging
import secrets
import time
import base64
import urllib.parse
import urllib.request

from cryptography.hazmat.primitives import hashes, serialization
from cryptography.hazmat.primitives.asymmetric import ec
from cryptography.hazmat.primitives.asymmetric.utils import decode_dss_signature

from fastapi import APIRouter, Depends, HTTPException, Request, Response, status
from pydantic import BaseModel, Field

from kern.store import Store

from ..clients import client_kind, is_app_client
from ..config import get_settings
from ..deps import get_store
from ..ratelimit import login_limiter
from ..schemas import UserOut, name_zulaessig
from ..security import decode_rs256_token, hash_password
from .auth import _app_access_token, _promote_configured_admin, _set_auth_cookie, _to_out

logger = logging.getLogger("ratslotse.web.auth_apple")

router = APIRouter(prefix="/api/auth", tags=["auth"])

APPLE_ISSUER = "https://appleid.apple.com"
APPLE_JWKS_URL = "https://appleid.apple.com/auth/keys"
APPLE_TOKEN_URL = "https://appleid.apple.com/auth/token"
APPLE_REVOKE_URL = "https://appleid.apple.com/auth/revoke"

# Apples Schlüssel rotieren selten — 24 h Cache erspart jedem Login den
# JWKS-Roundtrip; bei unbekannter kid wird einmal zwangs-erneuert.
_JWKS_CACHE: dict = {"at": 0.0, "keys": []}
_JWKS_TTL = 24 * 3600


class AppleLoginRequest(BaseModel):
    identity_token: str = Field(min_length=20, max_length=4096)
    # Apple übermittelt den Namen NUR bei der ersten Autorisierung und NICHT im
    # signierten Token — er kommt daher ungeprüft vom Client. Das ist vertretbar,
    # weil ein Anzeigename keine Berechtigung trägt; er wird ausschließlich für
    # ein frisch angelegtes bzw. noch namenloses Konto übernommen (siehe unten).
    given_name: str = Field(default="", max_length=60)
    family_name: str = Field(default="", max_length=60)


def _fetch_jwks() -> list[dict]:
    req = urllib.request.Request(APPLE_JWKS_URL, headers={"User-Agent": "ratslotse-backend"})
    with urllib.request.urlopen(req, timeout=10) as resp:  # noqa: S310 — feste https-URL
        return json.loads(resp.read()).get("keys", [])


def _apple_keys(force: bool = False) -> list[dict]:
    now = time.time()
    if force or not _JWKS_CACHE["keys"] or now - _JWKS_CACHE["at"] > _JWKS_TTL:
        try:
            _JWKS_CACHE.update(at=now, keys=_fetch_jwks())
        except Exception as exc:  # noqa: BLE001
            logger.warning("Apple-JWKS nicht erreichbar: %r", exc)
            if not _JWKS_CACHE["keys"]:
                raise HTTPException(
                    status.HTTP_503_SERVICE_UNAVAILABLE,
                    "Apple-Anmeldung derzeit nicht verfügbar — bitte später erneut versuchen.",
                ) from exc
    return _JWKS_CACHE["keys"]


def verify_apple_identity_token(identity_token: str) -> dict:
    """Signatur + iss/aud/exp prüfen; gibt die Token-Claims zurück (401 sonst)."""
    settings = get_settings()
    payload = decode_rs256_token(identity_token, _apple_keys())
    if payload is None:
        # kid evtl. frisch rotiert → einmal mit erzwungenem JWKS-Refresh.
        payload = decode_rs256_token(identity_token, _apple_keys(force=True))
    if payload is None:
        # Der Grund gehört ins Log, nicht in die Antwort: Nach außen bleibt jede
        # Ablehnung ununterscheidbar (sonst verrät sie, welche aud gelten).
        # Ohne diese Zeilen sah eine kaputte Konfiguration exakt aus wie ein
        # gefälschtes Token — genau daran war zuletzt nicht zu erkennen, warum
        # der Browser-Login scheiterte.
        logger.warning("Apple-Login abgelehnt: Signatur/Format ungültig")
        raise HTTPException(status.HTTP_401_UNAUTHORIZED, "Apple-Anmeldung ungültig oder abgelaufen.")

    audiences = {settings.apple_bundle_id}
    if settings.apple_service_id:
        audiences.add(settings.apple_service_id)
    aud = payload.get("aud")
    aud_ok = aud in audiences or (isinstance(aud, list) and any(a in audiences for a in aud))
    if payload.get("iss") != APPLE_ISSUER:
        logger.warning("Apple-Login abgelehnt: unerwarteter Aussteller %r", payload.get("iss"))
        raise HTTPException(status.HTTP_401_UNAUTHORIZED, "Apple-Anmeldung ungültig oder abgelaufen.")
    if not aud_ok:
        logger.warning("Apple-Login abgelehnt: aud=%r, erlaubt sind %s "
                       "(Bundle-ID = App, Services ID = Browser)", aud, sorted(audiences))
        raise HTTPException(status.HTTP_401_UNAUTHORIZED, "Apple-Anmeldung ungültig oder abgelaufen.")
    if not payload.get("sub"):
        logger.warning("Apple-Login abgelehnt: Token ohne sub")
        raise HTTPException(status.HTTP_401_UNAUTHORIZED, "Apple-Anmeldung ungültig oder abgelaufen.")
    return payload


def _b64url(data: bytes) -> str:
    return base64.urlsafe_b64encode(data).rstrip(b"=").decode("ascii")


def _apple_client_secret(client_id: str) -> str | None:
    """Kurzlebiges ES256-Client-Secret für Token-Austausch und Widerruf."""
    settings = get_settings()
    if not (settings.apple_team_id and settings.apple_key_id and settings.apple_private_key):
        logger.error("Apple-Token-Widerruf nicht konfiguriert: TEAM_ID/KEY_ID/PRIVATE_KEY fehlen")
        return None
    now = int(time.time())
    header = _b64url(json.dumps({"alg": "ES256", "kid": settings.apple_key_id}, separators=(",", ":")).encode())
    claims = _b64url(json.dumps({
        "iss": settings.apple_team_id,
        "iat": now,
        "exp": now + 300,
        "aud": APPLE_ISSUER,
        "sub": client_id,
    }, separators=(",", ":")).encode())
    key_text = settings.apple_private_key.replace("\\n", "\n").encode()
    key = serialization.load_pem_private_key(key_text, password=None)
    if not isinstance(key, ec.EllipticCurvePrivateKey):
        raise ValueError("Apple Private Key ist kein EC-Schlüssel")
    der = key.sign(f"{header}.{claims}".encode("ascii"), ec.ECDSA(hashes.SHA256()))
    r, s = decode_dss_signature(der)
    signature = _b64url(r.to_bytes(32, "big") + s.to_bytes(32, "big"))
    return f"{header}.{claims}.{signature}"


def revoke_apple_authorization_code(authorization_code: str, client_id: str) -> bool:
    """Tauscht den frischen Apple-Code und widerruft das erhaltene Token.

    Wird bei der Kontolöschung ausgeführt. Fehler werden protokolliert, dürfen
    das DSGVO-Löschrecht aber nicht blockieren.
    """
    try:
        secret = _apple_client_secret(client_id)
        if not secret or not authorization_code:
            return False
        exchange = urllib.parse.urlencode({
            "client_id": client_id,
            "client_secret": secret,
            "code": authorization_code,
            "grant_type": "authorization_code",
        }).encode()
        request = urllib.request.Request(
            APPLE_TOKEN_URL, data=exchange,
            headers={"Content-Type": "application/x-www-form-urlencoded", "User-Agent": "ratslotse-backend"},
        )
        with urllib.request.urlopen(request, timeout=12) as response:  # noqa: S310 — feste Apple-URL
            tokens = json.loads(response.read())
        token = tokens.get("refresh_token") or tokens.get("access_token")
        if not token:
            logger.error("Apple-Code ausgetauscht, aber kein widerrufbares Token erhalten")
            return False
        revoke = urllib.parse.urlencode({
            "client_id": client_id,
            "client_secret": secret,
            "token": token,
            "token_type_hint": "refresh_token" if tokens.get("refresh_token") else "access_token",
        }).encode()
        request = urllib.request.Request(
            APPLE_REVOKE_URL, data=revoke,
            headers={"Content-Type": "application/x-www-form-urlencoded", "User-Agent": "ratslotse-backend"},
        )
        with urllib.request.urlopen(request, timeout=12) as response:  # noqa: S310 — feste Apple-URL
            return response.status == 200
    except Exception:  # noqa: BLE001 — Kontolöschung darf bei Apple-Ausfall weitergehen
        logger.exception("Apple-Autorisierung konnte bei Kontolöschung nicht widerrufen werden")
        return False


@router.post("/apple", response_model=UserOut)
def apple_login(
    request: Request,
    body: AppleLoginRequest,
    response: Response,
    store: Store = Depends(get_store),
) -> UserOut:
    login_limiter.check(request)
    claims = verify_apple_identity_token(body.identity_token)
    sub = str(claims["sub"])
    # Nur die E-Mail aus dem signierten Token zählt — eine Client-Angabe wäre
    # fälschbar und würde fremde Konten verknüpfbar machen.
    email = str(claims.get("email") or "").lower().strip()
    apple_name = " ".join(p for p in (body.given_name.strip(), body.family_name.strip()) if p)[:60]
    if apple_name and not name_zulaessig(apple_name):
        # Ungeprüfte Client-Eingabe — unzulässige Namen (Links, Domains,
        # Telefonnummern) verwerfen, damit sie nicht in Einladungsmails landen (F21).
        logger.info("Apple-Anzeigename verworfen (unzulässig)")
        apple_name = ""

    user = store.get_web_user_by_apple_sub(sub)
    if user is None and email:
        existing = store.get_web_user_by_email(email)
        if existing:
            # Verknüpfen: gleiche, von Apple bestätigte Adresse. Apple bestätigt
            # damit auch die Mailbox — ein evtl. offener Verifizierungs-Schwebezustand
            # ist erledigt.
            #
            # Freigeschaltet wird aber NUR ein Konto, das vorher wegen der
            # unbestätigten Adresse gesperrt war. `status == "pending"` heißt
            # nämlich zweierlei: „E-Mail noch nicht bestätigt" UND „von einem
            # Admin deaktiviert". Ohne diese Unterscheidung holte sich ein
            # gesperrtes Konto seine Freischaltung über „Mit Apple anmelden"
            # selbst zurück — die Moderationsentscheidung war damit aushebelbar,
            # sobald die Apple-ID dieselbe bestätigte Adresse trug.
            war_unbestaetigt = not existing.get("email_verified")
            if war_unbestaetigt:
                # **Ein unbestätigtes Konto gehört noch niemandem.** Wer eine
                # fremde Adresse mit eigenem Passwort registriert, kommt nicht
                # weiter als bis zur Bestätigungs-Wand — bis die echte Person
                # sich mit Apple anmeldet und das Konto damit bestätigt. Bis
                # 10/2026 galten danach Passwort und Sitzung des Anmeldenden
                # weiter (90 Tage), und er las mit, was die Person speicherte.
                # Deshalb: Passwort durch einen Zufallswert ersetzen (das Konto
                # gilt als Apple-only, ein eigenes geht über den Reset-Weg),
                # alle Sitzungen beenden und die Push-Geräte des Vorbesitzers
                # abmelden.
                store.update_password_hash(existing["id"], hash_password(secrets.token_urlsafe(32)))
                # Beendet auch die Push-Geräte, offene Reset-Links und die
                # Kalender-Adresse des Vorbesitzers (s. Store).
                store.increment_token_version(existing["id"])
                # Und seine Passkeys — jeder davon wäre ein Weg zurück.
                store.delete_web_passkeys(existing["id"])
            store.link_apple_sub(existing["id"], sub,
                                 password_set=False if war_unbestaetigt else None)
            if war_unbestaetigt:
                store.set_email_verified(existing["id"])
                if existing.get("status") == "pending":
                    store.set_web_user_status(existing["id"], "active")
            user = store.get_web_user_by_id(existing["id"])
            logger.info("Apple-Konto mit bestehendem Konto %s verknüpft", existing["id"])
    if user is None:
        if not email:
            # Ohne sub-Treffer UND ohne E-Mail-Claim können wir kein Konto
            # zuordnen. Passiert praktisch nur, wenn die App-Berechtigung auf
            # Apple-Seite verwaist ist — dort lösen und neu autorisieren.
            raise HTTPException(
                status.HTTP_400_BAD_REQUEST,
                "Apple hat keine E-Mail-Adresse übermittelt. Bitte entferne Ratslotse in den "
                "Apple-ID-Einstellungen unter „Mit Apple anmelden“ und versuche es erneut.",
            )
        # Neues Konto: Apple bestätigt die Adresse → sofort aktiv; Platzhalter-
        # Passwort (nicht anmeldbar), bis über den Reset-Weg eines gesetzt wird.
        # Apple hat die Adresse bestätigt, deshalb darf die konfigurierte
        # Admin-Adresse hier Admin werden — aber über dieselbe eine
        # Entscheidungsstelle wie nach der Mail-Bestätigung
        # (`_promote_configured_admin`), also nur, solange es noch gar keinen
        # Admin gibt. Bis 10/2026 stand hier eine eigene Abkürzung ohne diese
        # Bedingung: Ein bewusst herabgestuftes Admin-Konto löschte sich und
        # meldete sich mit Apple neu an — und war wieder Admin (F13).
        user_id = store.create_web_user(
            email, hash_password(secrets.token_urlsafe(32)),
            "user", "active", email_verified=True,
            signup_client=client_kind(request),
        )
        # Wie bei der Registrierung mit Passwort: Im Browser fragt der
        # Assistent gleich danach, also nichts vorbelegen; die App fragt
        # nur nach Push und behält deshalb die E-Mail als Rückfallweg.
        store.set_delivery_channel(user_id, "email" if is_app_client(request) else "off")
        store.link_apple_sub(user_id, sub, password_set=False)
        if apple_name:
            store.set_display_name(user_id, apple_name)
        user = _promote_configured_admin(store, store.get_web_user_by_id(user_id))
        logger.info("Neues Konto %s über Apple erstellt", user_id)

    # Nachtrag für Konten, die vor „name" im Scope entstanden sind: Wer sich
    # bei Apple neu autorisiert, liefert den Namen noch einmal — aber nur füllen,
    # nie überschreiben, sonst ersetzte der Apple-Name einen selbst gewählten.
    if apple_name and not (user.get("display_name") or "").strip():
        store.set_display_name(user["id"], apple_name)
        user = store.get_web_user_by_id(user["id"])

    _set_auth_cookie(response, user, request)
    return _to_out(user, _app_access_token(request, user))
