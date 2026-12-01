"""Data access for auctions. SQL only; no business rules here.

Bid counts are computed with COUNT(*); this module never selects from
bid ciphertext or amount columns.
"""

from collections.abc import Sequence
from uuid import UUID

from sqlalchemy import text
from sqlalchemy.engine import RowMapping
from sqlalchemy.ext.asyncio import AsyncSession

_PUBLIC_COLUMNS = """
    a.id, a.title, a.description, a.category, a.item_condition,
    a.starting_price, a.currency, a.start_time, a.end_time,
    a.status::text as status, a.created_at,
    case when a.show_bid_count
         then (select count(*) from public.bids b where b.auction_id = a.id)
    end as bid_count
"""

_ADMIN_COLUMNS = """
    a.id, a.title, a.description, a.category, a.item_condition,
    a.starting_price, a.reserve_price, a.currency, a.start_time, a.end_time,
    a.status::text as status, a.show_bid_count, a.created_by,
    a.created_at, a.updated_at,
    (select count(*) from public.bids b where b.auction_id = a.id) as bid_count
"""

# Live first, then upcoming, then finished; soonest-ending first within a group.
_MARKETPLACE_ORDER = """
    case a.status
      when 'live' then 0 when 'scheduled' then 1 when 'closing' then 2 else 3
    end,
    a.end_time asc
"""


async def list_by_status(
    session: AsyncSession, statuses: Sequence[str], limit: int, offset: int
) -> tuple[list[RowMapping], int]:
    params = {"statuses": list(statuses), "limit": limit, "offset": offset}
    rows = await session.execute(
        text(
            f"""
            select {_PUBLIC_COLUMNS}
            from public.auctions a
            where a.status::text = any(:statuses)
            order by {_MARKETPLACE_ORDER}
            limit :limit offset :offset
            """
        ),
        params,
    )
    total = await session.scalar(
        text("select count(*) from public.auctions a where a.status::text = any(:statuses)"),
        params,
    )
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


async def list_all_admin(
    session: AsyncSession, limit: int, offset: int
) -> tuple[list[RowMapping], int]:
    rows = await session.execute(
        text(
            f"""
            select {_ADMIN_COLUMNS}
            from public.auctions a
            order by a.created_at desc
            limit :limit offset :offset
            """
        ),
        {"limit": limit, "offset": offset},
    )
    total = await session.scalar(text("select count(*) from public.auctions"))
    return list(rows.mappings().all()), int(total or 0)


async def insert_auction(session: AsyncSession, created_by: UUID, data: dict) -> RowMapping:
    result = await session.execute(
        text(
            f"""
            with inserted as (
              insert into public.auctions
                (created_by, title, description, category, item_condition,
                 starting_price, reserve_price, currency, start_time, end_time,
                 status, show_bid_count)
              values
                (:created_by, :title, :description, :category, :item_condition,
                 :starting_price, :reserve_price, :currency, :start_time, :end_time,
                 cast(:status as public.auction_status), :show_bid_count)
              returning *
            )
            select {_ADMIN_COLUMNS}
            from inserted a
            """
        ),
        {"created_by": created_by, **data},
    )
    return result.mappings().one()
