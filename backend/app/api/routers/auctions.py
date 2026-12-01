"""Marketplace endpoints for signed-in users (bidders and admins).

Auctions are private-sale/charity listings, so browsing requires sign-in.
"""

from typing import Annotated
from uuid import UUID

from fastapi import APIRouter, Query

from app.api.deps import CurrentUserDep, SessionDep, StorageDep
from app.schemas.auction import AuctionPublic, AuctionPublicDetail, AuctionStatus
from app.schemas.common import Page
from app.services import auctions as auction_service

router = APIRouter(prefix="/auctions", tags=["auctions"])


@router.get("", response_model=Page[AuctionPublic], summary="Browse published auctions")
async def list_auctions(
    _: CurrentUserDep,
    session: SessionDep,
    storage: StorageDep,
    status: Annotated[AuctionStatus | None, Query()] = None,
    limit: Annotated[int, Query(ge=1, le=100)] = 24,
    offset: Annotated[int, Query(ge=0)] = 0,
) -> Page[AuctionPublic]:
    return await auction_service.list_marketplace(session, storage, status, limit, offset)


@router.get("/{auction_id}", response_model=AuctionPublicDetail, summary="Auction details")
async def get_auction(
    auction_id: UUID, _: CurrentUserDep, session: SessionDep, storage: StorageDep
) -> AuctionPublicDetail:
    return await auction_service.get_marketplace_auction(session, storage, auction_id)
