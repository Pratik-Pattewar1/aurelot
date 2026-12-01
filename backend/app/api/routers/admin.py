"""Administrator endpoints. Every route requires role = admin (checked server-side)."""

from typing import Annotated

from fastapi import APIRouter, Query, status

from app.api.deps import AdminDep, SessionDep
from app.schemas.auction import AuctionAdmin, AuctionCreate
from app.schemas.common import Page
from app.services import auctions as auction_service

router = APIRouter(prefix="/admin", tags=["admin"])


@router.get("/auctions", response_model=Page[AuctionAdmin], summary="All auctions incl. drafts")
async def admin_list_auctions(
    _: AdminDep,
    session: SessionDep,
    limit: Annotated[int, Query(ge=1, le=100)] = 50,
    offset: Annotated[int, Query(ge=0)] = 0,
) -> Page[AuctionAdmin]:
    return await auction_service.list_admin(session, limit, offset)


@router.post(
    "/auctions",
    response_model=AuctionAdmin,
    status_code=status.HTTP_201_CREATED,
    summary="Create an auction (draft or scheduled)",
)
async def admin_create_auction(
    payload: AuctionCreate, admin: AdminDep, session: SessionDep
) -> AuctionAdmin:
    return await auction_service.create_auction(session, admin.id, payload)
