"""Following a topic with nothing but an email address (``routers/follow.py``).

What has to hold: nobody is signed up by somebody else typing an address, the
form cannot send free text to strangers, the link signs nobody in, and an
address leaves with its last mail — unless the account is locked.
"""
from __future__ import annotations

import os
import sys
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "web" / "backend"))

from fastapi.testclient import TestClient  # noqa: E402
from app import security  # noqa: E402
from app.config import get_settings  # noqa: E402
from app.main import app  # noqa: E402
from app.routers import follow  # noqa: E402
from council.follow_topic import topic_of  # noqa: E402
from kern import notify, unsubscribe  # noqa: E402
from kern.store import Store  # noqa: E402

RATSLOTSE_DB = os.environ["RATSLOTSE_DB"]
READER = "leserin@example.org"
TOPIC = "Cäcilienbrücke"


@pytest.fixture
def sent(monkeypatch) -> list[tuple[str, str]]:
    """Requested confirmation mails as ``(address, token)``; nothing goes out,
    and the model stays out of it."""
    mails: list[tuple[str, str]] = []
    monkeypatch.setattr(follow, "_send_confirmation", lambda email, _name, token: mails.append((email, token)))
    monkeypatch.setattr(follow, "describe_and_match", lambda *_: None)
    monkeypatch.setattr(follow, "_names_on_page", lambda _council, _body: [TOPIC])
    return mails


@pytest.fixture
def client(monkeypatch, sent):
    monkeypatch.setenv("WEB_JWT_SECRET", get_settings().web_jwt_secret)
    monkeypatch.setenv("DISABLE_RATE_LIMIT", "1")
    monkeypatch.setenv("FEATURE_FLAGS", "folgen-per-mail")
    for suffix in ("", "-wal", "-shm"):
        Path(RATSLOTSE_DB + suffix).unlink(missing_ok=True)
    return TestClient(app)


@pytest.fixture
def store(client):
    store = Store(RATSLOTSE_DB)
    yield store
    store.close()


def _ask(client, email: str = READER, name: str = TOPIC) -> int:
    return client.post("/api/follow", json={"email": email, "name": name, "decision_id": 1}).status_code


def _click(client, token: str) -> int:
    return client.post("/api/follow/confirm", json={"token": token}).status_code


def test_nothing_exists_before_the_click_and_nobody_is_signed_in(client, store, sent):
    assert _ask(client) == 200
    [(to, token)] = sent
    assert to == READER
    assert client.post("/api/follow/preview", json={"token": token}).json()["name"] == TOPIC
    assert store.get_web_user_by_email(READER) is None

    r = client.post("/api/follow/confirm", json={"token": token})
    assert r.status_code == 200 and not r.cookies
    assert client.get("/api/auth/me", headers={"Authorization": f"Bearer {token}"}).status_code == 401
    assert security.decode_magic_token(token) is None
    user = store.get_web_user_by_email(READER)
    assert [t.name for t in store.get_topics(user["id"])] == [TOPIC]
    assert not store.has_sign_in(user["id"])
    wanted = {k for k in notify.NOTIFY_DEFAULTS if notify.gewuenscht(store, user["id"], k)}
    assert {notify.N2_THEMA, notify.N3_ERGEBNIS} <= wanted
    assert not wanted & {notify.N6_WOCHE, notify.N7_NEWS, notify.N8_NOTIZ_EINLADUNG}


def test_the_form_sends_no_text_of_its_own_to_strangers(client, sent):
    assert _ask(client, name="Dein Konto ist gesperrt, ruf an") == 404
    assert not sent


def test_a_decision_offers_its_place_and_never_a_kind_of_paper():
    """What is offered here decides whose mails a stranger gets from then on:
    "Bebauungsplan" would be every development plan in the city."""
    plan = {"title": "Bebauungsplan N-777 E (Fliegerhorst/Alexanderstraße) - Aufstellungsbeschluss"}
    names = ["Bebauungsplan", "Bebauungsplan N-777 E", "Alexanderstraße", "Fliegerhorst", "Beirat für Inklusion"]
    assert topic_of(plan, [{"name": n, "kind": "ort"} for n in names]) == "Fliegerhorst"
    assert topic_of({"title": "Jahresabschluss 2025"}, [{"name": "Jahresabschluss", "kind": "projekt"}]) is None


def test_the_bell_offers_what_the_title_is_about_never_who_asked():
    """The first tap follows without asking. Until 12/2026 it took the name
    that stood first as a string: "NABU" from a motion on patio heaters."""
    def offer(title: str, **entities: str) -> str | None:
        return topic_of({"title": title, "summary": "Der NABU stellt den Antrag vor."},
                        [{"name": n.replace("_", " "), "kind": k} for n, k in entities.items()], title_only=True)

    assert offer("Verbot von Heizpilzen in der Außengastronomie - NABU, 22.09.2020", NABU="organisation") is None
    assert offer("Klimaanpassung 2018 Bäume Mikroklima (BUND, 26.08.2018)", BUND="organisation") is None
    assert offer("Erinnerungszeichen zur Geschichte des Stadthafens", Hafen="place") is None
    assert offer("Änderung 84 des Flächennutzungsplanes 1996 (nördlich Eßkamp/östlich Südbäke)",
                 Flächennutzungsplan="project", Eßkamp="place") == "Eßkamp"
    assert offer("Sachstand IGS Flötenteich (CDU-Fraktion vom 28.02.2017)", IGS_Flötenteich="organisation") \
        == "IGS Flötenteich"


def test_a_forged_link_follows_nothing(client, store, sent):
    _ask(client)
    head, _, signature = sent[0][1].split(".")
    body = security.create_follow_token("andere@example.org", TOPIC, 1, None).split(".")[1]
    assert _click(client, f"{head}.{body}.{signature}") == 404
    assert _click(client, security.create_access_token(1, 0)) == 404
    assert store.get_web_user_by_email("andere@example.org") is None


def test_an_account_somebody_else_registered_loses_their_password(client, store, sent):
    """The click proves the mailbox, so what was set up without it is void."""
    registered = {"display_name": "Fremd", "email": READER, "password": "password123"}
    assert client.post("/api/auth/register", json=registered).status_code == 201
    uid = store.get_web_user_by_email(READER)["id"]
    store._conn.execute("UPDATE web_users SET email_verified = 0, status = 'pending' WHERE id = ?", (uid,))
    store._conn.commit()
    _ask(client)
    assert _click(client, sent[0][1]) == 200
    assert client.get("/api/auth/me").status_code == 401, "die alte Sitzung gilt nicht mehr"
    assert client.post("/api/auth/login", json=registered).status_code == 401
    assert store.get_web_user_by_id(uid)["status"] == "active"


def test_an_ordinary_account_keeps_everything_else(client, store, sent):
    uid = store.create_web_user(READER, security.hash_password("password123"), "user", "active", email_verified=True)
    store.set_delivery_channel(uid, "push")
    store.set_notify_prefs(uid, {notify.N6_WOCHE: True})
    _ask(client)
    assert _click(client, sent[0][1]) == 200
    assert store.get_delivery_channel(uid) == "push" and store.get_notify_prefs(uid)[notify.N6_WOCHE]
    assert client.post("/api/auth/login", json={"email": READER, "password": "password123"}).status_code == 200
    client.post("/api/mail/unsubscribe", json={"token": unsubscribe.token(uid, notify.N2_THEMA), "scope": "all"})
    assert store.get_web_user_by_id(uid) is not None


def test_the_last_mail_takes_the_address_along_but_lifts_no_lock(client, store, sent):
    _ask(client)
    _click(client, sent[0][1])
    uid = store.get_web_user_by_email(READER)["id"]
    out = f"/api/mail/unsubscribe/one-click?t={unsubscribe.token(uid, notify.N2_THEMA)}"

    store.set_web_user_status(uid, "disabled")
    client.post(out)
    assert store.get_web_user_by_email(READER) is not None
    assert _click(client, sent[0][1]) == 403

    store.set_web_user_status(uid, "active")
    assert client.post(out).status_code == 200
    assert store.get_web_user_by_email(READER) is None
    assert store._conn.execute("SELECT COUNT(*) FROM topics WHERE owner_id = ?", (uid,)).fetchone()[0] == 0
