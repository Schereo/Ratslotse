"""Sicherheitskorrekturen F8/F33, F14, F21 und F27:
Bestätigungscodes, Adresswechsel, Apple-Anzeigenamen und Namensfilter.
"""
from __future__ import annotations

import hashlib
import os
import re
import sqlite3
import sys
import threading
from datetime import datetime, timedelta
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import patch

import pytest

_BACKEND = Path(__file__).resolve().parents[1] / "web" / "backend"
sys.path.insert(0, str(_BACKEND))

from fastapi.testclient import TestClient  # noqa: E402

from app import ratelimit  # noqa: E402
from app.main import app  # noqa: E402
from app.routers import auth as auth_mod  # noqa: E402
from app.routers import auth_apple as apple_mod  # noqa: E402
from app.schemas import name_zulaessig  # noqa: E402
from kern.store import Store  # noqa: E402

RATSLOTSE_DB = os.environ["RATSLOTSE_DB"]
COUNCIL_DB = os.environ["COUNCIL_DB"]
PASSWORT = "password123"


@pytest.fixture(autouse=True)
def fresh_dbs():
    for base in (RATSLOTSE_DB, COUNCIL_DB):
        for suffix in ("", "-wal", "-shm"):
            Path(base + suffix).unlink(missing_ok=True)
    for limiter in (
        ratelimit.register_limiter,
        ratelimit.verify_code_limiter,
        ratelimit.verify_code_ip_limiter,
        ratelimit.verify_code_target_limiter,
        ratelimit.change_email_limiter,
        ratelimit.change_email_ip_limiter,
        ratelimit.email_code_issue_target_limiter,
        ratelimit.change_email_notice_limiter,
        ratelimit.verify_email_limiter,
    ):
        limiter._calls.clear()
    yield
    for limiter in (
        ratelimit.register_limiter,
        ratelimit.verify_code_limiter,
        ratelimit.verify_code_ip_limiter,
        ratelimit.verify_code_target_limiter,
        ratelimit.change_email_limiter,
        ratelimit.change_email_ip_limiter,
        ratelimit.email_code_issue_target_limiter,
        ratelimit.change_email_notice_limiter,
        ratelimit.verify_email_limiter,
    ):
        limiter._calls.clear()


def _fake_settings():
    return SimpleNamespace(
        resend_api_key="x",
        app_base_url="https://ratslotse.example",
        email_from="Ratslotse <noreply@example.org>",
        feedback_email="",
        web_admin_email="",
        cookie_secure=False,
        access_token_expire_minutes=60,
        app_access_token_expire_minutes=60,
        ratslotse_db=str(RATSLOTSE_DB),
        apple_bundle_id="de.ratslotse.app",
        apple_service_id="",
    )


def _mit_mailversand(postfach: list[tuple[str, str, str]]):
    def fake_send(to, subject, html, **kw):
        postfach.append((to, html, kw.get("text", "")))
        return "id"

    einstellungen = _fake_settings()
    return (
        patch("app.routers.auth.send_email", side_effect=fake_send),
        patch("app.routers.auth.get_settings", return_value=einstellungen),
        patch("app.routers.account.get_settings", return_value=einstellungen),
    )


def _konto(email: str, name: str = "Testkonto", *, mail: bool = False,
           postfach: list | None = None) -> TestClient:
    c = TestClient(app)
    if mail:
        p = postfach if postfach is not None else []
        v, s1, s2 = _mit_mailversand(p)
        with v, s1, s2:
            r = c.post("/api/auth/register",
                       json={"display_name": name, "email": email, "password": PASSWORT})
    else:
        r = c.post("/api/auth/register",
                   json={"display_name": name, "email": email, "password": PASSWORT})
    assert r.status_code == 201, r.text
    return c


# --- F8 + F33: Bestätigungscodes gegen paralleles Raten härten ---------------

def test_f8_unbestaetigtes_konto_bekommt_bei_adresswechsel_keinen_code():
    """Ein unbestätigtes Konto darf Tippfehler per Link korrigieren, erhält
    aber keinen 6-stelligen Code und kann verify-code nicht dafür nutzen."""
    postfach: list[tuple[str, str, str]] = []
    c = _konto("tippfehler@example.org", mail=True, postfach=postfach)
    postfach.clear()

    v, s1, s2 = _mit_mailversand(postfach)
    with v, s1, s2:
        r = c.post("/api/account/change-email",
                   json={"new_email": "ziel@example.org", "current_password": PASSWORT})
    assert r.status_code == 200, r.text
    assert r.json()["pending_email"] == "ziel@example.org"

    # Mail an Zieladresse trägt den Link, aber keinen Code.
    mails_an_ziel = [(h, t) for to, h, t in postfach if to == "ziel@example.org"]
    assert len(mails_an_ziel) == 1
    html_ziel, text_ziel = mails_an_ziel[0]
    assert "token=" in text_ziel
    assert "Code" not in html_ziel and "Code" not in text_ziel

    # Auch in der Datenbank gibt es keinen Code-Hash.
    with sqlite3.connect(RATSLOTSE_DB) as conn:
        hashes = conn.execute(
            "SELECT code_hash FROM email_verification_tokens WHERE new_email = ?",
            ("ziel@example.org",),
        ).fetchall()
    assert hashes == [(None,)]

    # verify-code wird abgewiesen.
    r_code = c.post("/api/auth/verify-code", json={"code": "123456"})
    assert r_code.status_code == 400

    # Auch resend-verification erzeugt für unbestätigte Adresswechsel keinen Code.
    postfach.clear()
    v, s1, s2 = _mit_mailversand(postfach)
    with v, s1, s2:
        assert c.post("/api/auth/resend-verification").status_code == 200
    with sqlite3.connect(RATSLOTSE_DB) as conn:
        hashes = conn.execute(
            "SELECT code_hash FROM email_verification_tokens WHERE new_email = ?",
            ("ziel@example.org",),
        ).fetchall()
    assert hashes == [(None,)]


def test_f8_zweites_konto_bekommt_keinen_echten_wechsel_auf_belegtes_ziel():
    """Maximal ein echter offener Adresswechsel pro Zieladresse über alle
    Konten hinweg — ohne Existenz-Leak (200 statt 409)."""
    postfach: list[tuple[str, str, str]] = []
    c1 = _konto("konto1@example.org")
    c2 = _konto("konto2@example.org")

    v, s1, s2 = _mit_mailversand(postfach)
    with v, s1, s2:
        r1 = c1.post("/api/account/change-email",
                     json={"new_email": "ziel@example.org", "current_password": PASSWORT})
    assert r1.status_code == 200
    mails_1 = [t for to, _, t in postfach if to == "ziel@example.org"]
    assert len(mails_1) == 1
    code_match = re.search(r"Code[^0-9]*(\d{6})", mails_1[0])
    assert code_match is not None
    echter_code = code_match.group(1)
    postfach.clear()

    # Konto 2 versucht parallel denselben Ziel-Wechsel: 200 (kein Leak),
    # aber KEINE Mail an ziel@example.org und KEIN einlösbarer Code.
    v, s1, s2 = _mit_mailversand(postfach)
    with v, s1, s2:
        r2 = c2.post("/api/account/change-email",
                     json={"new_email": "ziel@example.org", "current_password": PASSWORT})
    assert r2.status_code == 200
    assert r2.json()["pending_email"] == "ziel@example.org"
    assert [to for to, _, _ in postfach if to == "ziel@example.org"] == []
    assert c2.post("/api/auth/verify-code", json={"code": echter_code}).status_code == 400

    # Der Schein-Wechsel von Konto 2 blockiert Konto 1 nicht.
    r_ok = c1.post("/api/auth/verify-code", json={"code": echter_code})
    assert r_ok.status_code == 200
    assert r_ok.json()["email"] == "ziel@example.org"


def test_f8_verify_code_begrenzt_fehlversuche_pro_zieladresse_ueber_konten(monkeypatch):
    """Mehrere Konten (selbst über verschiedene IPs) laufen beim Raten auf
    dieselbe Zieladresse gegen das gemeinsame Zieladressen-Limit."""
    c1 = _konto("a1@example.org")
    c2 = _konto("a2@example.org")
    monkeypatch.delenv("DISABLE_RATE_LIMIT", raising=False)
    monkeypatch.setattr(ratelimit.verify_code_ip_limiter, "max_calls", 10_000)
    monkeypatch.setattr(ratelimit.verify_code_limiter, "max_calls", 10_000)
    monkeypatch.setattr(auth_mod, "verify_code_target_limiter",
                        ratelimit.RateLimiter(max_calls=6, window_seconds=3600))
    postfach: list[tuple[str, str, str]] = []
    v, s1, s2 = _mit_mailversand(postfach)
    with v, s1, s2:
        assert c1.post("/api/account/change-email",
                       json={"new_email": "opfer@example.org", "current_password": PASSWORT}).status_code == 200
        assert c2.post("/api/account/change-email",
                       json={"new_email": "opfer@example.org", "current_password": PASSWORT}).status_code == 200

    # 4 Fehlversuche über Konto 1, 2 Fehlversuche über Konto 2 -> 6 erreicht.
    for i in range(4):
        assert c1.post("/api/auth/verify-code", json={"code": f"00000{i}"}).status_code == 400
    for i in range(2):
        assert c2.post("/api/auth/verify-code", json={"code": f"10000{i}"}).status_code == 400
    # 7. Versuch gegen dieselbe Zieladresse wird sofort mit 429 abgewiesen.
    assert c2.post("/api/auth/verify-code", json={"code": "999999"}).status_code == 429


def test_f8_verify_code_und_change_email_sind_pro_ip_und_zieladresse_gebremst(monkeypatch):
    """Per-IP-Limit auf verify-code und per-Zieladresse-Limit auf Code-Ausgabe."""
    konten = [_konto(f"u{i}@example.org") for i in range(4)]
    monkeypatch.delenv("DISABLE_RATE_LIMIT", raising=False)
    monkeypatch.setattr(auth_mod, "verify_code_ip_limiter",
                        ratelimit.RateLimiter(max_calls=3, window_seconds=900))
    monkeypatch.setattr(ratelimit.email_code_issue_target_limiter, "max_calls", 3)

    # 1. Per-Zieladresse-Ausgabelimit über verschiedene Konten hinweg:
    postfach: list[tuple[str, str, str]] = []
    v, s1, s2 = _mit_mailversand(postfach)
    with v, s1, s2:
        codes = [
            c.post("/api/account/change-email",
                   json={"new_email": "selbes-ziel@example.org", "current_password": PASSWORT}).status_code
            for c in konten
        ]
    assert codes == [200, 200, 200, 429]

    # 2. Per-IP-Limit auf verify-code über verschiedene Konten hinweg:
    verify_statuses = [
        konten[i].post("/api/auth/verify-code", json={"code": "111111"}).status_code
        for i in range(4)
    ]
    assert verify_statuses[-1] == 429


def test_f8_f33_consume_email_code_zaehlt_atomar_unter_parallelitaet():
    """Parallele Aufrufe auf consume_email_code dürfen die 5-Versuche-Grenze
    nie überschreiten."""
    store = Store(RATSLOTSE_DB)
    try:
        uid = store.create_web_user("race@example.org", "h", "user", "pending", email_verified=False)
        exp = (datetime.utcnow() + timedelta(hours=1)).isoformat(timespec="seconds")
        richtig_hash = auth_mod._code_hash(uid, "987654")
        store.create_email_verification(uid, hashlib.sha256(b"tok").hexdigest(), exp,
                                        code_hash=richtig_hash)
    finally:
        store.close()

    now = datetime.utcnow().isoformat(timespec="seconds")
    barriere = threading.Barrier(12)
    ergebnisse: list[str | dict] = []
    lock = threading.Lock()

    def arbeiter(idx: int) -> None:
        s = Store(RATSLOTSE_DB)
        try:
            barriere.wait()
            res = s.consume_email_code(uid, auth_mod._code_hash(uid, f"{idx:06d}"), now, 5)
            with lock:
                ergebnisse.append(res)
        finally:
            s.close()

    threads = [threading.Thread(target=arbeiter, args=(i,)) for i in range(12)]
    for t in threads:
        t.start()
    for t in threads:
        t.join()

    # Genau 4x "falsch", der Rest "gesperrt" — niemals mehr als 5 Versuche.
    assert ergebnisse.count("falsch") == 4, ergebnisse
    assert ergebnisse.count("gesperrt") == 8, ergebnisse
    with sqlite3.connect(RATSLOTSE_DB) as conn:
        versuche = conn.execute(
            "SELECT code_attempts, used FROM email_verification_tokens WHERE user_id = ?",
            (uid,),
        ).fetchone()
    assert versuche == (5, 0)

    # Danach hilft auch der richtige Code nicht mehr.
    s2 = Store(RATSLOTSE_DB)
    try:
        assert s2.consume_email_code(uid, richtig_hash, now, 5) == "gesperrt"
    finally:
        s2.close()


# --- F14: Adresswechsel verrät keine registrierten Adressen -----------------

def test_f14_adresswechsel_auf_bestehende_adresse_verraet_nichts(monkeypatch):
    """Gleicher 200-Status und gleiches UserOut wie bei freier Adresse; keine
    Bestätigungsmail mit Link/Code, kein Übernehmen, Hinweis höchstens 1x/h."""
    _konto("opfer@example.org", name="Opfer")
    angreifer = _konto("angreifer@example.org", name="Angreifer")
    monkeypatch.delenv("DISABLE_RATE_LIMIT", raising=False)
    monkeypatch.setattr(ratelimit.change_email_limiter, "max_calls", 100)
    monkeypatch.setattr(ratelimit.change_email_ip_limiter, "max_calls", 100)
    monkeypatch.setattr(ratelimit.email_code_issue_target_limiter, "max_calls", 100)
    monkeypatch.setattr(ratelimit.verify_email_limiter, "max_calls", 100)

    postfach: list[tuple[str, str, str]] = []
    v, s1, s2 = _mit_mailversand(postfach)
    with v, s1, s2:
        r_vergeben = angreifer.post(
            "/api/account/change-email",
            json={"new_email": "opfer@example.org", "current_password": PASSWORT},
        )
        assert r_vergeben.status_code == 200, r_vergeben.text
        assert r_vergeben.json()["email"] == "angreifer@example.org"
        assert r_vergeben.json()["pending_email"] == "opfer@example.org"
        assert angreifer.get("/api/auth/me").json()["pending_email"] == "opfer@example.org"

        # Kein Bestätigungslink/-code an das Opfer, sondern nur ein Hinweis.
        opfer_mails = [(h, t) for to, h, t in postfach if to == "opfer@example.org"]
        assert len(opfer_mails) == 1
        assert "token=" not in opfer_mails[0][1]
        assert "Angreifer" not in opfer_mails[0][0]

        # Ein zweiter Versuch innerhalb einer Stunde schickt keinen zweiten Hinweis.
        assert angreifer.post(
            "/api/account/change-email",
            json={"new_email": "opfer@example.org", "current_password": PASSWORT},
        ).status_code == 200
        assert len([to for to, _, _ in postfach if to == "opfer@example.org"]) == 1

        # verify-code verrät die Existenz ebenfalls nicht ("Der Code stimmt nicht.").
        r_vc = angreifer.post("/api/auth/verify-code", json={"code": "123456"})
        assert r_vc.status_code == 400
        assert "stimmt nicht" in r_vc.json()["detail"]

        # resend-verification schickt keine Bestätigungsmail an das Opfer.
        postfach.clear()
        assert angreifer.post("/api/auth/resend-verification").status_code == 200
        assert [to for to, _, _ in postfach if to == "opfer@example.org"] == []

    # Das Opfer-Konto bleibt völlig unverändert.
    store = Store(RATSLOTSE_DB)
    try:
        assert store.get_web_user_by_email("opfer@example.org")["display_name"] == "Opfer"
        assert store.get_web_user_by_email("angreifer@example.org") is not None
    finally:
        store.close()


# --- F21: Apple-Anzeigename durchläuft name_zulaessig -----------------------

def test_f21_apple_login_verwirft_unzulaessige_anzeigenamen(monkeypatch):
    """Unsignierte given_name/family_name aus POST /api/auth/apple werden vor
    dem Speichern mit name_zulaessig geprüft."""
    _konto("admin@example.org")
    claims = {"sub": "apple-f21-1", "email": "apple1@example.org"}
    monkeypatch.setattr(apple_mod, "verify_apple_identity_token", lambda _tok: claims)

    # 1. Neues Konto mit Phishing-URL/Domain -> Name wird verworfen (None).
    c1 = TestClient(app)
    r1 = c1.post("/api/auth/apple", json={
        "identity_token": "x" * 30,
        "given_name": "Konto gesperrt",
        "family_name": "evil.shop",
    })
    assert r1.status_code == 200, r1.text
    assert r1.json()["display_name"] is None

    # 2. Nachtrag auf dasselbe namenlose Konto mit Telefonnummer -> weiter None.
    r2 = c1.post("/api/auth/apple", json={
        "identity_token": "x" * 30,
        "given_name": "Support",
        "family_name": "0441 555 0199",
    })
    assert r2.status_code == 200
    assert r2.json()["display_name"] is None

    # 3. Gültiger Name wird übernommen.
    r3 = c1.post("/api/auth/apple", json={
        "identity_token": "x" * 30,
        "given_name": "Dr. Änne",
        "family_name": "Weiß-O'Connor",
    })
    assert r3.status_code == 200
    assert r3.json()["display_name"] == "Dr. Änne Weiß-O'Connor"


# --- F27: Reset-Mail an unbestätigte Adressen & strenger Namensfilter -------

def test_f27_passwort_reset_gruesst_unbestaetigte_adresse_nicht_mit_namen():
    """Unbestätigte Konten bekommen bei Passwort-Reset keinen Namensgruß,
    bestätigte Konten weiterhin schon."""
    postfach: list[tuple[str, str, str]] = []
    _konto("unbestaetigt@example.org", name="Fremder Name", mail=True, postfach=postfach)
    _konto("bestaetigt@example.org", name="Echte Person", mail=False)
    postfach.clear()

    v, s1, s2 = _mit_mailversand(postfach)
    with v, s1, s2:
        assert TestClient(app).post("/api/auth/forgot-password",
                                    json={"email": "unbestaetigt@example.org"}).status_code == 200
        assert TestClient(app).post("/api/auth/forgot-password",
                                    json={"email": "bestaetigt@example.org"}).status_code == 200

    html_unbest = [h for to, h, _ in postfach if to == "unbestaetigt@example.org"][-1]
    html_best = [h for to, h, _ in postfach if to == "bestaetigt@example.org"][-1]
    assert "Fremder Name" not in html_unbest
    assert "Echte Person" in html_best


@pytest.mark.parametrize("name", [
    "evil.shop",
    "evil.dev",
    "a.ch",
    "Anna test.xn--p1ai",
    "Support 0441 555 0199",
    "Ruf an +49 441 123456",
    "Tel 555-0199",
    "Anna\nKonto gesperrt",
    "Konto gesperrt: bitte klicken",
    "evil\uff0edev",
])
def test_f27_name_zulaessig_weist_domains_telefonnummern_und_steuerzeichen_ab(name):
    assert not name_zulaessig(name)


@pytest.mark.parametrize("name", [
    "Dr. Max Müller",
    "Prof. Dr. Anna-Lena O'Connor",
    "Dr. Müller-Lüdenscheid",
    "O'Connor",
    "Änne Weiß",
    "M. Mustermann",
    "Jörg M.",
    "St. Martin",
    "J.R. Ewing",
])
def test_f27_name_zulaessig_erlaubt_echte_namen(name):
    assert name_zulaessig(name)
