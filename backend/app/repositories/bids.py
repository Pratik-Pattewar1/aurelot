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

_RECEIPT_COLUMNS = (
    "id, auction_id, bidder_id, revision, commitment, submitted_at, first_submitted_at, "
    "withdrawn_at, withdrawn_revision"
)


async def lock_auction_for_bidding(session: AsyncSession, auction_id: UUID) -> RowMapping | None:
    """Locks the auction row; `is_open` uses the database clock at lock time."""
    result = await session.execute(
        text(
            """
            select id, title, status::text as status, starting_price, end_time, start_time,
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
                   commitment = :commitment, revision = revision + 1, submitted_at = clock_timestamp(),
                   withdrawn_at = null, withdrawn_revision = null  -- a new sealed revision is always active
             where id = :id
            returning {_RECEIPT_COLUMNS}
            """
        ),
        {"id": bid_id, **data},
    )
    return result.mappings().one()


async def mark_withdrawn(session: AsyncSession, bid_id: UUID) -> RowMapping:
    """Withdraw the CURRENT revision. Sealed columns are untouched; the database
    guard re-checks live status, the deadline (database clock) and the account."""
    result = await session.execute(
        text(
            f"""
            update public.bids
               set withdrawn_at = clock_timestamp(), withdrawn_revision = revision
             where id = :id and withdrawn_at is null
            returning {_RECEIPT_COLUMNS}
            """
        ),
        {"id": bid_id},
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
              and exists (select 1 from public.bids b where b.auction_id = a.id and b.withdrawn_at is null)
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
            from public.bids where auction_id = :a and withdrawn_at is null  -- withdrawn bids are never decrypted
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


async def insert_notification(session: AsyncSession, user_id: UUID, type_: str, payload: dict,
                              dedupe_key: str | None = None) -> None:
    """Insert one notification. With a dedupe_key, a second insert for the same user and key
    is silently ignored (unique index from migration 021), so the event is notified once."""
    await session.execute(
        text("""insert into public.notifications (user_id, type, payload, dedupe_key)
                values (:u, :t, cast(:p as jsonb), :k)
                on conflict (user_id, dedupe_key) where dedupe_key is not null do nothing"""),
        {"u": user_id, "t": type_, "p": json.dumps(payload, default=str), "k": dedupe_key},
    )


WITHDRAWN_AT_CLOSE = "auction.ended_withdrawn"
WITHDRAWN_AT_CLOSE_MESSAGE = ("An auction you participated in has closed. "
                              "Your bid was withdrawn before closing and was not considered.")


async def notify_withdrawn_at_close(session: AsyncSession, auction_id: UUID) -> list[UUID]:
    """Neutral notice for bidders whose bid was still withdrawn when the auction closed.

    No outcome, amount or other bidder is mentioned: the withdrawn bid was never decrypted
    or considered. A bidder who re-submitted has withdrawn_at cleared and gets the normal
    result notification instead. Called once, inside the closing transaction; the
    not-exists guard keeps a retried close from notifying twice. Deleted (tombstoned)
    accounts are skipped.
    """
    rows = await session.execute(
        text(
            """
            insert into public.notifications (user_id, type, payload)
            select b.bidder_id, :t,
                   jsonb_build_object('auction_id', a.id::text, 'title', a.title,
                                      'bid_considered', false, 'message', cast(:m as text))
            from public.bids b
            join public.auctions a on a.id = b.auction_id
            join public.profiles p on p.id = b.bidder_id and p.deleted_at is null
            where b.auction_id = :a and b.withdrawn_at is not null
              and not exists (select 1 from public.notifications n
                              where n.user_id = b.bidder_id and n.type = :t
                                and n.payload->>'auction_id' = a.id::text)
            returning user_id
            """
        ),
        {"a": auction_id, "t": WITHDRAWN_AT_CLOSE, "m": WITHDRAWN_AT_CLOSE_MESSAGE},
    )
    return [r[0] for r in rows]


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


# ---------------------------------------------------------------------------
# My Bids (the signed-in bidder's OWN rows only; every query filters bidder_id)
# Never selects ciphertext/iv/nonce. revealed_amount is null until the reveal
# engine runs (database guard) and is additionally gated on status 'closed'.
# ---------------------------------------------------------------------------
_MY_BID_COLUMNS = """
    b.id as bid_id, b.auction_id, b.revision, b.commitment, b.first_submitted_at, b.submitted_at,
    b.withdrawn_at,
    a.title, a.status::text as status, a.category, a.starting_price, a.currency, a.start_time, a.end_time,
    (select i.storage_path from public.auction_images i where i.auction_id = a.id
     order by i.is_primary desc, i.sort_order, i.created_at limit 1) as primary_image_path,
    r.auction_id is not null as has_result, r.outcome, r.clearing_price, r.finalized_at,
    coalesce(r.winner_bid_id = b.id, false) as won,
    case when r.auction_id is not null then b.revealed_amount end as my_amount,
    case when r.auction_id is not null then b.commitment_verified end as my_bid_verified,
    case when r.auction_id is not null and b.commitment_verified then (
      -- Same order as the published results: amount desc, earliest final revision, lowest bid id.
      select count(*) + 1 from public.bids o
      where o.auction_id = b.auction_id and o.commitment_verified
        and (o.revealed_amount > b.revealed_amount
             or (o.revealed_amount = b.revealed_amount
                 and (o.submitted_at < b.submitted_at or (o.submitted_at = b.submitted_at and o.id < b.id))))
    ) end as my_rank
"""

_MY_BID_FROM = """
    from public.bids b
    join public.auctions a on a.id = b.auction_id
    left join public.auction_results r on r.auction_id = b.auction_id and a.status = 'closed'
"""


async def list_mine(session: AsyncSession, bidder_id: UUID, limit: int, offset: int) -> tuple[list[RowMapping], int]:
    rows = await session.execute(
        text(f"""select {_MY_BID_COLUMNS} {_MY_BID_FROM}
                 where b.bidder_id = :u
                 order by b.submitted_at desc, b.id
                 limit :limit offset :offset"""),
        {"u": bidder_id, "limit": limit, "offset": offset},
    )
    total = await session.scalar(text("select count(*) from public.bids where bidder_id = :u"), {"u": bidder_id})
    return list(rows.mappings().all()), int(total or 0)


async def list_my_events(session: AsyncSession, auction_id: UUID, bidder_id: UUID) -> list[RowMapping]:
    """Your own history only: the bidder_id filter comes from the verified token, never the request."""
    result = await session.execute(
        text("""select bid_id, event, revision, commitment, created_at as occurred_at
                from public.bid_events
                where auction_id = :a and bidder_id = :u
                order by id"""),
        {"a": auction_id, "u": bidder_id},
    )
    return list(result.mappings().all())
