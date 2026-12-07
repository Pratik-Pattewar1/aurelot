"""Marketplace endpoints.

Browsing the list, the category list and an auction's public details are
PUBLIC (visitors can explore before registering). They return public listing
fields only: never the reserve price, bidder identities or any bid amount.
Bidding, withdrawal, My Bids, receipts and results require sign-in.
"""

from typing import Annotated
from uuid import UUID

from fastapi import APIRouter, Query

from app.api.deps import SessionDep, StorageDep
from app.schemas.auction import CATEGORIES, AuctionPublic, AuctionPublicDetail, AuctionStatus, Category, CategoryList
from app.schemas.common import Page
from app.services import auctions as auction_service

router = APIRouter(prefix="/auctions", tags=["auctions"])


@router.get("", response_model=Page[AuctionPublic], summary="Browse published auctions")
async def list_auctions(
    session: SessionDep,
    storage: StorageDep,
    status: Annotated[AuctionStatus | None, Query()] = None,
    category: Annotated[Category | None, Query(description="Exact category name (see /auctions/categories)")] = None,
    limit: Annotated[int, Query(ge=1, le=100)] = 24,
    offset: Annotated[int, Query(ge=0)] = 0,
) -> Page[AuctionPublic]:
    return await auction_service.list_marketplace(session, storage, status, limit, offset, category)


@router.get("/categories", response_model=CategoryList, summary="Supported marketplace categories (public)")
async def list_categories() -> CategoryList:
    return CategoryList(items=list(CATEGORIES))


@router.get("/{auction_id}", response_model=AuctionPublicDetail,
            summary="Public auction details (no sign-in; public fields only)")
async def get_auction(auction_id: UUID, session: SessionDep, storage: StorageDep) -> AuctionPublicDetail:
    return await auction_service.get_marketplace_auction(session, storage, auction_id)
