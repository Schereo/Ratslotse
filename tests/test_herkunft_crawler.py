"""Crawler counter and visit sources: who may write, and what gets stored.

Two promises from ``kern/traffic.py``. The crawler endpoint takes reports only
from the frontend server on the same host — through the reverse proxy
(``X-Forwarded-For``) it is 403, otherwise anyone could write crawler numbers.
And neither table ever holds what the client sent: no host, no user agent,
only the category.
"""
from __future__ import annotations

import os
import sqlite3
import sys
from pathlib import Path

import pytest

_BACKEND = Path(__file__).resolve().parents[1] / "web" / "backend"
sys.path.insert(0, str(_BACKEND))

from fastapi.testclient import TestClient  # noqa: E402
from app.main import app  # noqa: E402

RATSLOTSE_DB = os.environ["RATSLOTSE_DB"]

GOOGLEBOT = "Mozilla/5.0 (compatible; Googlebot/2.1; +http://www.google.com/bot.html)"
SAFARI = "Mozilla/5.0 (Macintosh; Intel Mac OS X 14_0) AppleWebKit/605.1.15 Version/18.0 Safari/605.1.15"


@pytest.fixture(autouse=True)
def fresh_db():
    for suffix in ("", "-wal", "-shm"):
        Path(RATSLOTSE_DB + suffix).unlink(missing_ok=True)
    yield


def _rows(sql: str) -> list[tuple]:
    con = sqlite3.connect(RATSLOTSE_DB)
    try:
        return con.execute(sql).fetchall()
    finally:
        con.close()


def _hits() -> dict:
    return {"hits": [{"ua": GOOGLEBOT, "path": "/council/decision", "n": 3},
                     {"ua": SAFARI, "path": "/", "n": 5}]}


def test_crawler_reports_only_from_this_host():
    local = TestClient(app, client=("127.0.0.1", 50000))
    assert local.post("/api/page-views/bots", json=_hits(),
                      headers={"X-Forwarded-For": "203.0.113.7"}).status_code == 403
    assert TestClient(app, client=("198.51.100.4", 50000)).post(
        "/api/page-views/bots", json=_hits()).status_code == 403
    assert local.post("/api/page-views/bots", json=_hits()).status_code == 200
    # The browser user agent is not counted; the bot is, as category and page kind.
    assert _rows("SELECT bot, page, count FROM bot_hits") == [("googlebot", "decision", 3)]


def test_visit_source_keeps_only_the_category():
    c = TestClient(app, client=("198.51.100.4", 50000))
    c.post("/api/page-views", json={"route": "/council/decision", "first": True,
                                    "ref_host": "www.google.de"})
    c.post("/api/page-views", json={"route": "/", "first": True, "utm": "chatgpt.com"})
    # Not the first page of a tab: no source.
    c.post("/api/page-views", json={"route": "/", "first": False, "ref_host": "www.bing.com"})
    assert sorted(_rows("SELECT source, route, count FROM visit_sources")) == [
        ("chatgpt", "/", 1), ("google", "/council/decision", 1)]


def test_topic_page_counts_guests_and_known_topics_only():
    """The topic is the one query value that is stored: only for visits
    without an account, and only when a topic of that slug exists — a foreign
    browser cannot write a text of its own into the table."""
    c = TestClient(app, client=("198.51.100.4", 50000))
    seite = {"route": "/council/thema", "first": True, "ref_host": "www.google.de"}
    c.post("/api/page-views", json={**seite, "topic": "caecilienbruecke"})
    c.post("/api/page-views", json={**seite, "topic": "caecilienbruecke", "logged_in": True})
    c.post("/api/page-views", json={**seite, "topic": "wer-das-liest@example.org"})
    # The second page and the registration page count for the visit's start.
    c.post("/api/page-views", json={
        "route": "/register", "second": True, "entry": "other",
        "topic_entry": {"topic": "caecilienbruecke", "ref_host": "www.google.de"}})
    assert _rows("SELECT topic, source, curated, views, continued, signup FROM topic_page_visits") == [
        ("caecilienbruecke", "google", 1, 1, 1, 1)]
