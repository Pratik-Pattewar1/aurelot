"""Admin auction management: create, edit, lifecycle actions and images.

Every mutating operation follows the same pattern, inside ONE transaction:
  1. lock the auction row (SELECT ... FOR UPDATE)
  2. check optimistic-lock version and domain rules
  3. write the change (DB triggers re-check lifecycle invariants)
  4. write an audit_logs row (field NAMES only, never confidential values)
"""

import uuid
from typing import Any
from uuid import UUID

from sqlalchemy import text
from sqlalchemy.engine import RowMapping
from sqlalchemy.ext.asyncio import AsyncSession
from starlette.concurrency import run_in_threadpool

from app.core.errors import BusinessRuleError, NotFoundError, ServiceUnavailableError
from app.db.session import unit_of_work
from app.domain import auction_rules as rules
from app.repositories import audit, auctions as repo, bids as bid_repo, images as image_repo, notification_events
from app.schemas.auction import (
    CloseRequest,
    AuctionAdmin,
    AuctionAdminDetail,
    AuctionCreate,
    AuctionImage,
    AuctionUpdate,
    CancelRequest,
    ImageUpdate,
)
from app.schemas.common import Page
from app.services.image_processing import process_image
from app.services.storage import StorageClient

MAX_IMAGES_PER_AUCTION = 8


def _admin_summary(row: RowMapping, storage: StorageClient) -> AuctionAdmin:
    data = dict(row)
    path = data.pop("primary_image_path", None)
    data["primary_image_url"] = storage.public_url(path) if path else None
    data.pop("image_paths", None)
    return AuctionAdmin.model_validate(data)


def image_models(rows: list[RowMapping], storage: StorageClient) -> list[AuctionImage]:
    return [
        AuctionImage(
            id=r["id"], url=storage.public_url(r["storage_path"]), alt_text=r["alt_text"],
            is_primary=r["is_primary"], sort_order=r["sort_order"], width=r["width"], height=r["height"],
        )
        for r in rows
    ]


async def _load_locked(session: AsyncSession, auction_id: UUID, actor_id: UUID) -> RowMapping:
    """Lock the auction for a change by `actor_id`, who must be its creator.

    Also tells the database who is acting (transaction-local app.actor_id), so the
    auctions/auction_images ownership trigger enforces the same rule (migration 016).
    Another administrator's auction answers 404, so ids cannot be probed.
    """
    await session.execute(text("select set_config('app.actor_id', :a, true)"), {"a": str(actor_id)})
    row = await repo.get_admin(session, auction_id, for_update=True)
    if row is None or row["created_by"] != actor_id:
        raise NotFoundError("Auction not found")
    return row


async def get_detail(
    session: AsyncSession, storage: StorageClient, auction_id: UUID, actor_id: UUID | None = None,
) -> AuctionAdminDetail:
    row = await repo.get_admin(session, auction_id)
    if row is None or (actor_id is not None and row["created_by"] != actor_id):
        raise NotFoundError("Auction not found")
    summary = _admin_summary(row, storage)
    images = image_models(await image_repo.list_for_auction(session, auction_id), storage)
    return AuctionAdminDetail(**summary.model_dump(), cancel_reason=row["cancel_reason"], images=images)


async def list_admin(
    session: AsyncSession, storage: StorageClient, limit: int, offset: int,
    status: str | None = None, search: str | None = None, created_by: UUID | None = None,
) -> Page[AuctionAdmin]:
    rows, total = await repo.list_all_admin(session, limit, offset, status, search, created_by)
    return Page(items=[_admin_summary(r, storage) for r in rows], total=total, limit=limit, offset=offset)


async def create_auction(
    session: AsyncSession, storage: StorageClient, admin_id: UUID, payload: AuctionCreate
) -> AuctionAdminDetail:
    async with unit_of_work(session):
        now = await repo.db_now(session)
        problems = rules.price_problems(payload.starting_price, payload.reserve_price)
        problems += rules.schedule_problems(payload.start_time, payload.end_time, now, start_must_be_future=False)
        if problems:
            raise BusinessRuleError("The auction details are not valid", problems=problems)
        auction_id = await repo.insert_auction(session, admin_id, payload.model_dump())
        await audit.record(
            session, actor_id=admin_id, action="auction.created", entity_type="auction",
            entity_id=str(auction_id), metadata={"title": payload.title},
        )
    return await get_detail(session, storage, auction_id, admin_id)


async def update_auction(
    session: AsyncSession, storage: StorageClient, admin_id: UUID, auction_id: UUID, payload: AuctionUpdate
) -> AuctionAdminDetail:
    async with unit_of_work(session):
        current = await _load_locked(session, auction_id, admin_id)
        rules.ensure_version(current["version"], payload.version)

        requested = payload.model_dump(exclude_unset=True, exclude={"version"})
        changes: dict[str, Any] = {k: v for k, v in requested.items() if v != current[k]}
        if changes:
            rules.ensure_editable(current["status"], changes)
            rules.validate_terms({**current, **changes}, await repo.db_now(session))
            await repo.update_fields(session, auction_id, changes)
            await audit.record(
                session, actor_id=admin_id, action="auction.updated", entity_type="auction",
                entity_id=str(auction_id), metadata={"fields": sorted(changes)},
            )
    return await get_detail(session, storage, auction_id, admin_id)


async def publish(
    session: AsyncSession, storage: StorageClient, admin_id: UUID, auction_id: UUID, version: int
) -> AuctionAdminDetail:
    async with unit_of_work(session):
        current = await _load_locked(session, auction_id, admin_id)
        rules.ensure_version(current["version"], version)
        rules.ensure_transition(current["status"], "publish")
        now = await repo.db_now(session)
        problems = rules.publish_checklist(current, now)
        if problems:
            raise BusinessRuleError("This auction is not ready to publish", problems=problems, code="publish_blocked")
        target = rules.publish_target(current["start_time"], now)
        # Going live immediately: the auction opens now, not at a past start time.
        await repo.set_status(session, auction_id, target, start_time=now if target == "live" else None)
        await audit.record(
            session, actor_id=admin_id, action="auction.published", entity_type="auction",
            entity_id=str(auction_id), metadata={"status": target},
        )
        # Personal notification for every active bidder (delivered live via Realtime).
        await session.execute(text(
            """insert into public.notifications (user_id, type, payload)
               select p.id, 'auction.published',
                      jsonb_build_object('auction_id', cast(:aid as text), 'title', cast(:title as text), 'status', cast(:status as text))
               from public.profiles p where p.role = 'bidder' and not p.is_suspended"""),
            {"aid": str(auction_id), "title": current["title"], "status": target})
    return await get_detail(session, storage, auction_id, admin_id)


async def unpublish(
    session: AsyncSession, storage: StorageClient, admin_id: UUID, auction_id: UUID, version: int
) -> AuctionAdminDetail:
    async with unit_of_work(session):
        current = await _load_locked(session, auction_id, admin_id)
        rules.ensure_version(current["version"], version)
        rules.ensure_transition(current["status"], "unpublish")
        await repo.set_status(session, auction_id, "draft")
        await audit.record(
            session, actor_id=admin_id, action="auction.unpublished", entity_type="auction",
            entity_id=str(auction_id),
        )
    return await get_detail(session, storage, auction_id, admin_id)


async def cancel(
    session: AsyncSession, storage: StorageClient, admin_id: UUID, auction_id: UUID, payload: CancelRequest
) -> AuctionAdminDetail:
    async with unit_of_work(session):
        current = await _load_locked(session, auction_id, admin_id)
        rules.ensure_version(current["version"], payload.version)
        rules.ensure_transition(current["status"], "cancel")
        await repo.set_status(session, auction_id, "cancelled", cancel_reason=payload.reason)
        await audit.record(
            session, actor_id=admin_id, action="auction.cancelled", entity_type="auction",
            entity_id=str(auction_id),
            metadata={"previous_status": current["status"], "reason": payload.reason, "bid_count": current["bid_count"]},
        )
        # Tell everyone who placed a sealed bid (their bids stay sealed forever).
        for bidder_id in await bid_repo.bidder_ids(session, auction_id):
            await bid_repo.insert_notification(session, bidder_id, "auction.cancelled",
                                               {"auction_id": str(auction_id), "title": current["title"], "reason": payload.reason})
    return await get_detail(session, storage, auction_id, admin_id)


async def close_now(session: AsyncSession, admin_id: UUID, auction_id: UUID, payload: CloseRequest) -> None:
    """Manual early closure, step 1 (atomic): stop bidding.

    Takes the SAME auction-row lock (FOR UPDATE) that every bid write takes first, so
    no bid can land after this commits. It only moves live -> closing; the reveal,
    winner selection and notifications are done by the unchanged scheduler pipeline
    (see app.services.lifecycle.close_auction_now), never here.
    """
    if not payload.confirm:
        raise BusinessRuleError("Closing an auction must be explicitly confirmed", code="confirmation_required")
    async with unit_of_work(session):
        current = await _load_locked(session, auction_id, admin_id)
        rules.ensure_version(current["version"], payload.version)
        rules.ensure_transition(current["status"], "close")
        await repo.set_status(session, auction_id, "closing")
        await audit.record(
            session, actor_id=admin_id, action="auction.closed_early", entity_type="auction",
            entity_id=str(auction_id),
            metadata={"scheduled_end_time": current["end_time"].isoformat(), "bid_count": current["bid_count"],
                      "note": payload.note},
        )
        await notification_events.notify_admin(session, notification_events.ADMIN_CLOSING, [auction_id])


async def delete_draft(
    session: AsyncSession, storage: StorageClient, admin_id: UUID, auction_id: UUID, version: int
) -> None:
    async with unit_of_work(session):
        current = await _load_locked(session, auction_id, admin_id)
        rules.ensure_version(current["version"], version)
        rules.ensure_transition(current["status"], "delete")
        paths = [r["storage_path"] for r in await image_repo.list_for_auction(session, auction_id)]
        await repo.delete_auction(session, auction_id)
        await audit.record(
            session, actor_id=admin_id, action="auction.deleted", entity_type="auction",
            entity_id=str(auction_id), metadata={"title": current["title"], "images": len(paths)},
        )
    await storage.delete(paths)  # after commit: never orphan DB rows, at worst orphan objects


# ---------------------------------------------------------------------------
# Images
# ---------------------------------------------------------------------------
async def add_image(
    session: AsyncSession, storage: StorageClient, admin_id: UUID, auction_id: UUID,
    raw: bytes, alt_text: str,
) -> AuctionAdminDetail:
    if not storage.configured:
        raise ServiceUnavailableError("Image storage is not configured on the server", code="storage_not_configured")

    # Cheap pre-checks BEFORE spending CPU on image decoding.
    async with unit_of_work(session):
        current = await _load_locked(session, auction_id, admin_id)
        rules.ensure_images_editable(current["status"])
        if await image_repo.count_for_auction(session, auction_id) >= MAX_IMAGES_PER_AUCTION:
            raise BusinessRuleError(f"An auction can have at most {MAX_IMAGES_PER_AUCTION} images", code="too_many_images")

    processed = await run_in_threadpool(process_image, raw)
    path = f"{auction_id}/{uuid.uuid4().hex}.webp"
    await storage.upload(path, processed.data, processed.content_type)

    try:
        async with unit_of_work(session):
            current = await _load_locked(session, auction_id, admin_id)  # re-check: state may have changed meanwhile
            rules.ensure_images_editable(current["status"])
            count = await image_repo.count_for_auction(session, auction_id)
            if count >= MAX_IMAGES_PER_AUCTION:
                raise BusinessRuleError(f"An auction can have at most {MAX_IMAGES_PER_AUCTION} images", code="too_many_images")
            image_id = await image_repo.insert(
                session, auction_id=auction_id, storage_path=path, alt_text=alt_text.strip()[:300],
                is_primary=count == 0, width=processed.width, height=processed.height,
                size_bytes=len(processed.data), content_type=processed.content_type,
            )
            await audit.record(
                session, actor_id=admin_id, action="auction.image_added", entity_type="auction",
                entity_id=str(auction_id), metadata={"image_id": str(image_id), "bytes": len(processed.data)},
            )
    except Exception:
        await storage.delete([path])  # roll back the upload if the DB write failed
        raise
    return await get_detail(session, storage, auction_id, admin_id)


async def update_image(
    session: AsyncSession, storage: StorageClient, admin_id: UUID, auction_id: UUID,
    image_id: UUID, payload: ImageUpdate,
) -> AuctionAdminDetail:
    async with unit_of_work(session):
        current = await _load_locked(session, auction_id, admin_id)
        rules.ensure_images_editable(current["status"])
        if await image_repo.get(session, auction_id, image_id) is None:
            raise NotFoundError("Image not found")
        if payload.is_primary:
            await image_repo.set_primary(session, auction_id, image_id)
        if payload.alt_text is not None:
            await image_repo.set_alt_text(session, image_id, payload.alt_text.strip())
        await audit.record(
            session, actor_id=admin_id, action="auction.image_updated", entity_type="auction",
            entity_id=str(auction_id), metadata={"image_id": str(image_id)},
        )
    return await get_detail(session, storage, auction_id, admin_id)


async def delete_image(
    session: AsyncSession, storage: StorageClient, admin_id: UUID, auction_id: UUID, image_id: UUID
) -> AuctionAdminDetail:
    async with unit_of_work(session):
        current = await _load_locked(session, auction_id, admin_id)
        rules.ensure_images_editable(current["status"])
        image = await image_repo.get(session, auction_id, image_id)
        if image is None:
            raise NotFoundError("Image not found")
        await image_repo.delete(session, image_id)
        await image_repo.promote_first_if_no_primary(session, auction_id)
        await audit.record(
            session, actor_id=admin_id, action="auction.image_deleted", entity_type="auction",
            entity_id=str(auction_id), metadata={"image_id": str(image_id)},
        )
    await storage.delete([image["storage_path"]])
    return await get_detail(session, storage, auction_id, admin_id)
