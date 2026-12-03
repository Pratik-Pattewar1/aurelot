"""Owner-only platform analytics (aggregates only; never sealed bids)."""

from typing import Annotated

from fastapi import APIRouter, Query, Request

from app.api.deps import OwnerDep, SessionDep
from app.services import owner_analytics

router = APIRouter(prefix="/owner", tags=["owner"])


@router.get("/overview", summary="Owner Dashboard: traffic, users, auctions, AI usage (aggregates only)")
async def overview(
    _: OwnerDep, session: SessionDep, request: Request,
    days: Annotated[int, Query(ge=1, le=365)] = 30,
    include_demo: bool = False,
) -> dict:
    return await owner_analytics.overview(session, getattr(request.app.state, "ai", None), days, include_demo)
