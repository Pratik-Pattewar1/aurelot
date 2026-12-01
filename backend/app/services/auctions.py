"""Auction business logic: visibility rules, creation, auditing."""

from uuid import UUID

from sqlalchemy.ext.asyncio import AsyncSession

from app.core.errors import NotFoundError
from app.db.session import unit_of_work
from app.repositories import audit, auctions as auction_repo
from app.schemas.auction import (
    PUBLIC_STATUSES,
    AuctionAdmin,
    AuctionCreate,
    AuctionPublic,
    AuctionStatus,
)
from app.schemas.common import Page


async def list_marketplace(
    session: AsyncSession, status: AuctionStatus | None, limit: int, offset: int
) -> Page[AuctionPublic]:
    # A bidder can never widen visibility beyond PUBLIC_STATUSES (e.g. to drafts).
    statuses = PUBLIC_STATUSES if status is None else tuple(
        s for s in PUBLIC_STATUSES if s == status
    )
    if not statuses:
        return Page(items=[], total=0, limit=limit, offset=offset)

    rows, total = await auction_repo.list_by_status(session, statuses, limit, offset)
    return Page(
        items=[AuctionPublic.model_validate(dict(r)) for r in rows],
        total=total,
        limit=limit,
        offset=offset,
    )


async def get_marketplace_auction(session: AsyncSession, auction_id: UUID) -> AuctionPublic:
    row = await auction_repo.get_by_id_with_status(session, auction_id, PUBLIC_STATUSES)
    if row is None:
        # Same response for "missing" and "draft" to avoid leaking existence.
        raise NotFoundError("Auction not found")
    return AuctionPublic.model_validate(dict(row))


async def list_admin(session: AsyncSession, limit: int, offset: int) -> Page[AuctionAdmin]:
    rows, total = await auction_repo.list_all_admin(session, limit, offset)
    return Page(
        items=[AuctionAdmin.model_validate(dict(r)) for r in rows],
        total=total,
        limit=limit,
        offset=offset,
    )


async def create_auction(
    session: AsyncSession, admin_id: UUID, payload: AuctionCreate
) -> AuctionAdmin:
    async with unit_of_work(session):
        row = await auction_repo.insert_auction(session, admin_id, payload.model_dump())
        await audit.record(
            session,
            actor_id=admin_id,
            action="auction.created",
            entity_type="auction",
            entity_id=str(row["id"]),
            metadata={"title": payload.title, "status": payload.status},
        )
    return AuctionAdmin.model_validate(dict(row))
