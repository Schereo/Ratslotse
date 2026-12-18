"""Request body size limits (ASGI middleware, nginx config) and 422 input stripping."""
from __future__ import annotations

import asyncio
import io
import json
import sys
from pathlib import Path

import pytest

_ROOT = Path(__file__).resolve().parents[1]
_BACKEND = _ROOT / "web" / "backend"
if str(_BACKEND) not in sys.path:
    sys.path.insert(0, str(_BACKEND))

from fastapi.testclient import TestClient  # noqa: E402

from app.body_limit import (  # noqa: E402
    AnfrageGroesseBegrenzen,
    DEFAULT_MAX_BODY_BYTES,
    SHARED_NOTE_CREATE_MAX_BYTES,
    SOCIAL_MEDIA_UPLOAD_MAX_BYTES,
    ZU_GROSS_MELDUNG,
)
from app.config import get_settings  # noqa: E402
from app.main import app  # noqa: E402


def _run_asgi(
    asgi_app,
    *,
    method: str = "POST",
    path: str = "/api/auth/login",
    headers: list[tuple[bytes, bytes]] | None = None,
    chunks: list[bytes] | None = None,
) -> tuple[int, bytes, int]:
    """Send a raw HTTP ASGI request and return ``(status, body, chunks_read)``."""
    body_chunks = list(chunks or [b""])
    read_count = 0

    async def receive():
        nonlocal read_count
        if read_count < len(body_chunks):
            chunk = body_chunks[read_count]
            read_count += 1
            return {
                "type": "http.request",
                "body": chunk,
                "more_body": read_count < len(body_chunks),
            }
        return {"type": "http.request", "body": b"", "more_body": False}

    status_code = 0
    sent_body = bytearray()

    async def send(message):
        nonlocal status_code
        if message["type"] == "http.response.start":
            status_code = message["status"]
        elif message["type"] == "http.response.body":
            sent_body.extend(message.get("body", b""))

    scope = {
        "type": "http",
        "asgi": {"version": "3.0"},
        "http_version": "1.1",
        "method": method,
        "scheme": "http",
        "path": path,
        "raw_path": path.encode("ascii"),
        "query_string": b"",
        "headers": headers or [(b"content-type", b"application/json")],
        "client": ("127.0.0.1", 12345),
        "server": ("testserver", 80),
    }
    asyncio.run(asgi_app(scope, receive, send))
    return status_code, bytes(sent_body), read_count


@pytest.mark.parametrize("path", ["/api/auth/login", "/api/client-errors", "/api/mcp"])
def test_oversized_content_length_rejected_before_handler(path: str):
    """Oversized Content-Length returns 413 immediately without reading or parsing the body."""
    status_code, raw_body, chunks_read = _run_asgi(
        app,
        path=path,
        headers=[
            (b"content-type", b"application/json"),
            (b"content-length", str(DEFAULT_MAX_BODY_BYTES + 1).encode()),
        ],
        chunks=[b"{not-even-valid-json"],
    )
    assert status_code == 413
    assert json.loads(raw_body) == {"detail": ZU_GROSS_MELDUNG}
    assert chunks_read == 0


@pytest.mark.parametrize(
    "bad_headers",
    [
        [(b"content-length", b"-1")],
        [(b"content-length", b"abc")],
        [(b"content-length", b"10"), (b"content-length", b"20")],
    ],
)
def test_invalid_content_length_rejected_with_413(bad_headers: list[tuple[bytes, bytes]]):
    called = False

    async def inner(scope, receive, send):
        nonlocal called
        called = True

    mw = AnfrageGroesseBegrenzen(inner)
    status_code, raw_body, _ = _run_asgi(mw, headers=bad_headers)
    assert status_code == 413
    assert json.loads(raw_body) == {"detail": ZU_GROSS_MELDUNG}
    assert not called


def test_oversized_chunked_body_without_content_length_rejected_before_json_loads(monkeypatch):
    """Chunked/streamed bodies without Content-Length abort with 413 as soon as limit is exceeded."""
    real_loads = json.loads
    saw_oversized = False

    def spy_loads(s, *args, **kwargs):
        nonlocal saw_oversized
        if isinstance(s, (str, bytes, bytearray)) and len(s) > DEFAULT_MAX_BODY_BYTES:
            saw_oversized = True
        return real_loads(s, *args, **kwargs)

    monkeypatch.setattr(json, "loads", spy_loads)
    chunk = b"a" * (512 * 1024)
    status_code, raw_body, chunks_read = _run_asgi(
        app,
        path="/api/auth/login",
        headers=[(b"content-type", b"application/json")],
        chunks=[chunk, chunk, chunk, chunk],
    )
    assert status_code == 413
    assert real_loads(raw_body) == {"detail": ZU_GROSS_MELDUNG}
    assert not saw_oversized
    # Stopped on the 3rd 512 KiB chunk (1.5 MiB > 1 MiB); never read the 4th.
    assert chunks_read == 3


def test_normal_json_request_succeeds():
    client = TestClient(app)
    r = client.post(
        "/api/client-errors",
        json={"name": "Error", "message": "kleiner Testfehler", "route": "/"},
    )
    assert r.status_code == 200
    assert r.json() == {"ok": True}


def test_shared_notes_create_allows_snapshot_above_default_cap_but_enforces_own_cap():
    # 1.5 MiB is above the 1 MiB default but inside the 3 MiB shared-notes limit:
    # middleware lets it through to auth (401), not 413.
    payload = json.dumps({"snapshot": "A" * (1_500_000)}).encode()
    status_code, _, _ = _run_asgi(
        app,
        path="/api/shared-notes",
        headers=[
            (b"content-type", b"application/json"),
            (b"content-length", str(len(payload)).encode()),
        ],
        chunks=[payload],
    )
    assert status_code == 401

    # Above 3 MiB is still rejected with 413 before reaching the router.
    too_big_status, too_big_body, chunks_read = _run_asgi(
        app,
        path="/api/shared-notes",
        headers=[
            (b"content-type", b"application/json"),
            (b"content-length", str(SHARED_NOTE_CREATE_MAX_BYTES + 1).encode()),
        ],
        chunks=[b"{}"],
    )
    assert too_big_status == 413
    assert json.loads(too_big_body) == {"detail": ZU_GROSS_MELDUNG}
    assert chunks_read == 0


def test_social_media_upload_allows_image_above_default_cap_and_rejects_above_85_mib(
    monkeypatch, tmp_path
):
    get_settings.cache_clear()
    monkeypatch.setenv("SOCIAL_API_TOKEN", "bot-secret-token")
    monkeypatch.setenv("SOCIAL_MEDIA_DIR", str(tmp_path))
    monkeypatch.setenv("SOCIAL_MEDIA_BASE_URL", "https://example.org/api/social-media")
    try:
        client = TestClient(app)
        # 1.5 MiB JPEG: above the 1 MiB global default, valid for /api/social/media/{day}.
        jpeg = b"\xff\xd8\xff" + b"0" * (1_500_000)
        r = client.post(
            "/api/social/media/2026-08-24",
            headers={"X-Social-Token": "bot-secret-token"},
            files={"dateien": ("karte.jpg", io.BytesIO(jpeg), "image/jpeg")},
        )
        assert r.status_code == 200, r.text
        assert r.json()["count"] == 1

        # Above 85 MiB is rejected immediately with 413.
        status_code, raw_body, chunks_read = _run_asgi(
            app,
            path="/api/social/media/2026-08-24",
            headers=[
                (b"x-social-token", b"bot-secret-token"),
                (b"content-length", str(SOCIAL_MEDIA_UPLOAD_MAX_BYTES + 1).encode()),
            ],
            chunks=[b"ignored"],
        )
        assert status_code == 413
        assert json.loads(raw_body) == {"detail": ZU_GROSS_MELDUNG}
        assert chunks_read == 0
    finally:
        get_settings.cache_clear()


def test_non_http_scopes_pass_straight_through():
    seen: list[str] = []

    async def inner(scope, receive, send):
        seen.append(scope["type"])

    mw = AnfrageGroesseBegrenzen(inner)

    async def noop(*_args):
        return {}

    asyncio.run(mw({"type": "websocket", "path": "/api/shared-notes/1/live"}, noop, noop))
    assert seen == ["websocket"]


def test_422_validation_errors_never_echo_input():
    client = TestClient(app)
    secret_pw = "geheim1"
    huge_email = "nicht-gueltig-" + ("x" * 500)
    r = client.post(
        "/api/auth/register",
        json={"email": huge_email, "password": secret_pw},
    )
    assert r.status_code == 422
    detail = r.json()["detail"]
    assert isinstance(detail, list) and detail
    for err in detail:
        assert "input" not in err
    assert secret_pw not in r.text
    assert huge_email not in r.text


def test_nginx_config_enforces_body_size_limits():
    durchreichen = (_ROOT / "deploy" / "blaugruen" / "durchreichen.conf").read_text(encoding="utf-8")
    nginx_conf = (_ROOT / "deploy" / "blaugruen" / "nginx-ratslotse.conf").read_text(encoding="utf-8")

    # Never disable body size checks in durchreichen.conf, and don't set the directive there
    # so per-location overrides in nginx-ratslotse.conf don't cause duplicate-directive errors.
    active_durchreichen = [
        line.strip()
        for line in durchreichen.splitlines()
        if line.strip() and not line.strip().startswith("#")
    ]
    assert not any(line.startswith("client_max_body_size") for line in active_durchreichen)

    # Both server blocks (:3000 and 127.0.0.1:8000) enforce 1m default + explicit overrides.
    assert nginx_conf.count("client_max_body_size 1m;") == 2
    assert nginx_conf.count("client_max_body_size 3m;") == 2
    assert nginx_conf.count("client_max_body_size 85m;") == 2
    assert "client_max_body_size 0" not in nginx_conf
