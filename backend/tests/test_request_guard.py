"""The request guard must reject before the request body is read."""

import uuid
from types import SimpleNamespace

import pytest
from starlette.exceptions import HTTPException

from app.core.request_guard import MAX_REQUEST_BYTES, RequestGuardMiddleware

UPLOAD = f"/api/v1/admin/auctions/{uuid.uuid4()}/images"


class InnerApp:
    """Records whether the wrapped application ever read the request body."""

    def __init__(self):
        self.body_read = False
        self.called = False

    async def __call__(self, scope, receive, send):
        self.called = True
        while True:
            message = await receive()
            self.body_read = True
            if not message.get("more_body"):
                break
        await send({"type": "http.response.start", "status": 200, "headers": []})
        await send({"type": "http.response.body", "body": b"ok"})


async def _run(verifier, *, path=UPLOAD, method="POST", headers=(), chunks=(b"x",)):
    inner = InnerApp()
    mw = RequestGuardMiddleware(inner)
    sent, pending = [], list(chunks)

    async def receive():
        body = pending.pop(0) if pending else b""
        return {"type": "http.request", "body": body, "more_body": bool(pending)}

    async def send(message):
        sent.append(message)

    scope = {"type": "http", "method": method, "path": path,
             "headers": [(k.encode(), v.encode()) for k, v in headers],
             "app": SimpleNamespace(state=SimpleNamespace(token_verifier=verifier))}
    await mw(scope, receive, send)
    status = next((m["status"] for m in sent if m["type"] == "http.response.start"), None)
    return status, inner


async def test_upload_without_token_rejected_before_body_read(verifier):
    status, inner = await _run(verifier)
    assert status == 401 and not inner.called and not inner.body_read


async def test_upload_with_invalid_token_rejected_before_body_read(verifier):
    status, inner = await _run(verifier, headers=[("authorization", "Bearer not.a.jwt")])
    assert status == 401 and not inner.body_read


async def test_upload_with_valid_token_reaches_app(verifier, make_token):
    status, inner = await _run(verifier, headers=[("authorization", f"Bearer {make_token()}")])
    assert status == 200 and inner.body_read


async def test_declared_oversize_body_rejected_before_read(verifier, make_token):
    status, inner = await _run(verifier, headers=[("authorization", f"Bearer {make_token()}"),
                                                  ("content-length", str(MAX_REQUEST_BYTES + 1))])
    assert status == 413 and not inner.called


async def test_oversize_applies_to_every_route(verifier):
    status, inner = await _run(verifier, path="/api/v1/me", method="GET",
                               headers=[("content-length", str(50 * 1024 * 1024))])
    assert status == 413 and not inner.called


async def test_streamed_body_without_length_is_cut_off(verifier, make_token):
    chunk = b"x" * (1024 * 1024)
    with pytest.raises(HTTPException) as exc:
        await _run(verifier, headers=[("authorization", f"Bearer {make_token()}")], chunks=[chunk] * 7)
    assert exc.value.status_code == 413


async def test_invalid_content_length_rejected(verifier):
    status, _ = await _run(verifier, path="/api/v1/me", method="GET", headers=[("content-length", "abc")])
    assert status == 400


async def test_non_upload_routes_do_not_require_token_at_guard(verifier):
    # Auth for ordinary routes is the dependency's job; the guard only caps size.
    status, inner = await _run(verifier, path="/api/v1/health", method="GET")
    assert status == 200 and inner.called


def test_http_level_oversize_returns_json_413(client):
    r = client.post(UPLOAD, content=b"x" * 10, headers={"content-length": str(MAX_REQUEST_BYTES + 1),
                                                         "authorization": "Bearer x"})
    assert r.status_code == 413 and r.json()["error"]["code"] == "payload_too_large"
