"""Switching mails off without signing in (``kern/unsubscribe.py``).

What has to hold is the boundary: the link from a mail switches mails off and
nothing else — it is no session, a forged one does nothing, and after "all
mails" none goes out any more, not even the kinds that ignore a switched-off
delivery channel.
"""
from __future__ import annotations

import base64
import json
import os
import sys
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "web" / "backend"))

from fastapi.testclient import TestClient  # noqa: E402
from app import security  # noqa: E402
from app.config import get_settings  # noqa: E402
from app.main import app  # noqa: E402
from kern import delivery, notify, unsubscribe, zugangslink  # noqa: E402
from kern.store import Store  # noqa: E402

RATSLOTSE_DB = os.environ["RATSLOTSE_DB"]
URL = "/api/mail/unsubscribe"


@pytest.fixture
def client(monkeypatch):
    monkeypatch.setenv("WEB_JWT_SECRET", get_settings().web_jwt_secret)
    monkeypatch.setenv("DISABLE_RATE_LIMIT", "1")
    for suffix in ("", "-wal", "-shm"):
        Path(RATSLOTSE_DB + suffix).unlink(missing_ok=True)
    return TestClient(app)


@pytest.fixture
def store(client):
    store = Store(RATSLOTSE_DB)
    yield store
    store.close()


@pytest.fixture
def account(client, store) -> int:
    r = client.post("/api/auth/register", json={
        "display_name": "Leserin", "email": "leserin@example.org", "password": "password123"})
    assert r.status_code == 201, r.text
    client.cookies.clear()
    uid = store.get_web_user_by_email("leserin@example.org")["id"]
    store.set_delivery_channel(uid, "email")
    return uid


def _waiting(store, uid: int) -> list[str]:
    return [r[0] for r in store._conn.execute(
        "SELECT kind FROM notification_queue WHERE owner_id = ? AND sent_at IS NULL", (uid,))]


def test_the_link_is_never_a_session_and_no_other_link_unsubscribes(client, account):
    tok = unsubscribe.token(account, notify.N2_THEMA)
    assert security.decode_unsubscribe_token(tok) == (account, notify.N2_THEMA)
    assert security.decode_access_token(tok) is None and security.decode_magic_token(tok) is None
    assert client.get("/api/auth/me", headers={"Authorization": f"Bearer {tok}"}).status_code == 401
    for other in (zugangslink.token(account, 0), security.create_access_token(account, 0)):
        assert security.decode_unsubscribe_token(other) is None


def test_a_forged_link_changes_nothing(client, store, account):
    head, _, signature = unsubscribe.token(account + 1, notify.N2_THEMA).split(".")
    body = base64.urlsafe_b64encode(json.dumps(
        {"sub": str(account), "art": notify.N2_THEMA, "zweck": unsubscribe.PURPOSE}).encode()).decode()
    forged = f"{head}.{body.rstrip('=')}.{signature}"
    assert client.post(f"{URL}/preview", json={"token": forged}).json()["valid"] is False
    assert client.post(URL, json={"token": forged, "scope": "all"}).status_code == 404
    assert client.post(f"{URL}/one-click?t={forged}").status_code == 404
    assert store.get_delivery_channel(account) == "email"


def test_opening_the_link_switches_nothing_off(client, store, account):
    tok = unsubscribe.token(account, notify.N2_THEMA)
    assert client.post(f"{URL}/preview", json={"token": tok}).json()["valid"] is True
    r = client.get(f"{URL}/one-click?t={tok}", follow_redirects=False)
    assert r.status_code == 303 and r.headers["location"].endswith(f"{unsubscribe.PAGE}#{tok}")
    assert store.get_delivery_channel(account) == "email" and not store.get_notify_prefs(account)


def test_one_kind_goes_and_the_rest_stays(client, store, account):
    for kind in (notify.N2_THEMA, notify.N3_ERGEBNIS):
        notify.einreihen(store, account, kind, "T", "<p>x</p>", "/dashboard")
    tok = unsubscribe.token(account, notify.N3_ERGEBNIS)
    assert client.post(URL, json={"token": tok, "scope": "kind"}).json() == {"ok": True}
    assert not notify.gewuenscht(store, account, notify.N3_ERGEBNIS)
    assert notify.gewuenscht(store, account, notify.N2_THEMA)
    assert _waiting(store, account) == [notify.N2_THEMA], "was wartet, ginge sonst trotzdem raus"


@pytest.mark.parametrize("path", ["page", "one-click"])
@pytest.mark.parametrize("channel, after", [("email", "off"), ("both", "push")])
def test_all_mails_means_all(client, store, account, path, channel, after):
    store.set_delivery_channel(account, channel)
    notify.einreihen(store, account, notify.N2_THEMA, "T", "<p>x</p>", "/dashboard")
    tok = unsubscribe.token(account, notify.N2_THEMA)
    r = client.post(URL, json={"token": tok, "scope": "all"}) if path == "page" \
        else client.post(f"{URL}/one-click?t={tok}", data={"List-Unsubscribe": "One-Click"})
    assert r.status_code == 200
    assert store.get_delivery_channel(account) == after
    assert not any(notify.gewuenscht(store, account, k) for k in notify.IMMER_PER_MAIL)
    assert _waiting(store, account) == ([] if after == "off" else [notify.N2_THEMA])


def test_declining_the_release_news_does_not_silence_the_council(client, store, account):
    tok = unsubscribe.token(account, notify.N7_NEWS)
    assert client.post(f"{URL}/one-click?t={tok}").status_code == 200
    assert store.get_delivery_channel(account) == "email"
    assert not notify.gewuenscht(store, account, notify.N7_NEWS)


def test_every_notification_mail_carries_the_way_out(store, account, monkeypatch):
    sent: list[tuple[str, dict | None]] = []
    monkeypatch.setattr(delivery, "email_ready", lambda: True)
    monkeypatch.setattr(delivery, "send_email",
                        lambda to, subject, html, text=None, headers=None: sent.append((html, headers)))
    owner = store.get_owner_delivery(account)
    for kind in (*notify.NOTIFY_DEFAULTS, unsubscribe.BUNDLE):
        sent.clear()
        assert delivery.deliver_message(owner, "<p>x</p>", "T", anlass=kind, store=store) == ["email"]
        html, headers = sent[0]
        tok = unsubscribe.token(account, kind)
        assert f"{unsubscribe.PAGE}#{tok}'" in html, kind
        assert headers and tok in headers["List-Unsubscribe"], kind
