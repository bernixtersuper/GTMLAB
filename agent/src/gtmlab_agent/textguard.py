"""Reject text that Postgres cannot store, once, at the request boundary.

Postgres `text` and `jsonb` cannot hold NUL (U+0000), and a lone UTF-16 surrogate (U+D800-U+DFFF,
which JSON can spell as `\\ud800`) cannot be encoded as UTF-8. Left alone they reach psycopg and
answer 500 (issue #142). `TextGuardMiddleware` answers 422 before any router runs, for JSON request
bodies (keys and values), the URL path and the query string. `data_error_handler` is the safety
net for whatever still gets through as a database `DataError`.
"""

import json
import logging
from typing import Any
from urllib.parse import unquote

from fastapi import Request
from fastapi.responses import JSONResponse
from starlette.types import ASGIApp, Message, Receive, Scope, Send

log = logging.getLogger(__name__)

UNSTORABLE_ES = (
    "Hay un carácter que no podemos guardar (por ejemplo, un carácter nulo). "
    "Borralo y probá de nuevo."
)
DATA_ERROR_ES = "No pudimos guardar algo de lo que mandaste. Revisá el texto y probá de nuevo."

_BODY_METHODS = {"POST", "PUT", "PATCH", "DELETE"}


def unstorable(s: str) -> bool:
    return any(c == "\x00" or "\ud800" <= c <= "\udfff" for c in s)


def contains_unstorable(value: Any) -> bool:
    """True if any string, or dict key, anywhere in a parsed JSON value cannot be stored."""
    if isinstance(value, str):
        return unstorable(value)
    if isinstance(value, list):
        return any(contains_unstorable(v) for v in value)
    if isinstance(value, dict):
        return any(unstorable(k) or contains_unstorable(v) for k, v in value.items())
    return False


def _refusal() -> JSONResponse:
    return JSONResponse({"detail": UNSTORABLE_ES}, status_code=422)


class TextGuardMiddleware:
    """Pure ASGI, so the body is buffered once and replayed to the router untouched."""

    def __init__(self, app: ASGIApp) -> None:
        self.app = app

    async def __call__(self, scope: Scope, receive: Receive, send: Send) -> None:
        if scope["type"] != "http":
            await self.app(scope, receive, send)
            return
        query = unquote(scope.get("query_string", b"").decode("utf-8", "replace"))
        if unstorable(scope["path"]) or unstorable(query):
            await _refusal()(scope, receive, send)
            return
        headers = dict(scope["headers"])
        # FastAPI parses the body as JSON when the content type is missing or says json
        content_type = headers.get(b"content-type", b"").lower()
        is_json = not content_type or b"json" in content_type
        if scope["method"] not in _BODY_METHODS or not is_json:
            await self.app(scope, receive, send)
            return
        chunks: list[bytes] = []
        while True:
            message = await receive()
            if message["type"] == "http.disconnect":
                return
            chunks.append(message.get("body", b""))
            if not message.get("more_body", False):
                break
        body = b"".join(chunks)
        try:
            parsed = json.loads(body) if body else None
        except ValueError:  # includes bad UTF-8; FastAPI answers its own 422
            parsed = None
        if contains_unstorable(parsed):
            await _refusal()(scope, receive, send)
            return
        sent = False

        async def replay() -> Message:
            nonlocal sent
            if not sent:
                sent = True
                return {"type": "http.request", "body": body, "more_body": False}
            return await receive()

        await self.app(scope, replay, send)


async def data_error_handler(request: Request, exc: Exception) -> JSONResponse:
    """Safety net: a value the database refuses (NUL in jsonb, bad range) is the sender's error."""
    log.warning("database refused input on %s %s: %s", request.method, request.url.path, exc)
    return JSONResponse({"detail": DATA_ERROR_ES}, status_code=422)
