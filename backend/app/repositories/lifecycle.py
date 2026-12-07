"""Time-driven lifecycle transitions. Each statement is atomic and idempotent.
clock_timestamp() (not now(), the transaction start) matches the bid trigger in 006,
and `skip locked` lets several workers run safely at the same time."""

from uuid import UUID

from sqlalchemy import text
from sqlalchemy.ext.asyncio import AsyncSession


async def activate_due(session: AsyncSession) -> list[UUID]:
    """scheduled -> live once start_time has passed."""
    rows = await session.execute(
        text(
            """
            with due as (
              select id from public.auctions
              where status = 'scheduled' and start_time <= clock_timestamp()
              for update skip locked
            )
            update public.auctions a set status = 'live'
            from due where a.id = due.id
            returning a.id
            """
        )
    )
    return [r[0] for r in rows]


async def begin_closing_due(session: AsyncSession) -> list[UUID]:
    """live -> closing once end_time has passed. No bid can be accepted after this."""
    rows = await session.execute(
        text(
            """
            with due as (
              select id from public.auctions
              where status = 'live' and end_time <= clock_timestamp()
              for update skip locked
            )
            update public.auctions a set status = 'closing'
            from due where a.id = due.id
            returning a.id
            """
        )
    )
    return [r[0] for r in rows]


async def finalize_without_bids(session: AsyncSession) -> list[UUID]:
    """closing -> closed for auctions with no ACTIVE bids (none placed, or all withdrawn): no winner.
    Auctions WITH bids stay in 'closing' for the sealed-bid reveal engine (Phase 2)."""
    rows = await session.execute(
        text(
            """
            with due as (
              select a.id from public.auctions a
              where a.status = 'closing'
                and not exists (select 1 from public.bids b where b.auction_id = a.id and b.withdrawn_at is null)
              for update of a skip locked
            ),
            results as (
              insert into public.auction_results (auction_id, total_bids, reserve_met)
              select id, 0, false from due
              on conflict (auction_id) do nothing
            )
            update public.auctions a set status = 'closed'
            from due where a.id = due.id
            returning a.id
            """
        )
    )
    return [r[0] for r in rows]
