"""Marketplace (bidder-facing) auction reads: visibility rules only."""

from uuid import UUID

from sqlalchemy.engine import RowMapping
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.errors import NotFoundError
from app.repositories import auctions as auction_repo, images as image_repo
from app.schemas.auction import PUBLIC_STATUSES, AuctionPublic, AuctionPublicDetail, AuctionStatus
from app.schemas.common import Page
from app.services.auction_admin import image_models
from app.services.storage import StorageClient


def _public(row: RowMapping, storage: StorageClient) -> AuctionPublic:
    data = dict(row)
    path = data.pop("primary_image_path", None)
    data["primary_image_url"] = storage.public_url(path) if path else None
    data["image_urls"] = [storage.public_url(x) for x in (data.pop("image_paths", None) or [])]
    return AuctionPublic.model_validate(data)


async def list_marketplace(
    session: AsyncSession, storage: StorageClient, status: AuctionStatus | None, limit: int, offset: int,
    category: str | None = None,
) -> Page[AuctionPublic]:
    # A bidder can never widen visibility beyond PUBLIC_STATUSES (e.g. to drafts).
    statuses = PUBLIC_STATUSES if status is None else tuple(s for s in PUBLIC_STATUSES if s == status)
    if not statuses:
        return Page(items=[], total=0, limit=limit, offset=offset)

    rows, total = await auction_repo.list_by_status(session, statuses, limit, offset, category)
    return Page(items=[_public(r, storage) for r in rows], total=total, limit=limit, offset=offset)


async def get_marketplace_auction(
    session: AsyncSession, storage: StorageClient, auction_id: UUID
) -> AuctionPublicDetail:
    row = await auction_repo.get_by_id_with_status(session, auction_id, PUBLIC_STATUSES)
    if row is None:
        # Same response for "missing" and "draft" to avoid leaking existence.
        raise NotFoundError("Auction not found")
    images = image_models(await image_repo.list_for_auction(session, auction_id), storage)
    return AuctionPublicDetail(**_public(row, storage).model_dump(), images=images)
