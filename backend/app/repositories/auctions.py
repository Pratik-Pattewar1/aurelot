"""Data access for auctions. SQL only; no business rules here.

Bid counts are computed with COUNT(*); this module never selects from
bid ciphertext or amount columns.
"""

from collections.abc import Sequence
from typing import Any
from uuid import UUID

from sqlalchemy import text
from sqlalchemy.engine import RowMapping
from sqlalchemy.ext.asyncio import AsyncSession

_PRIMARY_IMAGE = """
    (select i.storage_path from public.auction_images i
     where i.auction_id = a.id
     order by i.is_primary desc, i.sort_order, i.created_at
     limit 1) as primary_image_path
"""

_PUBLIC_COLUMNS = f"""
    a.id, a.title, a.description, a.category, a.item_condition,
    a.starting_price, a.currency, a.start_time, a.end_time,
    a.status::text as status, a.created_at,
    case when a.show_bid_count
         then (select count(*) from public.bids b where b.auction_id = a.id and b.withdrawn_at is null)
    end as bid_count,
    {_PRIMARY_IMAGE},
    (select coalesce(array_agg(x.storage_path), '{{}}') from (
       select i2.storage_path from public.auction_images i2 where i2.auction_id = a.id
       order by i2.is_primary desc, i2.sort_order, i2.created_at limit 5) x) as image_paths
"""

_ADMIN_COLUMNS = f"""
    a.id, a.title, a.description, a.category, a.item_condition,
    a.starting_price, a.reserve_price, a.currency, a.start_time, a.end_time,
    a.status::text as status, a.show_bid_count, a.created_by,
    a.created_at, a.updated_at, a.version, a.cancel_reason,
    (a.catalog_key is not null) as is_demo,
    (select count(*) from public.bids b where b.auction_id = a.id and b.withdrawn_at is null) as bid_count,
    {_PRIMARY_IMAGE}
"""

# Live first, then upcoming, then finished; soonest-ending first within a group.
_MARKETPLACE_ORDER = """
    case a.status
      when 'live' then 0 when 'scheduled' then 1 when 'closing' then 2 else 3
    end,
    a.end_time asc,
    a.id asc  -- deterministic tie-break: listings never swap between pages
"""

# Columns an admin edit may write (whitelist: never interpolate user input).
UPDATABLE_COLUMNS = frozenset(
    {"title", "description", "category", "item_condition", "starting_price",
     "reserve_price", "start_time", "end_time", "show_bid_count"}
)


async def db_now(session: AsyncSession):
    """The database clock: the single source of truth for lifecycle decisions."""
    return await session.scalar(text("select now()"))


# ---------------------------------------------------------------------------
# Marketplace (bidder-facing)
# ---------------------------------------------------------------------------
async def list_by_status(
    session: AsyncSession, statuses: Sequence[str], limit: int, offset: int, category: str | None = None
) -> tuple[list[RowMapping], int]:
    params = {"statuses": list(statuses), "limit": limit, "offset": offset, "category": category}
    # Visibility (status) is always applied; the category only narrows it further.
    where = "a.status::text = any(:statuses) and (cast(:category as text) is null or a.category = :category)"
    rows = await session.execute(
        text(
            f"""
            select {_PUBLIC_COLUMNS}
            from public.auctions a
            where {where}
            order by {_MARKETPLACE_ORDER}
            limit :limit offset :offset
            """
        ),
        params,
    )
    total = await session.scalar(text(f"select count(*) from public.auctions a where {where}"), params)
    return list(rows.mappings().all()), int(total or 0)


async def get_by_id_with_status(
    session: AsyncSession, auction_id: UUID, statuses: Sequence[str]
) -> RowMapping | None:
    result = await session.execute(
        text(
            f"""
            select {_PUBLIC_COLUMNS}
            from public.auctions a
            where a.id = :auction_id and a.status::text = any(:statuses)
            """
        ),
        {"auction_id": auction_id, "statuses": list(statuses)},
    )
    return result.mappings().one_or_none()


# ---------------------------------------------------------------------------
# Admin
# ---------------------------------------------------------------------------
async def list_all_admin(
    session: AsyncSession, limit: int, offset: int,
    status: str | None = None, search: str | None = None, created_by: UUID | None = None,
) -> tuple[list[RowMapping], int]:
    where = ["true"]
    params: dict[str, Any] = {"limit": limit, "offset": offset}
    if created_by is not None:
        where.append("a.created_by = :created_by")
        params["created_by"] = created_by
    if status:
        where.append("a.status::text = :status")
        params["status"] = status
    if search:
        where.append("a.title ilike :search")
        params["search"] = f"%{search.replace('%', r'\%').replace('_', r'\_')}%"
    where_sql = " and ".join(where)
    rows = await session.execute(
        text(
            f"""
            select {_ADMIN_COLUMNS}
            from public.auctions a
            where {where_sql}
            order by a.created_at desc
            limit :limit offset :offset
            """
        ),
        params,
    )
    total = await session.scalar(text(f"select count(*) from public.auctions a where {where_sql}"), params)
    return list(rows.mappings().all()), int(total or 0)


async def get_admin(session: AsyncSession, auction_id: UUID, *, for_update: bool = False) -> RowMapping | None:
    lock = "for update of a" if for_update else ""
    result = await session.execute(
        text(f"select {_ADMIN_COLUMNS} from public.auctions a where a.id = :id {lock}"),
        {"id": auction_id},
    )
    return result.mappings().one_or_none()


async def insert_auction(session: AsyncSession, created_by: UUID, data: dict) -> UUID:
    return await session.scalar(
        text(
            """
            insert into public.auctions
              (created_by, title, description, category, item_condition,
               starting_price, reserve_price, currency, start_time, end_time,
               status, show_bid_count)
            values
              (:created_by, :title, :description, :category, :item_condition,
               :starting_price, :reserve_price, :currency, :start_time, :end_time,
               cast(:status as public.auction_status), :show_bid_count)
            returning id
            """
        ),
        {"created_by": created_by, **data},
    )


async def update_fields(session: AsyncSession, auction_id: UUID, changes: dict[str, Any]) -> None:
    unknown = set(changes) - UPDATABLE_COLUMNS
    if unknown:
        raise ValueError(f"Refusing to update non-whitelisted columns: {sorted(unknown)}")
    assignments = ", ".join(f"{col} = :{col}" for col in sorted(changes))
    await session.execute(
        text(f"update public.auctions set {assignments} where id = :id"),
        {"id": auction_id, **changes},
    )


async def set_status(
    session: AsyncSession, auction_id: UUID, status: str, *,
    start_time=None, cancel_reason: str | None = None,
) -> None:
    await session.execute(
        text(
            """
            update public.auctions
            set status = cast(:status as public.auction_status),
                start_time = coalesce(:start_time, start_time),
                cancel_reason = coalesce(:cancel_reason, cancel_reason)
            where id = :id
            """
        ),
        {"id": auction_id, "status": status, "start_time": start_time, "cancel_reason": cancel_reason},
    )


async def delete_auction(session: AsyncSession, auction_id: UUID) -> None:
    await session.execute(text("delete from public.auctions where id = :id"), {"id": auction_id})
