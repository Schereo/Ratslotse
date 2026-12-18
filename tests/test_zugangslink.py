"""Anmeldelinks aus Mails (``kern/zugangslink.py``, ``POST /api/auth/magic``).

Was hier hält, ist vor allem die **Grenze**: Ein Link meldet an, ist aber nie
selbst eine Sitzung, gilt zehn Tage, stirbt mit ``token_version`` — und die
Sitzung daraus darf das Konto nicht übernehmen.
"""
from __future__ import annotations

import os
import sys
import time
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "web" / "backend"))

from fastapi.testclient import TestClient  # noqa: E402
from app.config import get_settings  # noqa: E402
from app.main import app  # noqa: E402
from app import security  # noqa: E402
from kern import zugangslink  # noqa: E402
from kern.store import Store  # noqa: E402

RATSLOTSE_DB = os.environ["RATSLOTSE_DB"]


@pytest.fixture(autouse=True)
def frische_db(monkeypatch):
    monkeypatch.setenv("FEATURE_FLAGS", "zugangslinks")
    for suffix in ("", "-wal", "-shm"):
        Path(RATSLOTSE_DB + suffix).unlink(missing_ok=True)
    yield


@pytest.fixture
def client():
    return TestClient(app)


def _konto(client, email="leserin@example.org") -> int:
    r = client.post("/api/auth/register", json={"display_name": "Leserin", "email": email,
                                                 "password": "password123"})
    assert r.status_code == 201, r.text
    client.cookies.clear()
    store = Store(RATSLOTSE_DB)
    try:
        return store.get_web_user_by_email(email)["id"]
    finally:
        store.close()


def _link(uid: int, ver: int = 0, **kw) -> str:
    tok = zugangslink.token(uid, ver, geheimnis=get_settings().web_jwt_secret, **kw)
    assert tok
    return tok


# ---- Das Token --------------------------------------------------------------

def test_das_backend_nimmt_den_link_aus_kern_an_aber_nie_als_sitzung():
    tok = _link(7, 3)
    assert security.decode_magic_token(tok) == ("7", 3)
    assert security.decode_access_token(tok) is None


def test_ein_sitzungs_token_ist_kein_anmeldelink():
    assert security.decode_magic_token(security.create_access_token(7, 0)) is None


def test_nach_zehn_tagen_ist_er_wertlos():
    alt = _link(7, 0, jetzt=time.time() - zugangslink.TAGE * 86400 - 5)
    assert security.decode_magic_token(alt) is None
    assert zugangslink.TAGE == security.MAGIC_TAGE


def test_die_sitzung_aus_dem_link_bleibt_markiert():
    tok = security.create_access_token(7, 0, via=security.VIA_LINK)
    assert security.token_via(tok) == security.VIA_LINK
    assert security.decode_access_token(tok) == ("7", 0)
    assert security.token_via(security.create_access_token(7, 0)) is None


# ---- Vorschau (ohne Anmeldung) ----------------------------------------------

def test_vorschau_nennt_zielkonto_maskiert_und_meldet_nicht_an(client):
    uid = _konto(client, email="leserin@example.org")
    tok = _link(uid)
    r = client.post("/api/auth/magic/preview", json={"token": tok})
    assert r.status_code == 200, r.text
    daten = r.json()
    assert daten == {"valid": True, "display_name": "Leserin", "email_masked": "l***n@example.org"}
    # Keine Sitzung angelegt, kein Cookie gesetzt.
    assert "set-cookie" not in {k.lower() for k in r.headers}
    assert client.get("/api/auth/me").status_code == 401
    # Token bleibt unbenutzt und lässt sich nach Bestätigung einlösen.
    assert client.post("/api/auth/magic", json={"token": tok}).status_code == 200


def test_vorschau_ungueltig_gibt_valid_false_ohne_sitzung(client):
    uid = _konto(client)
    alt = _link(uid, jetzt=time.time() - 11 * 86400)
    sitzung = security.create_access_token(uid, 0)
    for tok in (alt, _link(uid, ver=1), "x" * 40, sitzung):
        r = client.post("/api/auth/magic/preview", json={"token": tok})
        assert r.status_code == 200, r.text
        assert r.json() == {"valid": False, "display_name": None, "email_masked": None}
    assert client.get("/api/auth/me").status_code == 401


def test_vorschau_sperrt_app_und_fremdaufrufe(client):
    uid = _konto(client)
    tok = _link(uid)
    assert client.post("/api/auth/magic/preview", json={"token": tok},
                       headers={"X-Client": "ios"}).status_code == 400
    assert client.post("/api/auth/magic/preview", json={"token": tok},
                       headers={"Sec-Fetch-Site": "cross-site"}).status_code == 403


def test_ohne_schalter_sind_vorschau_und_einloesen_aus(client, monkeypatch):
    uid = _konto(client)
    tok = _link(uid)
    monkeypatch.setenv("FEATURE_FLAGS", "")
    assert client.post("/api/auth/magic/preview", json={"token": tok}).status_code == 404
    assert client.post("/api/auth/magic", json={"token": tok}).status_code == 404


def test_email_maskierung_deckt_kurze_und_lange_adressen():
    from app.routers.auth import _maskiere_email
    assert _maskiere_email("a@example.org") == "*@example.org"
    assert _maskiere_email("ab@example.org") == "a*@example.org"
    assert _maskiere_email("tim@example.org") == "t*m@example.org"
    assert _maskiere_email("leserin@example.org") == "l***n@example.org"
    assert _maskiere_email("ohne-at") == ""


# ---- Einlösen ----------------------------------------------------------------

def test_ein_klick_meldet_an_und_die_sitzung_darf_lesen(client):
    uid = _konto(client)
    r = client.post("/api/auth/magic", json={"token": _link(uid)})
    assert r.status_code == 200, r.text
    assert client.get("/api/auth/me").status_code == 200


def test_abgelaufen_widerrufen_oder_falsch_gibt_401(client):
    uid = _konto(client)
    alt = _link(uid, jetzt=time.time() - 11 * 86400)
    assert client.post("/api/auth/magic", json={"token": alt}).status_code == 401
    # Abmelden überall hebt token_version — der Link stirbt mit.
    assert client.post("/api/auth/magic", json={"token": _link(uid, ver=1)}).status_code == 401
    assert client.post("/api/auth/magic", json={"token": "x" * 40}).status_code == 401
    # Ein Sitzungs-Token ist kein Anmeldelink.
    sitzung = security.create_access_token(uid, 0)
    assert client.post("/api/auth/magic", json={"token": sitzung}).status_code == 401


def test_ein_abgelaufener_link_landet_im_fehlersammler_ohne_token(client):
    uid = _konto(client)
    alt = _link(uid, jetzt=time.time() - 11 * 86400)
    assert client.post("/api/auth/magic", json={"token": alt}).status_code == 401
    assert client.post("/api/auth/magic", json={"token": _link(uid, ver=1)}).status_code == 401
    store = Store(RATSLOTSE_DB)
    try:
        zeilen = store._conn.execute(
            "SELECT exc_type, message, count FROM request_errors WHERE route = '/api/auth/magic'").fetchall()
    finally:
        store.close()
    texte = {z[1] for z in zeilen}
    assert any("abgelaufen" in t for t in texte) and any("widerrufen" in t for t in texte)
    assert all(alt not in t for t in texte)


def test_die_app_loest_keine_links_ein(client):
    uid = _konto(client)
    r = client.post("/api/auth/magic", json={"token": _link(uid)}, headers={"X-Client": "ios"})
    assert r.status_code == 400


def test_mit_der_link_sitzung_kein_passwort_keine_adresse_kein_loeschen(client):
    uid = _konto(client)
    client.post("/api/auth/magic", json={"token": _link(uid)})
    gesperrt = [
        client.post("/api/account/change-password",
                    json={"current_password": "password123", "new_password": "password456"}),
        client.post("/api/account/change-email", json={"email": "neu@example.org", "password": "password123"}),
        client.request("DELETE", "/api/account", json={"password": "password123"}),
    ]
    for r in gesperrt:
        assert r.status_code == 403, r.text
        assert "Passwort" in r.json()["detail"]
    # Einstellen darf sie.
    assert client.put("/api/account/notifications", json={"prefs": {"n7_news": False}}).status_code == 200


def test_der_app_kopf_macht_aus_der_link_sitzung_keine_volle(client):
    """``GET /api/auth/me`` stellt App-Clients ein frisches Token aus. Bis
    11/2026 ohne ``via`` — mit ``X-Client: ios`` tauschte eine Link-Sitzung
    sich so ein volles Token ein, und Adresswechsel wie Löschen gingen durch."""
    uid = _konto(client)
    assert client.post("/api/auth/magic", json={"token": _link(uid)}).status_code == 200
    r = client.get("/api/auth/me", headers={"X-Client": "ios"})
    assert r.status_code == 200, r.text
    token = r.json()["access_token"]
    assert token and security.token_via(token) == security.VIA_LINK

    client.cookies.clear()
    app_kopf = {"Authorization": f"Bearer {token}", "X-Client": "ios"}
    # Lesen darf das Token weiter, und die nächste Erneuerung bleibt markiert.
    erneut = client.get("/api/auth/me", headers=app_kopf)
    assert erneut.status_code == 200
    assert security.token_via(erneut.json()["access_token"]) == security.VIA_LINK
    # Übernehmen nicht.
    r = client.delete("/api/account/change-email", headers=app_kopf)
    assert r.status_code == 403, r.text
    assert "Passwort" in r.json()["detail"]


def test_die_bestaetigung_vergisst_die_herkunft_nicht(client):
    """Derselbe Weg über ``_bestaetigung_abschliessen``: Dort ist das Konto neu
    gelesen und trägt kein ``per_link`` mehr — die Herkunft kommt von der
    Sitzung, die den Code einlöst."""
    import hashlib
    from datetime import datetime, timedelta
    from app.routers.auth import _code_hash

    uid = _konto(client)
    store = Store(RATSLOTSE_DB)
    try:
        ablauf = (datetime.utcnow() + timedelta(hours=1)).isoformat(timespec="seconds")
        store.create_email_verification(uid, hashlib.sha256(b"x").hexdigest(), ablauf,
                                        new_email="neu@example.org",
                                        code_hash=_code_hash(uid, "123456"))
    finally:
        store.close()
    assert client.post("/api/auth/magic", json={"token": _link(uid)}).status_code == 200
    r = client.post("/api/auth/verify-code", json={"code": "123456"}, headers={"X-Client": "ios"})
    assert r.status_code == 200, r.text
    assert security.token_via(r.json()["access_token"]) == security.VIA_LINK


def test_eine_echte_anmeldung_bleibt_voll(client):
    _konto(client)
    r = client.post("/api/auth/login", json={"email": "leserin@example.org", "password": "password123"},
                    headers={"X-Client": "ios"})
    assert r.status_code == 200, r.text
    token = r.json()["access_token"]
    assert token and security.token_via(token) is None
    r = client.get("/api/auth/me", headers={"Authorization": f"Bearer {token}", "X-Client": "ios"})
    assert security.token_via(r.json()["access_token"]) is None


def test_die_verlaengerung_vergisst_die_herkunft_nicht(monkeypatch):
    from app import session
    from starlette.requests import Request as _R
    tok = security.create_access_token(7, 0, expires_minutes=1, via=security.VIA_LINK)
    monkeypatch.setattr(session, "Request", lambda scope: type("R", (), {"cookies": {session.COOKIE_NAME: tok}})())
    kopf = session._erneuertes_cookie({})
    assert kopf, "eine fast abgelaufene Sitzung wird verlängert"
    neu = kopf[0][1].decode().split(";")[0].split("=", 1)[1]
    assert security.token_via(neu) == security.VIA_LINK
    del _R


# ---- In der Mail -------------------------------------------------------------

def test_nur_eigene_links_bekommen_das_token():
    html = ("<a href='https://ratslotse.de/karte?von=n7_news'>a</a>"
            "<a href=\"https://ratsinfo.oldenburg.de/x\">b</a><a href='mailto:x@example.org'>c</a>")
    neu = zugangslink.einsetzen(html, "TOKEN", "https://ratslotse.de")
    assert "https://ratslotse.de/karte?von=n7_news&ml=TOKEN" in neu
    assert "ratsinfo.oldenburg.de/x\"" in neu and "mailto:x@example.org'" in neu


def test_ohne_schalter_oder_fuer_andere_anlaesse_bleibt_die_mail_wie_sie_ist(monkeypatch):
    class _Store:
        class _conn:  # noqa: N801
            @staticmethod
            def execute(sql, args):
                return type("C", (), {"fetchone": staticmethod(lambda: (0,))})()
    html = "<a href='https://ratslotse.de/karte'>a</a>"
    monkeypatch.setenv("WEB_JWT_SECRET", "geheim")
    monkeypatch.setenv("FEATURE_FLAGS", "")
    assert zugangslink.fuer_mail(_Store, 1, "n7_news", html, "https://ratslotse.de") == html
    monkeypatch.setenv("FEATURE_FLAGS", "zugangslinks")
    assert "ml=" in zugangslink.fuer_mail(_Store, 1, "n7_news", html, "https://ratslotse.de")
    assert zugangslink.fuer_mail(_Store, 1, "n2_thema", html, "https://ratslotse.de") == html
