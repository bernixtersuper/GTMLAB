"""Cap the request body size at the app boundary (issue #164).

A 2 MB `POST /form` used to answer 201. `BodyLimitMiddleware` answers 413 with a Spanish message
when `Content-Length` is over the limit, and for a chunked body (no `Content-Length`) it stops
reading as soon as the bytes seen pass the limit. JSON routes get `MAX_JSON_BYTES`. Upload routes
are listed in `UPLOAD_LIMITS` with their own higher limit (the deck, FR-18); nothing else takes
multipart today, so any other path keeps the JSON cap.
"""

from fastapi.responses import JSONResponse
from starlette.types import ASGIApp, Message, Receive, Scope, Send

MAX_JSON_BYTES = 256 * 1024
MAX_DECK_BYTES = 20 * 1024 * 1024
# path -> limit. The deck route checks its own 20 MB too; this one stops the read earlier.
UPLOAD_LIMITS = {"/workspace/deck": MAX_DECK_BYTES}

TOO_BIG_ES = "Lo que mandaste es demasiado grande. Achicalo y probá de nuevo."
DECK_TOO_BIG_ES = "El deck pesa más de 20 MB."


class _TooBig(Exception):
    pass


def limit_for(path: str) -> int:
    return UPLOAD_LIMITS.get(path, MAX_JSON_BYTES)


class BodyLimitMiddleware:
    def __init__(self, app: ASGIApp) -> None:
        self.app = app

    async def __call__(self, scope: Scope, receive: Receive, send: Send) -> None:
        if scope["type"] != "http":
            await self.app(scope, receive, send)
            return
        limit = limit_for(scope["path"])
        message = DECK_TOO_BIG_ES if limit == MAX_DECK_BYTES else TOO_BIG_ES
        declared = dict(scope["headers"]).get(b"content-length")
        if declared is not None and declared.isdigit() and int(declared) > limit:
            await JSONResponse({"detail": message}, status_code=413)(scope, receive, send)
            return
        seen = 0
        started = False

        async def counted() -> Message:
            nonlocal seen
            msg = await receive()
            if msg["type"] == "http.request":
                seen += len(msg.get("body", b""))
                if seen > limit:
                    raise _TooBig
            return msg

        async def tracked(msg: Message) -> None:
            nonlocal started
            started = True
            await send(msg)

        try:
            await self.app(scope, counted, tracked)
        except _TooBig:
            if started:  # a response is already on the wire: nothing honest left to say
                raise
            await JSONResponse({"detail": message}, status_code=413)(scope, receive, send)
