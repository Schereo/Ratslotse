"""OAuth für den MCP-Server (``routers/mcp_oauth.py``).

Festgehalten wird der ganze Weg, den ChatGPT geht — Metadaten, Registrierung,
Freigabe, Code gegen Token, Werkzeugaufruf, Erneuerung — und vor allem die
Stellen, an denen er scheitern MUSS: fremde Rücksprungadresse, falsches
PKCE, fremde Ressource, Code oder Erneuerungs-Token zum zweiten Mal, Konto
ohne Recht, abgemeldetes Konto, getrennte Verbindung.
"""
from __future__ import annotations

import base64
import gzip
import hashlib
import json
import os
import socket
import sys
import threading
import time
import zlib
from datetime import timedelta
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from urllib.parse import parse_qs, urlsplit

import httpcore
import pytest

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "web" / "backend"))

from fastapi.testclient import TestClient  # noqa: E402
from app.main import app  # noqa: E402
from app.routers import mcp as mcp_router  # noqa: E402
from app.routers import mcp_oauth  # noqa: E402
from council.scraper import AgendaItem, CouncilSession  # noqa: E402
from council.store import CouncilStore  # noqa: E402
from kern.store import USER_OWNED_TABLES, Store  # noqa: E402

_ECHTES_CIMD_ABRUFEN = mcp_oauth.cimd_abrufen

RATSLOTSE_DB = os.environ["RATSLOTSE_DB"]
COUNCIL_DB = os.environ["COUNCIL_DB"]

REDIRECT = "https://chatgpt.com/connector/oauth/abc123"
VERIFIER = "v" * 43 + "-erfunden_und_lang_genug"
CHALLENGE = base64.urlsafe_b64encode(hashlib.sha256(VERIFIER.encode()).digest()).rstrip(b"=").decode()


@pytest.fixture(autouse=True)
def frische_dbs(monkeypatch):
    for base in (RATSLOTSE_DB, COUNCIL_DB):
        for suffix in ("", "-wal", "-shm"):
            Path(base + suffix).unlink(missing_ok=True)
    monkeypatch.setenv("FEATURE_FLAGS", "mcp-server")
    mcp_router.zaehler_vergessen()
    # Kein Test geht ins Netz: Wer CIMD braucht, setzt den Abruf selbst.
    monkeypatch.setattr(mcp_oauth, "cimd_abrufen", lambda url: "kein Netz im Test")
    yield


@pytest.fixture
def client():
    return TestClient(app)


def _konto(client, email="agentin@example.org", rollen=("mcp_access",)) -> int:
    r = client.post("/api/auth/register", json={"display_name": "Agentin", "email": email,
                                                 "password": "password123"})
    assert r.status_code == 201, r.text
    store = Store(RATSLOTSE_DB)
    try:
        uid = store.get_web_user_by_email(email)["id"]
        store.set_web_user_roles(uid, list(rollen))
    finally:
        store.close()
    client.post("/api/auth/login", json={"email": email, "password": "password123"})
    return uid


def _registrieren(redirect=REDIRECT, name="ChatGPT") -> str:
    r = TestClient(app).post("/api/oauth/register", json={
        "client_name": name, "redirect_uris": [redirect],
        "grant_types": ["authorization_code", "refresh_token"], "response_types": ["code"],
        "token_endpoint_auth_method": "none"})
    assert r.status_code == 201, r.text
    assert r.json()["token_endpoint_auth_method"] == "none"
    return r.json()["client_id"]


def _anfrage(client_id: str, **anders) -> dict:
    p = {"response_type": "code", "client_id": client_id, "redirect_uri": REDIRECT,
         "code_challenge": CHALLENGE, "code_challenge_method": "S256", "state": "zustand-1",
         "scope": "ratsdaten:lesen", "resource": mcp_oauth.resource()}
    p.update(anders)
    return {k: v for k, v in p.items() if v is not None}


def _code(client, client_id: str, **anders) -> str:
    r = client.post("/api/oauth/authorize", json={**_anfrage(client_id, **anders), "approve": True})
    assert r.status_code == 200, r.text
    ziel = urlsplit(r.json()["redirect"])
    assert f"{ziel.scheme}://{ziel.netloc}{ziel.path}" == anders.get("redirect_uri", REDIRECT)
    q = parse_qs(ziel.query)
    assert q["state"] == ["zustand-1"]
    assert q["iss"] == [mcp_oauth.issuer()]
    return q["code"][0]


def _tauschen(code: str, client_id: str, verifier: str = VERIFIER, **anders):
    daten = {"grant_type": "authorization_code", "code": code, "redirect_uri": REDIRECT,
             "client_id": client_id, "code_verifier": verifier,
             "resource": mcp_oauth.resource()}
    daten.update(anders)
    return TestClient(app).post("/api/oauth/token", data={k: v for k, v in daten.items()
                                                          if v is not None})


def _erneuern(refresh: str, client_id: str):
    return TestClient(app).post("/api/oauth/token", data={
        "grant_type": "refresh_token", "refresh_token": refresh, "client_id": client_id})


def _rpc(token: str | None, methode: str = "ping", params: dict | None = None):
    kopf = {"Authorization": f"Bearer {token}"} if token else {}
    return TestClient(app).post("/api/mcp", headers=kopf, json={
        "jsonrpc": "2.0", "id": 1, "method": methode, "params": params or {}})


def _verbinden(client) -> tuple[str, dict]:
    cid = _registrieren()
    r = _tauschen(_code(client, cid), cid)
    assert r.status_code == 200, r.text
    return cid, r.json()


# ---- Metadaten --------------------------------------------------------------

def test_metadaten_nennen_was_chatgpt_braucht():
    c = TestClient(app)
    pr = c.get("/.well-known/oauth-protected-resource").json()
    assert pr["resource"] == mcp_oauth.resource() and pr["resource"].endswith("/api/mcp")
    assert pr["authorization_servers"] == [mcp_oauth.issuer()]
    assert c.get("/.well-known/oauth-protected-resource/api/mcp").json() == pr
    asm = c.get("/.well-known/oauth-authorization-server").json()
    assert asm["issuer"] == mcp_oauth.issuer()
    # Ohne S256 hier bricht ChatGPT ab, bevor es überhaupt fragt.
    assert asm["code_challenge_methods_supported"] == ["S256"]
    assert asm["client_id_metadata_document_supported"] is True
    assert asm["registration_endpoint"].endswith("/api/oauth/register")
    assert asm["authorization_endpoint"].endswith("/oauth/freigeben")
    assert asm["authorization_response_iss_parameter_supported"] is True


def test_401_vom_server_zeigt_den_weg_zur_anmeldung():
    r = _rpc(None)
    assert r.status_code == 401
    kopf = r.headers["WWW-Authenticate"]
    assert f'resource_metadata="{mcp_oauth.resource_metadata_url()}"' in kopf
    assert 'scope="ratsdaten:lesen"' in kopf


def test_ohne_schalter_gibt_es_nichts(client, monkeypatch):
    monkeypatch.setenv("FEATURE_FLAGS", "")
    c = TestClient(app)
    assert c.get("/.well-known/oauth-protected-resource").status_code == 404
    assert c.get("/.well-known/oauth-authorization-server").status_code == 404
    assert c.post("/api/oauth/register", json={"redirect_uris": [REDIRECT]}).status_code == 404
    assert c.post("/api/oauth/token", data={"grant_type": "x"}).status_code == 404
    assert c.get("/api/oauth/authorize").status_code == 404


# ---- Der ganze Weg ----------------------------------------------------------

def test_chatgpt_weg_bis_zum_werkzeug(client):
    _konto(client)
    cid = _registrieren()

    # Ohne Sitzung: Die Seite schickt zur Anmeldung.
    ohne = TestClient(app).get("/api/oauth/authorize", params=_anfrage(cid)).json()
    assert ohne["status"] == "login"
    assert ohne["client_name"] == "ChatGPT" and ohne["redirect_host"] == "chatgpt.com"
    assert ohne["redirect_kind"] == "web"

    mit = client.get("/api/oauth/authorize", params=_anfrage(cid)).json()
    assert mit["status"] == "ready" and not mit["already_connected"] and not mit["at_limit"]

    r = _tauschen(_code(client, cid), cid)
    assert r.status_code == 200, r.text
    t = r.json()
    assert t["token_type"] == "Bearer" and t["expires_in"] == 3600
    assert t["access_token"].startswith("rloat_") and t["refresh_token"].startswith("rlort_")
    assert r.headers["Cache-Control"] == "no-store"

    cs = CouncilStore(COUNCIL_DB)
    cs.save_session(CouncilSession(4711, "Rat", "2026-06-29", "18:00", "PFL",
                                   agenda_items=[AgendaItem("Ö 5", "Radweg Ammerländer Heerstraße")]))
    cs._insert_decision(4711, 0, "decision", None, "Ö 5", "Radweg Ammerländer Heerstraße",
                        "Der Rat beschließt den Ausbau.", "accepted", None, None, None,
                        ["SPD"], "26/0101", None, None)
    cs._conn.commit()
    cs.close()
    a = _rpc(t["access_token"], "tools/call",
             {"name": "search_decisions", "arguments": {"committee": "Rat"}})
    assert a.status_code == 200, a.text
    ergebnis = a.json()["result"]
    assert ergebnis["isError"] is False
    assert "Ammerländer" in ergebnis["content"][0]["text"]

    # In den Einstellungen steht er als verbundener Agent.
    liste = client.get("/api/account/mcp-grants").json()
    assert [g["client_name"] for g in liste["grants"]] == ["ChatGPT"]
    assert liste["grants"][0]["redirect_host"] == "chatgpt.com"


def test_erneuern_rotiert_und_altes_token_kippt_die_freigabe(client):
    _konto(client)
    cid, t = _verbinden(client)
    r = _erneuern(t["refresh_token"], cid)
    assert r.status_code == 200, r.text
    neu = r.json()
    assert neu["refresh_token"] != t["refresh_token"]
    assert _rpc(t["access_token"]).status_code == 401      # das alte Zugangs-Token ist weg
    assert _rpc(neu["access_token"]).status_code == 200

    # Das abgelöste Erneuerungs-Token taucht wieder auf: Diebstahl angenommen.
    assert _erneuern(t["refresh_token"], cid).status_code == 400
    assert _rpc(neu["access_token"]).status_code == 401
    assert _erneuern(neu["refresh_token"], cid).status_code == 400


def test_code_zweimal_widerruft_alles(client):
    _konto(client)
    cid = _registrieren()
    code = _code(client, cid)
    t = _tauschen(code, cid).json()
    zweiter = _tauschen(code, cid)
    assert zweiter.status_code == 400 and zweiter.json()["error"] == "invalid_grant"
    assert _rpc(t["access_token"]).status_code == 401


def test_falsches_pkce_verbrennt_den_code(client):
    _konto(client)
    cid = _registrieren()
    code = _code(client, cid)
    assert _tauschen(code, cid, verifier="x" * 43).status_code == 400
    # Auch mit dem richtigen Verifier ist er danach nichts mehr wert.
    assert _tauschen(code, cid).status_code == 400


def test_code_gilt_nur_kurz(client, monkeypatch):
    _konto(client)
    cid = _registrieren()
    monkeypatch.setattr(mcp_oauth, "CODE_TTL", timedelta(seconds=-1))
    r = _tauschen(_code(client, cid), cid)
    assert r.status_code == 400 and r.json()["error_description"] == "code expired"


def test_code_gehoert_zu_client_und_rueckweg(client):
    _konto(client)
    cid = _registrieren()
    fremd = _registrieren(name="Anderer")
    assert _tauschen(_code(client, cid), fremd).status_code == 400
    r = _tauschen(_code(client, cid), cid, redirect_uri="https://chatgpt.com/anders")
    assert r.status_code == 400


def test_abgelaufenes_zugangs_token(client):
    _konto(client)
    _, t = _verbinden(client)
    store = Store(RATSLOTSE_DB)
    store._conn.execute("UPDATE mcp_oauth_grants SET access_expires = '2020-01-01T00:00:00+00:00'")
    store._conn.commit()
    store.close()
    r = _rpc(t["access_token"])
    assert r.status_code == 401 and 'error="invalid_token"' in r.headers["WWW-Authenticate"]


# ---- Was nie durchgehen darf ------------------------------------------------

def test_fremde_ruecksprungadresse_wird_nie_angesteuert(client):
    _konto(client)
    cid = _registrieren()
    boese = "https://angreifer.example.org/fang"
    pruef = client.get("/api/oauth/authorize", params=_anfrage(cid, redirect_uri=boese)).json()
    assert pruef["status"] == "error" and pruef["cancel_url"] is None
    r = client.post("/api/oauth/authorize",
                    json={**_anfrage(cid, redirect_uri=boese), "approve": True})
    assert r.status_code == 400
    # Auch ein Anhängsel an die echte Adresse ist eine andere Adresse.
    r = client.post("/api/oauth/authorize",
                    json={**_anfrage(cid, redirect_uri=REDIRECT + "/../x"), "approve": True})
    assert r.status_code == 400


def test_ohne_pkce_oder_mit_plain_geht_es_zurueck_mit_fehler(client):
    _konto(client)
    cid = _registrieren()
    for anders in ({"code_challenge": None}, {"code_challenge_method": "plain"}):
        r = client.post("/api/oauth/authorize", json={**_anfrage(cid, **anders), "approve": True})
        assert r.status_code == 200
        q = parse_qs(urlsplit(r.json()["redirect"]).query)
        assert q["error"] == ["invalid_request"] and "code" not in q


def test_fremde_ressource_wird_abgewiesen(client):
    _konto(client)
    cid = _registrieren()
    r = client.post("/api/oauth/authorize",
                    json={**_anfrage(cid, resource="https://anderer.example.org/mcp"),
                          "approve": True})
    assert parse_qs(urlsplit(r.json()["redirect"]).query)["error"] == ["invalid_target"]
    code = _code(client, cid)
    assert _tauschen(code, cid, resource="https://anderer.example.org/mcp").status_code == 400


def test_ablehnen_schickt_access_denied(client):
    _konto(client)
    cid = _registrieren()
    r = client.post("/api/oauth/authorize", json={**_anfrage(cid), "approve": False})
    q = parse_qs(urlsplit(r.json()["redirect"]).query)
    assert q["error"] == ["access_denied"] and q["state"] == ["zustand-1"]


def test_ohne_recht_keine_freigabe(client):
    _konto(client, rollen=())
    cid = _registrieren()
    pruef = client.get("/api/oauth/authorize", params=_anfrage(cid)).json()
    assert pruef["status"] == "forbidden"
    assert parse_qs(urlsplit(pruef["cancel_url"]).query)["error"] == ["access_denied"]
    assert client.post("/api/oauth/authorize",
                       json={**_anfrage(cid), "approve": True}).status_code == 403


def test_rolle_weg_heisst_kein_zugang_mehr(client):
    uid = _konto(client)
    cid, t = _verbinden(client)
    store = Store(RATSLOTSE_DB)
    store.set_web_user_roles(uid, [])
    store.close()
    assert _rpc(t["access_token"]).status_code == 403
    assert _erneuern(t["refresh_token"], cid).status_code == 400


def test_ueberall_abmelden_beendet_die_freigabe(client):
    uid = _konto(client)
    cid, t = _verbinden(client)
    store = Store(RATSLOTSE_DB)
    store.increment_token_version(uid)
    store.close()
    assert _rpc(t["access_token"]).status_code == 401
    assert _erneuern(t["refresh_token"], cid).status_code == 400


def test_trennen_in_den_einstellungen(client):
    _konto(client)
    cid, t = _verbinden(client)
    gid = client.get("/api/account/mcp-grants").json()["grants"][0]["id"]
    assert client.delete(f"/api/account/mcp-grants/{gid}").json() == {"ok": True}
    assert _rpc(t["access_token"]).status_code == 401
    assert _erneuern(t["refresh_token"], cid).status_code == 400
    assert client.get("/api/account/mcp-grants").json()["grants"] == []


def test_fremde_freigabe_laesst_sich_nicht_trennen(client):
    _konto(client)
    _verbinden(client)
    gid = client.get("/api/account/mcp-grants").json()["grants"][0]["id"]
    andere = TestClient(app)
    _konto(andere, email="zweite@example.org")
    assert andere.delete(f"/api/account/mcp-grants/{gid}").status_code == 404


def test_widerruf_durch_den_agenten(client):
    _konto(client)
    _, t = _verbinden(client)
    assert TestClient(app).post("/api/oauth/revoke", data={"token": t["refresh_token"]}).json() == {"ok": True}
    assert _rpc(t["access_token"]).status_code == 401
    # Unbekanntes Token: auch 200, ohne etwas zu verraten.
    assert TestClient(app).post("/api/oauth/revoke", data={"token": "rlort_nix"}).status_code == 200


def test_neu_verbinden_ersetzt_die_alte_freigabe(client):
    _konto(client)
    cid, alt = _verbinden(client)
    assert client.get("/api/oauth/authorize", params=_anfrage(cid)).json()["already_connected"]
    _tauschen(_code(client, cid), cid)
    assert len(client.get("/api/account/mcp-grants").json()["grants"]) == 1
    assert _rpc(alt["access_token"]).status_code == 401


def test_hoechstens_zehn_verbundene_agenten(client):
    _konto(client)
    for i in range(Store.MCP_GRANTS_MAX):
        cid = _registrieren(name=f"Agent {i}")
        _tauschen(_code(client, cid), cid)
    neu = _registrieren(name="Elfter")
    assert client.get("/api/oauth/authorize", params=_anfrage(neu)).json()["at_limit"]
    r = client.post("/api/oauth/authorize", json={**_anfrage(neu), "approve": True})
    assert r.status_code == 409


def test_persoenliche_schluessel_gehen_weiter(client):
    _konto(client)
    _verbinden(client)
    geheim = client.post("/api/account/mcp-tokens", json={"label": "Claude Code"}).json()["secret"]
    assert _rpc(geheim).status_code == 200


def test_sitzungs_cookie_oeffnet_den_server_auch_jetzt_nicht(client):
    _konto(client)
    _verbinden(client)
    assert client.post("/api/mcp", json={"jsonrpc": "2.0", "id": 1, "method": "ping"}).status_code == 401


# ---- Registrierung ----------------------------------------------------------

@pytest.mark.parametrize("uri, art", [
    ("https://chatgpt.com/connector/oauth/x", "web"),
    ("https://claude.ai/api/mcp/auth_callback", "web"),
    ("http://localhost:6274/oauth/callback", "local"),
    ("http://127.0.0.1:33418/callback", "local"),
    ("cursor://anysphere.cursor-mcp/oauth/callback", "app"),
    ("com.example.agent:/callback", "app"),
    ("http://agent.example.org/callback", None),       # http nur auf die eigene Maschine
    ("https://agent.example.org/cb#frag", None),
    ("https://nutzer@example.org/cb", None),
    ("javascript:alert(1)", None),
    ("data:text/html,hallo", None),
    ("file:///etc/passwd", None),
    ("https:///ohne-host", None),
    ("https://agent.example.org/c b", None),
])
def test_ruecksprungadressen(uri, art):
    assert mcp_oauth.redirect_art(uri) == art
    r = TestClient(app).post("/api/oauth/register", json={"redirect_uris": [uri]})
    assert r.status_code == (201 if art else 400), r.text


def test_ziel_auf_der_freigabe_seite():
    assert mcp_oauth.redirect_host("https://ChatGPT.com/connector/oauth/x") == "chatgpt.com"
    assert mcp_oauth.redirect_host("http://127.0.0.1:6274/oauth/callback") == "127.0.0.1:6274"
    assert mcp_oauth.redirect_host("cursor://anysphere.cursor-mcp/oauth/callback") == "cursor://"


def test_registrierung_verlangt_sinnvolles():
    c = TestClient(app)
    assert c.post("/api/oauth/register", json={"redirect_uris": []}).status_code == 400
    assert c.post("/api/oauth/register", json={"redirect_uris": [REDIRECT] * 6}).status_code == 400
    assert c.post("/api/oauth/register", json={"redirect_uris": [REDIRECT],
                                                "grant_types": ["client_credentials"]}).status_code == 400
    assert c.post("/api/oauth/register", json=[1, 2]).status_code == 400
    lang = c.post("/api/oauth/register", json={"redirect_uris": [REDIRECT],
                                                "client_name": "A\u0000" + "x" * 200}).json()
    assert len(lang["client_name"]) == 80 and "\u0000" not in lang["client_name"]


def test_registrierung_hat_eine_obergrenze(monkeypatch):
    monkeypatch.setattr(mcp_oauth, "REGISTRIERUNGEN_JE_STUNDE", 2)
    _registrieren()
    _registrieren()
    r = TestClient(app).post("/api/oauth/register", json={"redirect_uris": [REDIRECT]})
    assert r.status_code == 429


def test_unbenutzte_clients_werden_aufgeraeumt():
    cid = _registrieren()
    store = Store(RATSLOTSE_DB)
    store._conn.execute("UPDATE mcp_oauth_clients SET created = '2020-01-01T00:00:00+00:00'")
    store._conn.commit()
    store.purge_mcp_oauth()
    assert store.get_mcp_oauth_client(cid) is None
    store.close()


def test_token_endpunkt_bremst_nach_fehlversuchen(monkeypatch):
    monkeypatch.delenv("DISABLE_RATE_LIMIT", raising=False)
    monkeypatch.setattr(mcp_oauth, "_token_fehler", mcp_oauth.RateLimiter(3, 600))
    c = TestClient(app)
    for _ in range(3):
        assert c.post("/api/oauth/token", data={"grant_type": "authorization_code",
                                                 "code": "falsch"}).status_code == 400
    r = c.post("/api/oauth/token", data={"grant_type": "authorization_code", "code": "falsch"})
    assert r.status_code == 429


# ---- Client ID Metadata Document --------------------------------------------

CIMD = "https://chatgpt.com/.well-known/oauth-client.json"


def _steckbrief(monkeypatch, doc):
    aufrufe = []

    def abrufen(url):
        aufrufe.append(url)
        return json.dumps(doc).encode()
    monkeypatch.setattr(mcp_oauth, "cimd_abrufen", abrufen)
    return aufrufe


def test_cimd_client_ohne_registrierung(client, monkeypatch):
    aufrufe = _steckbrief(monkeypatch, {"client_id": CIMD, "client_name": "ChatGPT",
                                        "redirect_uris": [REDIRECT]})
    _konto(client)
    pruef = client.get("/api/oauth/authorize", params=_anfrage(CIMD)).json()
    assert pruef["status"] == "ready" and pruef["client_id_host"] == "chatgpt.com"
    r = _tauschen(_code(client, CIMD), CIMD)
    assert r.status_code == 200, r.text
    assert _rpc(r.json()["access_token"]).status_code == 200
    assert len(aufrufe) == 1  # zwischengespeichert, nicht je Anfrage geholt


def test_cimd_muss_zu_seiner_adresse_passen(client, monkeypatch):
    _steckbrief(monkeypatch, {"client_id": "https://anders.example.org/c.json",
                              "redirect_uris": [REDIRECT]})
    _konto(client)
    pruef = client.get("/api/oauth/authorize", params=_anfrage(CIMD)).json()
    assert pruef["status"] == "error" and pruef["cancel_url"] is None


def test_cimd_redirect_aus_dem_steckbrief(client, monkeypatch):
    _steckbrief(monkeypatch, {"client_id": CIMD, "redirect_uris": ["https://chatgpt.com/anders"]})
    _konto(client)
    assert client.get("/api/oauth/authorize", params=_anfrage(CIMD)).json()["status"] == "error"


@pytest.mark.parametrize("cid", [
    "http://chatgpt.com/client.json",
    "https://chatgpt.com/",
    "https://chatgpt.com",
    "https://chatgpt.com:8443/client.json",
    "https://nutzer@example.org/client.json",
    "https://chatgpt.com/c.json#x",
])
def test_cimd_adressen(cid):
    assert not mcp_oauth.cimd_adresse_ok(cid)


def test_cimd_holt_nichts_aus_dem_eigenen_netz():
    for host in ("127.0.0.1", "10.10.10.14", "100.118.52.13", "169.254.169.254", "::1", "localhost"):
        assert not mcp_oauth._oeffentlich(host), host


def _lokaler_cimd_server(handler_cls):
    server = ThreadingHTTPServer(("127.0.0.1", 0), handler_cls)
    t = threading.Thread(target=server.serve_forever, daemon=True)
    t.start()
    return server, t


def test_cimd_dns_frist_und_einmalige_aufloesung(monkeypatch):
    """Langsames DNS wird an CIMD_TIMEOUT_S abgebrochen; normale Abrufe lösen
    genau einmal auf und behalten Host-Kopf sowie TLS-SNI."""
    # 1) Trödelnder Nameserver darf den Abruf nicht über CIMD_TIMEOUT_S ziehen.
    freigeben = threading.Event()
    langsame_aufrufe: list[tuple[str, int]] = []

    def langsames_dns(host, port, *args, **kwargs):
        langsame_aufrufe.append((str(host), int(port)))
        freigeben.wait(timeout=2.0)
        return [(socket.AF_INET, socket.SOCK_STREAM, socket.IPPROTO_TCP, "", ("93.184.216.34", int(port)))]

    monkeypatch.setattr(mcp_oauth.socket, "getaddrinfo", langsames_dns)
    monkeypatch.setattr(mcp_oauth, "CIMD_TIMEOUT_S", 0.15)
    try:
        start = time.monotonic()
        ergebnis = _ECHTES_CIMD_ABRUFEN("https://slow-dns.example.org/client.json")
        dauer = time.monotonic() - start
        assert ergebnis == "Client-Steckbrief nicht abrufbar."
        assert dauer < 0.7
        assert langsame_aufrufe == [("slow-dns.example.org", 443)]
    finally:
        freigeben.set()

    # 2) Gemischte öffentliche + private Antwort wird nach einem Lookup abgewiesen.
    gemischt_aufrufe: list[str] = []

    def gemischtes_dns(host, port, *args, **kwargs):
        gemischt_aufrufe.append(str(host))
        return [
            (socket.AF_INET, socket.SOCK_STREAM, socket.IPPROTO_TCP, "", ("93.184.216.34", int(port))),
            (socket.AF_INET, socket.SOCK_STREAM, socket.IPPROTO_TCP, "", ("127.0.0.1", int(port))),
        ]

    monkeypatch.setattr(mcp_oauth.socket, "getaddrinfo", gemischtes_dns)
    monkeypatch.setattr(mcp_oauth, "CIMD_TIMEOUT_S", 2.0)
    assert _ECHTES_CIMD_ABRUFEN("https://rebinding.example.org/client.json") == (
        "Die Adresse des Client-Steckbriefs ist nicht öffentlich erreichbar."
    )
    assert gemischt_aufrufe == ["rebinding.example.org"]

    # 3) Normaler Abruf ruft getaddrinfo genau einmal auf und behält Host-Kopf & TLS-SNI.
    gueltig = json.dumps({"client_id": CIMD, "client_name": "ChatGPT",
                          "redirect_uris": [REDIRECT]}).encode()
    gesehene_hosts: list[str] = []

    class _HostHandler(BaseHTTPRequestHandler):
        def do_GET(self):
            gesehene_hosts.append(self.headers.get("Host", ""))
            self.send_response(200)
            self.send_header("Content-Type", "application/json")
            self.send_header("Content-Length", str(len(gueltig)))
            self.end_headers()
            self.wfile.write(gueltig)

        def log_message(self, format, *args):
            pass

    server, thread = _lokaler_cimd_server(_HostHandler)
    try:
        dns_aufrufe: list[tuple[str, int]] = []

        def einmal_dns(host, port, *args, **kwargs):
            dns_aufrufe.append((str(host), int(port)))
            return [(socket.AF_INET, socket.SOCK_STREAM, socket.IPPROTO_TCP, "", ("127.0.0.1", int(port)))]

        monkeypatch.setattr(mcp_oauth.socket, "getaddrinfo", einmal_dns)
        monkeypatch.setattr(mcp_oauth, "_ip_oeffentlich", lambda _ip: True)

        assert _ECHTES_CIMD_ABRUFEN(f"http://agent.example.org:{server.server_port}/client.json") == gueltig
        assert dns_aufrufe == [("agent.example.org", server.server_port)]
        assert gesehene_hosts == [f"agent.example.org:{server.server_port}"]

        # Auch bei https wird genau einmal aufgelöst und TLS-SNI bekommt den Hostnamen, nicht die IP.
        dns_aufrufe.clear()
        sni_hosts: list[str | None] = []

        def fake_start_tls(self, ssl_context, server_hostname=None, timeout=None):
            sni_hosts.append(server_hostname)
            self.close()
            raise httpcore.ConnectError("stop-after-sni-check")

        monkeypatch.setattr(mcp_oauth._FristStream, "start_tls", fake_start_tls)
        assert _ECHTES_CIMD_ABRUFEN(f"https://agent.example.org:{server.server_port}/client.json") == (
            "Client-Steckbrief nicht abrufbar."
        )
        assert dns_aufrufe == [("agent.example.org", server.server_port)]
        assert sni_hosts == ["agent.example.org"]
    finally:
        server.shutdown()
        server.server_close()
        thread.join(timeout=2)


def test_cimd_gesamtfrist_bricht_langsame_antwort_ab(monkeypatch):
    """Ein tröpfelnder Server darf keinen Arbeitsthread über CIMD_TIMEOUT_S halten."""
    stop = threading.Event()

    class _TroepfelHandler(BaseHTTPRequestHandler):
        def do_GET(self):
            self.send_response(200)
            self.send_header("Content-Type", "application/json")
            self.send_header("Content-Length", "200")
            self.end_headers()
            try:
                for _ in range(200):
                    if stop.is_set():
                        return
                    self.wfile.write(b" ")
                    self.wfile.flush()
                    stop.wait(0.05)
            except OSError:
                return

        def log_message(self, format, *args):
            pass

    server, thread = _lokaler_cimd_server(_TroepfelHandler)
    try:
        monkeypatch.setattr(mcp_oauth, "_ip_oeffentlich", lambda _ip: True)
        monkeypatch.setattr(mcp_oauth, "CIMD_TIMEOUT_S", 0.25)
        start = time.monotonic()
        ergebnis = _ECHTES_CIMD_ABRUFEN(f"http://127.0.0.1:{server.server_port}/client.json")
        dauer = time.monotonic() - start
        assert ergebnis == "Client-Steckbrief nicht abrufbar."
        # Ohne Gesamtfrist liefe 200 * 0.05s = 10s, weil jeder Read unter 0.25s bleibt.
        assert dauer < 1.5
    finally:
        stop.set()
        server.shutdown()
        server.server_close()
        thread.join(timeout=2)


def test_cimd_gzip_akzeptiert_aber_bombe_und_uebergroesse_abgewiesen(monkeypatch):
    """Gültiges gzip/deflate-JSON geht durch; zu große Rohdaten und Gzip-Bomben nicht."""
    gueltig = json.dumps({"client_id": CIMD, "client_name": "ChatGPT",
                          "redirect_uris": [REDIRECT]}).encode()
    bombe = gzip.compress(b"\x00" * 500_000)
    assert len(bombe) < mcp_oauth.CIMD_MAX_BYTES  # klein auf der Leitung, riesig entpackt

    # Gültiges gzip mit riesigem Kommentar-Header (> CIMD_MAX_BYTES roh, aber winzig entpackt):
    # beweist, dass auch die empfangenen Rohbytes gedeckelt sind.
    gz_normal = gzip.compress(gueltig)
    # RFC 1952: Flag 0x10 (FCOMMENT) setzen und Null-terminierten Kommentar nach dem 10-Byte-Header einfügen.
    gz_roh_zu_gross = (
        gz_normal[:3] + bytes([gz_normal[3] | 0x10]) + gz_normal[4:10]
        + (b"A" * (mcp_oauth.CIMD_MAX_BYTES + 500)) + b"\x00"
        + gz_normal[10:]
    )
    assert gzip.decompress(gz_roh_zu_gross) == gueltig

    roh_deflate_c = zlib.compressobj(wbits=-zlib.MAX_WBITS)
    roh_deflate = roh_deflate_c.compress(gueltig) + roh_deflate_c.flush()

    routen: dict[str, tuple[str | None, bytes]] = {
        "/gzip": ("gzip", gz_normal),
        "/deflate-zlib": ("deflate", zlib.compress(gueltig)),
        "/deflate-raw": ("deflate", roh_deflate),
        "/bombe": ("gzip", bombe),
        "/roh-zu-gross": (None, b"x" * (mcp_oauth.CIMD_MAX_BYTES + 1)),
        "/gzip-roh-zu-gross": ("gzip", gz_roh_zu_gross),
        "/unbekannt": ("br", gueltig),
    }

    class _KompHandler(BaseHTTPRequestHandler):
        def do_GET(self):
            kodierung, koerper = routen[self.path]
            self.send_response(200)
            self.send_header("Content-Type", "application/json")
            if kodierung:
                self.send_header("Content-Encoding", kodierung)
            # Chunked / ohne Content-Length erzwingt die Streaming-Prüfung.
            self.send_header("Transfer-Encoding", "chunked")
            self.end_headers()
            try:
                for i in range(0, len(koerper), 2048):
                    teil = koerper[i:i + 2048]
                    self.wfile.write(f"{len(teil):x}\r\n".encode() + teil + b"\r\n")
                self.wfile.write(b"0\r\n\r\n")
            except OSError:
                return

        def log_message(self, format, *args):
            pass

    server, thread = _lokaler_cimd_server(_KompHandler)
    try:
        monkeypatch.setattr(mcp_oauth, "_ip_oeffentlich", lambda _ip: True)
        basis = f"http://127.0.0.1:{server.server_port}"
        assert _ECHTES_CIMD_ABRUFEN(f"{basis}/gzip") == gueltig
        assert _ECHTES_CIMD_ABRUFEN(f"{basis}/deflate-zlib") == gueltig
        assert _ECHTES_CIMD_ABRUFEN(f"{basis}/deflate-raw") == gueltig
        assert _ECHTES_CIMD_ABRUFEN(f"{basis}/bombe") == "Client-Steckbrief ist zu groß."
        assert _ECHTES_CIMD_ABRUFEN(f"{basis}/roh-zu-gross") == "Client-Steckbrief ist zu groß."
        assert _ECHTES_CIMD_ABRUFEN(f"{basis}/gzip-roh-zu-gross") == "Client-Steckbrief ist zu groß."
        assert _ECHTES_CIMD_ABRUFEN(f"{basis}/unbekannt") == (
            "Client-Steckbrief nutzt eine nicht unterstützte Komprimierung."
        )
    finally:
        server.shutdown()
        server.server_close()
        thread.join(timeout=2)


def test_cimd_bremse_je_adresse_und_parallelitaet(monkeypatch):
    """CIMD-Abrufe sind je Netzadresse gebremst und serverweit in der Parallelität gedeckelt."""
    monkeypatch.delenv("DISABLE_RATE_LIMIT", raising=False)
    monkeypatch.setattr(mcp_oauth, "_cimd_abruf_bremse", mcp_oauth.RateLimiter(2, 600))
    aufrufe: list[str] = []

    def abrufen(url: str) -> bytes:
        aufrufe.append(url)
        return json.dumps({"client_id": url, "client_name": "Agent",
                           "redirect_uris": [REDIRECT]}).encode()

    monkeypatch.setattr(mcp_oauth, "cimd_abrufen", abrufen)
    c = TestClient(app)

    u1 = "https://agent1.example.org/client.json"
    u2 = "https://agent2.example.org/client.json"
    u3 = "https://agent3.example.org/client.json"

    assert c.get("/api/oauth/authorize", params=_anfrage(u1)).status_code == 200
    # Bereits im Cache: verbraucht die Abruf-Bremse nicht.
    assert c.get("/api/oauth/authorize", params=_anfrage(u1)).status_code == 200
    assert c.get("/api/oauth/authorize", params=_anfrage(u2)).status_code == 200
    assert len(aufrufe) == 2

    # Dritter ungekachter Abruf von derselben Adresse → 429 ohne Abruf.
    r429 = c.get("/api/oauth/authorize", params=_anfrage(u3))
    assert r429.status_code == 429
    assert len(aufrufe) == 2

    # Parallelitätsdeckel: ein laufender Abruf füllt den einzigen Slot.
    monkeypatch.setattr(mcp_oauth, "_cimd_abruf_bremse", mcp_oauth.RateLimiter(10, 600))
    monkeypatch.setattr(mcp_oauth, "_cimd_slots", threading.BoundedSemaphore(1))
    gestartet = threading.Event()
    weiter = threading.Event()

    def blockierend(url: str) -> bytes:
        aufrufe.append(url)
        gestartet.set()
        weiter.wait(timeout=5)
        return json.dumps({"client_id": url, "client_name": "Langsam",
                           "redirect_uris": [REDIRECT]}).encode()

    monkeypatch.setattr(mcp_oauth, "cimd_abrufen", blockierend)

    # u1 veraltet markieren, um den Stale-Cache-Fallback bei Volllast zu prüfen.
    store = Store(RATSLOTSE_DB)
    store._conn.execute("UPDATE mcp_oauth_clients SET fetched = '2020-01-01T00:00:00+00:00' "
                        "WHERE client_id = ?", (u1,))
    store._conn.commit()
    store.close()

    hintergrund_status: list[int] = []

    def lauf_langsam():
        r = TestClient(app).get("/api/oauth/authorize", params=_anfrage(u3))
        hintergrund_status.append(r.status_code)

    t = threading.Thread(target=lauf_langsam)
    t.start()
    try:
        assert gestartet.wait(timeout=2)
        # Ungekachter Client schlägt bei vollem Slot sofort mit 503 fehl.
        u4 = "https://agent4.example.org/client.json"
        assert c.get("/api/oauth/authorize", params=_anfrage(u4)).status_code == 503
        # Veralteter bekannter Client bekommt bei vollem Slot den Cache statt 503.
        alt = c.get("/api/oauth/authorize", params=_anfrage(u1))
        assert alt.status_code == 200 and alt.json()["status"] == "login"
    finally:
        weiter.set()
        t.join(timeout=2)

    assert hintergrund_status == [200]
    # Nach Abschluss ist der Slot wieder frei.
    assert c.get("/api/oauth/authorize",
                 params=_anfrage("https://agent5.example.org/client.json")).status_code == 200


def test_cimd_cache_hart_gedeckelt_und_aufgeraeumt_auch_bei_refresh(client, monkeypatch):
    """Ungenutzte CIMD-Zeilen laufen ab und bleiben auch bei Refresh-Schleifen hart gedeckelt."""
    monkeypatch.setattr(Store, "MCP_CIMD_CACHE_MAX", 3)

    def abrufen(url: str) -> bytes:
        return json.dumps({"client_id": url, "client_name": "Agent",
                           "redirect_uris": [REDIRECT]}).encode()

    monkeypatch.setattr(mcp_oauth, "cimd_abrufen", abrufen)
    _konto(client)

    # Ein freigegebener CIMD-Client darf weder verdrängt noch abgeräumt werden.
    verbunden = "https://verbunden.example.org/client.json"
    _tauschen(_code(client, verbunden), verbunden)

    # Fünf ungenutzte CIMD-Clients anonym abrufen → höchstens 3 ungenutzte bleiben.
    anon = TestClient(app)
    for i in range(5):
        cid = f"https://unbekannt-{i}.example.org/client.json"
        assert anon.get("/api/oauth/authorize", params=_anfrage(cid)).status_code == 200

    store = Store(RATSLOTSE_DB)
    try:
        ungenutzt = [
            r[0] for r in store._conn.execute(
                "SELECT client_id FROM mcp_oauth_clients WHERE kind = 'cimd' "
                "AND client_id NOT IN (SELECT client_id FROM mcp_oauth_grants)"
            )
        ]
        assert len(ungenutzt) == 3
        assert store.get_mcp_oauth_client(verbunden) is not None

        # Refresh-Angriff: bestehende Zeilen altern lassen, auffrischen und neue anlegen —
        # die Gesamtzahl der ungenutzten CIMD-Zeilen darf trotzdem nie über 3 steigen.
        store._conn.execute("UPDATE mcp_oauth_clients SET fetched = '2020-01-01T00:00:00+00:00'")
        store._conn.commit()
    finally:
        store.close()

    for cid in ungenutzt:
        assert anon.get("/api/oauth/authorize", params=_anfrage(cid)).status_code == 200
    for i in range(5, 9):
        cid = f"https://unbekannt-{i}.example.org/client.json"
        assert anon.get("/api/oauth/authorize", params=_anfrage(cid)).status_code == 200

    store = Store(RATSLOTSE_DB)
    try:
        anzahl = store._conn.execute(
            "SELECT COUNT(*) FROM mcp_oauth_clients WHERE kind = 'cimd' "
            "AND client_id NOT IN (SELECT client_id FROM mcp_oauth_grants)"
        ).fetchone()[0]
        assert anzahl == 3
        assert store.get_mcp_oauth_client(verbunden) is not None

        # Nach Ablauf von CIMD_TTL räumt purge_mcp_oauth alle ungenutzten CIMD-Zeilen ab,
        # lässt den freigegebenen Client aber stehen.
        store._conn.execute("UPDATE mcp_oauth_clients SET fetched = '2020-01-01T00:00:00+00:00'")
        store._conn.commit()
        store.purge_mcp_oauth()
        rest = [r[0] for r in store._conn.execute(
            "SELECT client_id FROM mcp_oauth_clients WHERE kind = 'cimd'"
        )]
        assert rest == [verbunden]
    finally:
        store.close()


# ---- Konto löschen ----------------------------------------------------------

def test_freigaben_gehen_mit_dem_konto():
    namen = {t for t, _ in USER_OWNED_TABLES}
    assert {"mcp_oauth_grants", "mcp_oauth_codes", "mcp_oauth_retired"} <= namen
