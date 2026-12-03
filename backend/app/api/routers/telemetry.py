"""First-party, privacy-preserving page-view telemetry (public, rate-limited).

Stores only: a normalised route pattern (ids replaced), a random visitor id
generated in the browser, whether the visitor was signed in, and the external
referrer HOST. No user id, IP address or user agent is stored. The browser
honours Do-Not-Track and sends nothing in that case.
"""

import re
from typing import Annotated
from urllib.parse import urlsplit
from uuid import UUID

from fastapi import APIRouter, Header, Request, Response, status
from pydantic import BaseModel, Field
from sqlalchemy import text

from app.api.deps import SessionDep

router = APIRouter(prefix="/telemetry", tags=["telemetry"])

_ID = re.compile(r"/[0-9a-fA-F]{8}-[0-9a-fA-F]{4}-[0-9a-fA-F]{4}-[0-9a-fA-F]{4}-[0-9a-fA-F]{12}(?=/|$)")
_BOT = re.compile(r"bot|crawl|spider|slurp|headless|preview|monitor", re.I)
_ALLOWED = re.compile(r"^/[A-Za-z0-9/_:-]{0,119}$")


class PageView(BaseModel):
    path: str = Field(max_length=300)
    visitor_id: UUID
    signed_in: bool = False
    referrer: str | None = Field(default=None, max_length=500)


def normalise(path: str) -> str | None:
    route = _ID.sub("/:id", urlsplit(path).path or "/")
    return route if _ALLOWED.match(route) else None


@router.post("/pageview", status_code=status.HTTP_204_NO_CONTENT, summary="Record an anonymous page view")
async def pageview(
    body: PageView, request: Request, session: SessionDep,
    user_agent: Annotated[str | None, Header()] = None,
) -> Response:
    request.app.state.telemetry_rate_limiter.check(request.client.host if request.client else "unknown")
    route = normalise(body.path)
    if route is None or (user_agent and _BOT.search(user_agent)):
        return Response(status_code=status.HTTP_204_NO_CONTENT)  # silently ignored
    ref = urlsplit(body.referrer).hostname if body.referrer else None
    own = request.headers.get("origin", "")
    if ref and own and ref == urlsplit(own).hostname:
        ref = None  # internal navigation is not a referrer
    await session.execute(
        text("insert into public.page_views (route, visitor_id, signed_in, referrer) values (:r, :v, :s, :ref)"),
        {"r": route, "v": body.visitor_id, "s": body.signed_in, "ref": (ref or None) and ref[:120]},
    )
    await session.commit()
    return Response(status_code=status.HTTP_204_NO_CONTENT)
