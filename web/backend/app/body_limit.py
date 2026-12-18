"""Raw ASGI middleware enforcing HTTP request body size limits.

Protects the API from memory and CPU exhaustion when anonymous callers send
large JSON or chunked request bodies before authentication, rate limits or
Pydantic field caps run.

Implemented as pure raw ASGI rather than ``BaseHTTPMiddleware`` so streaming
responses (SSE for ``/api/council/ask``, ``/explain``, deep-research events)
flow unbuffered and WebSocket scopes pass straight through.
"""
from __future__ import annotations

from fastapi import HTTPException, status
from fastapi.responses import JSONResponse
from starlette.types import ASGIApp, Message, Receive, Scope, Send

ZU_GROSS_MELDUNG = "Anfrage zu groß."

#: Default cap for regular JSON and form API requests (1 MiB).
DEFAULT_MAX_BODY_BYTES = 1 * 1024 * 1024

#: ``POST /api/shared-notes`` accepts an encrypted initial snapshot up to
#: ``SNAPSHOT_MAX = 1 MiB`` raw (~1.33 MiB Base64, schema cap 2 MiB) plus JSON
#: metadata.
SHARED_NOTE_CREATE_MAX_BYTES = 3 * 1024 * 1024

#: ``POST /api/social/media/{day}`` accepts up to ``MAX_BILDER = 10`` JPEGs of
#: up to ``MAX_BYTES = 8 MiB`` each (80 MiB total plus multipart framing).
SOCIAL_MEDIA_UPLOAD_MAX_BYTES = 85 * 1024 * 1024

#: Per-route exceptions as ``(method, path_or_prefix, is_prefix, max_bytes)``.
#: Keep in sync with ``deploy/blaugruen/nginx-ratslotse.conf``.
ROUTE_LIMITS: tuple[tuple[str, str, bool, int], ...] = (
    ("POST", "/api/shared-notes", False, SHARED_NOTE_CREATE_MAX_BYTES),
    ("POST", "/api/social/media/", True, SOCIAL_MEDIA_UPLOAD_MAX_BYTES),
)


class AnfrageZuGross(HTTPException):
    """Raised from the wrapped ASGI ``receive`` when streamed bytes exceed the cap.

    Inherits from ``HTTPException`` so FastAPI's ``get_request_handler`` re-raises
    it as HTTP 413 instead of turning it into a generic 400 body-parse error,
    and Starlette's ``ExceptionMiddleware`` returns 413 without triggering the
    500 error collector.
    """

    def __init__(self) -> None:
        super().__init__(
            status_code=status.HTTP_413_CONTENT_TOO_LARGE,
            detail=ZU_GROSS_MELDUNG,
        )


def _content_length_ok(scope: Scope, limit: int) -> bool:
    """Return False if any ``Content-Length`` header is invalid, conflicting, or > limit."""
    values: list[int] = []
    for name, raw in scope.get("headers") or ():
        if name.lower() != b"content-length":
            continue
        text = raw.strip()
        if not text or not text.isascii() or not text.isdigit():
            return False
        values.append(int(text))
    if not values:
        return True
    if len(set(values)) > 1:
        return False
    return values[0] <= limit


async def _send_413(scope: Scope, receive: Receive, send: Send) -> None:
    response = JSONResponse(
        status_code=status.HTTP_413_CONTENT_TOO_LARGE,
        content={"detail": ZU_GROSS_MELDUNG},
    )
    await response(scope, receive, send)


class AnfrageGroesseBegrenzen:
    """Reject oversized HTTP request bodies before FastAPI buffers or parses them."""

    def __init__(
        self,
        app: ASGIApp,
        *,
        default_max_bytes: int = DEFAULT_MAX_BODY_BYTES,
        route_limits: tuple[tuple[str, str, bool, int], ...] = ROUTE_LIMITS,
    ) -> None:
        self.app = app
        self.default_max_bytes = default_max_bytes
        self.route_limits = route_limits

    def limit_for(self, method: str, path: str) -> int:
        upper = method.upper()
        for rule_method, target, is_prefix, max_bytes in self.route_limits:
            if upper != rule_method:
                continue
            if is_prefix:
                if path.startswith(target):
                    return max_bytes
            elif path == target:
                return max_bytes
        return self.default_max_bytes

    async def __call__(self, scope: Scope, receive: Receive, send: Send) -> None:
        if scope["type"] != "http":
            await self.app(scope, receive, send)
            return

        method = str(scope.get("method") or "")
        path = str(scope.get("path") or "")
        limit = self.limit_for(method, path)

        if not _content_length_ok(scope, limit):
            await _send_413(scope, receive, send)
            return

        received = 0
        response_started = False

        async def limited_receive() -> Message:
            nonlocal received
            message = await receive()
            if message["type"] == "http.request":
                chunk = message.get("body", b"")
                if isinstance(chunk, (bytes, bytearray)):
                    received += len(chunk)
                    if received > limit:
                        raise AnfrageZuGross()
            return message

        async def guarded_send(message: Message) -> None:
            nonlocal response_started
            if message["type"] == "http.response.start":
                response_started = True
            await send(message)

        try:
            await self.app(scope, limited_receive, guarded_send)
        except AnfrageZuGross:
            if not response_started:
                await _send_413(scope, receive, send)
