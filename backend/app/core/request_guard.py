"""ASGI guard that runs BEFORE FastAPI reads a request body.

FastAPI parses multipart bodies before resolving dependencies, so without this
an anonymous client could make the server receive and spool a large upload
before getting its 401. This guard:

  1. Caps every request body (Content-Length check + streaming byte counter).
  2. On image-upload routes, fully verifies the bearer token before any body
     byte is read. (The admin ROLE is still checked by the route dependency,
     which runs before any Storage operation.)
"""

import json
import re

from starlette.concurrency import run_in_threadpool
from starlette.exceptions import HTTPException
from starlette.types import ASGIApp, Message, Receive, Scope, Send

from app.core.errors import AuthenticationError, ServiceUnavailableError

MAX_REQUEST_BYTES = 6 * 1024 * 1024  # 5 MB image + multipart overhead
UPLOAD_PATH = re.compile(r"^/api/v1/admin/(auctions/[^/]+/images|ai/listing-suggestions)/?$")


async def _respond(send: Send, status: int, code: str, message: str, extra_headers: list | None = None) -> None:
    body = json.dumps({"error": {"code": code, "message": message}}).encode()
    headers = [(b"content-type", b"application/json"), (b"content-length", str(len(body)).encode())]
    await send({"type": "http.response.start", "status": status, "headers": headers + (extra_headers or [])})
    await send({"type": "http.response.body", "body": body})


class RequestGuardMiddleware:
    def __init__(self, app: ASGIApp, max_body: int = MAX_REQUEST_BYTES):
        self.app = app
        self.max_body = max_body

    async def __call__(self, scope: Scope, receive: Receive, send: Send) -> None:
        if scope["type"] != "http":
            await self.app(scope, receive, send)
            return

        headers = {k.lower(): v for k, v in scope.get("headers", [])}

        declared = headers.get(b"content-length")
        if declared is not None:
            try:
                too_big = int(declared) > self.max_body
            except ValueError:
                await _respond(send, 400, "bad_request", "Invalid Content-Length header")
                return
            if too_big:
                await _respond(send, 413, "payload_too_large", "The request body is too large (limit 6 MB)")
                return

        if scope["method"] == "POST" and UPLOAD_PATH.match(scope["path"]):
            auth = headers.get(b"authorization", b"").decode("latin-1")
            scheme, _, token = auth.partition(" ")
            if scheme.lower() != "bearer" or not token:
                await _respond(send, 401, "unauthenticated", "Missing bearer token",
                               [(b"www-authenticate", b"Bearer")])
                return
            verifier = scope["app"].state.token_verifier
            try:
                await run_in_threadpool(verifier.verify, token)
            except AuthenticationError as exc:
                await _respond(send, 401, exc.code, exc.message, [(b"www-authenticate", b"Bearer")])
                return
            except ServiceUnavailableError as exc:
                await _respond(send, 503, exc.code, exc.message)
                return

        received = 0

        async def limited_receive() -> Message:
            nonlocal received
            message = await receive()
            if message["type"] == "http.request":
                received += len(message.get("body", b""))
                if received > self.max_body:
                    # Chunked/streamed bodies without Content-Length: stop reading.
                    raise HTTPException(status_code=413, detail="The request body is too large (limit 6 MB)")
            return message

        await self.app(scope, limited_receive, send)
