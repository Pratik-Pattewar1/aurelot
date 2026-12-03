"""Data access for sealed bids. SQL only.

Lock order (prevents deadlocks): auction row FIRST, then bid rows. The bid
service, the scheduler's closing step and the reveal engine all follow it.
Nothing here selects ciphertext except the reveal engine's loader.
"""

import json
from typing import Any
from uuid import UUID

from sqlalchemy import text
from sqlalchemy.engine import RowMapping
from sqlalchemy.ext.asyncio import AsyncSession

_RECEIPT_COLUMNS = "id, auction_id, bidder_id, revision, commitment, submitted_at, first_submitted_at"


async def lock_auction_for_bidding(session: AsyncSession, auction_id: UUID) -> RowMapping | None:
    """Locks the auction row; `is_open` uses the database clock at lock time."""
    result = await session.execute(
        text(
            """
            select id, status::text as status, starting_price, end_time, start_time,
                   clock_timestamp() < end_time as is_open
            from public.auctions where id = :id
            for update
            """
        ),
        {"id": auction_id},
    )
    return result.mappings().one_or_none()


async def get_for_update(session: AsyncSession, auction_id: UUID, bidder_id: UUID) -> RowMapping | None:
    result = await session.execute(
        text(f"select {_RECEIPT_COLUMNS} from public.bids where auction_id = :a and bidder_id = :b for update"),
        {"a": auction_id, "b": bidder_id},
    )
    return result.mappings().one_or_none()


async def get_receipt(session: AsyncSession, auction_id: UUID, bidder_id: UUID) -> RowMapping | None:
    result = await session.execute(
        text(f"select {_RECEIPT_COLUMNS} from public.bids where auction_id = :a and bidder_id = :b"),
        {"a": auction_id, "b": bidder_id},
    )
    return result.mappings().one_or_none()


async def commitment_used_before(session: AsyncSession, auction_id: UUID, bidder_id: UUID, commitment: str) -> bool:
    return bool(await session.scalar(
        text("select exists(select 1 from public.bid_events where auction_id=:a and bidder_id=:b and commitment=:c)"),
        {"a": auction_id, "b": bidder_id, "c": commitment},
    ))


async def insert_bid(session: AsyncSession, data: dict[str, Any]) -> RowMapping:
    result = await session.execute(
        text(
            f"""
            insert into public.bids (auction_id, bidder_id, ciphertext, iv, key_version, commitment,
                                     revision, submitted_at, first_submitted_at)
            values (:auction_id, :bidder_id, :ciphertext, :iv, :key_version, :commitment,
                    1, clock_timestamp(), clock_timestamp())
            returning {_RECEIPT_COLUMNS}
            """
        ),
        data,
    )
    return result.mappings().one()


async def revise_bid(session: AsyncSession, bid_id: UUID, data: dict[str, Any]) -> RowMapping:
    result = await session.execute(
        text(
            f"""
            update public.bids
               set ciphertext = :ciphertext, iv = :iv, key_version = :key_version,
                   commitment = :commitment, revision = revision + 1, submitted_at = clock_timestamp()
             where id = :id
            returning {_RECEIPT_COLUMNS}
            """
        ),
        {"id": bid_id, **data},
    )
    return result.mappings().one()


async def insert_event(
    session: AsyncSession, *, bid_id: UUID, auction_id: UUID, bidder_id: UUID, event: str,
    revision: int, commitment: str, ip_hash: str | None, ua_hash: str | None,
) -> None:
    await session.execute(
        text(
            """
            insert into public.bid_events (bid_id, auction_id, bidder_id, event, revision, commitment, ip_hash, ua_hash)
            values (:bid_id, :auction_id, :bidder_id, :event, :revision, :commitment, :ip, :ua)
            """
        ),
        {"bid_id": bid_id, "auction_id": auction_id, "bidder_id": bidder_id, "event": event,
         "revision": revision, "commitment": commitment, "ip": ip_hash, "ua": ua_hash},
    )


# ---------------------------------------------------------------------------
# Reveal engine (the ONLY place sealed columns are read)
# ---------------------------------------------------------------------------
async def lock_next_closing_auction_with_bids(
    session: AsyncSession, exclude: list[UUID] | None = None
) -> RowMapping | None:
    result = await session.execute(
        text(
            """
            select a.id, a.title, a.starting_price, a.reserve_price, a.currency
            from public.auctions a
            where a.status = 'closing'
              and exists (select 1 from public.bids b where b.auction_id = a.id)
              and a.id <> all(cast(:exclude as uuid[]))
            order by a.end_time
            limit 1
            for update of a skip locked
            """
        ),
        {"exclude": [str(x) for x in (exclude or [])]},
    )
    return result.mappings().one_or_none()


async def load_sealed_for_reveal(session: AsyncSession, auction_id: UUID) -> list[RowMapping]:
    result = await session.execute(
        text(
            """
            select id, bidder_id, ciphertext, iv, key_version, commitment, revision, submitted_at
            from public.bids where auction_id = :a
            order by id
            for update
            """
        ),
        {"a": auction_id},
    )
    return list(result.mappings().all())


async def record_reveal(
    session: AsyncSession, bid_id: UUID, *, amount: int | None, nonce: str | None,
    verified: bool, invalid_reason: str | None,
) -> None:
    await session.execute(
        text(
            """
            update public.bids
               set revealed_amount = :amount, revealed_nonce = :nonce,
                   commitment_verified = :verified, invalid_reason = :reason
             where id = :id
            """
        ),
        {"id": bid_id, "amount": amount, "nonce": nonce, "verified": verified, "reason": invalid_reason},
    )


async def insert_result(session: AsyncSession, data: dict[str, Any]) -> None:
    await session.execute(
        text(
            """
            insert into public.auction_results
              (auction_id, winner_bid_id, winner_id, clearing_price, total_bids, valid_bids,
               reserve_met, commitments_root, outcome)
            values (:auction_id, :winner_bid_id, :winner_id, :clearing_price, :total_bids, :valid_bids,
                    :reserve_met, :commitments_root, :outcome)
            """
        ),
        data,
    )


async def mark_closed(session: AsyncSession, auction_id: UUID) -> None:
    await session.execute(text("update public.auctions set status = 'closed' where id = :id"), {"id": auction_id})


async def insert_notification(session: AsyncSession, user_id: UUID, type_: str, payload: dict) -> None:
    await session.execute(
        text("insert into public.notifications (user_id, type, payload) values (:u, :t, cast(:p as jsonb))"),
        {"u": user_id, "t": type_, "p": json.dumps(payload, default=str)},
    )


# ---------------------------------------------------------------------------
# Results (post-closure only; reveal columns are null before)
# ---------------------------------------------------------------------------
async def get_result(session: AsyncSession, auction_id: UUID) -> RowMapping | None:
    result = await session.execute(
        text(
            """
            select r.*, a.currency, a.status::text as status, a.reserve_price,
                   p.full_name as winner_name, u.email as winner_email,
                   exists (select 1 from public.audit_logs l
                           where l.entity_type = 'auction' and l.entity_id = a.id::text
                             and l.action = 'auction.closed_early') as closed_early
            from public.auction_results r
            join public.auctions a on a.id = r.auction_id
            left join public.profiles p on p.id = r.winner_id
            left join auth.users u on u.id = r.winner_id
            where r.auction_id = :a
            """
        ),
        {"a": auction_id},
    )
    return result.mappings().one_or_none()


async def list_revealed(session: AsyncSession, auction_id: UUID) -> list[RowMapping]:
    result = await session.execute(
        text(
            """
            select b.id, b.bidder_id, p.full_name as bidder_name, u.email as bidder_email,
                   b.commitment, b.revealed_amount,
                   b.revealed_nonce, b.commitment_verified, b.invalid_reason, b.revision, b.submitted_at
            from public.bids b
            left join public.profiles p on p.id = b.bidder_id
            left join auth.users u on u.id = b.bidder_id
            where b.auction_id = :a and b.commitment_verified is not null
            order by b.commitment_verified desc, b.revealed_amount desc nulls last, b.submitted_at, b.id
            """
        ),
        {"a": auction_id},
    )
    return list(result.mappings().all())


async def bidder_ids(session: AsyncSession, auction_id: UUID) -> list[UUID]:
    rows = await session.execute(text("select bidder_id from public.bids where auction_id = :a"), {"a": auction_id})
    return [r[0] for r in rows]
