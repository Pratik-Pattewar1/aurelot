"""Database-level sealed-bid guards (migration 006) against the REAL database.
Every test runs in a transaction that is rolled back."""

import asyncio
import os
import uuid

import asyncpg
import pytest

from tests.integration.test_database_security import _connect, _create_auth_user
from tests.integration.test_lifecycle_guards import _expect_violation

pytestmark = [
    pytest.mark.integration,
    pytest.mark.skipif(os.getenv("RUN_DB_TESTS") != "1", reason="set RUN_DB_TESTS=1 to run"),
]

SEALED = "'\\x01'::bytea, '\\x02'::bytea, 1"


@pytest.fixture
async def conn():
    c = await _connect()
    tx = c.transaction()
    await tx.start()
    try:
        yield c
    finally:
        await tx.rollback()
        await c.close()


async def _auction(conn, status="live", ends_in="1 day") -> uuid.UUID:
    admin = await _create_auth_user(conn, {"full_name": "A", "account_type": "admin"})
    return await conn.fetchval(
        f"""insert into public.auctions (created_by, title, starting_price, start_time, end_time, status)
            values ($1::uuid, 'Bid guard lot', 100, now() - interval '1 hour', clock_timestamp() + interval '{ends_in}',
                    $2::public.auction_status) returning id""",
        admin, status,
    )


async def _bid(conn, auction_id, bidder=None, commitment="a" * 64) -> uuid.UUID:
    bidder = bidder or await _create_auth_user(conn, {"full_name": "B"})
    return await conn.fetchval(
        f"""insert into public.bids (auction_id, bidder_id, ciphertext, iv, key_version, commitment)
            values ($1, $2::uuid, {SEALED}, $3) returning id""",
        auction_id, bidder, commitment,
    )


async def test_bid_on_live_auction_is_accepted(conn):
    aid = await _auction(conn)
    assert await _bid(conn, aid)


@pytest.mark.parametrize("status", ["draft", "scheduled", "closing", "closed", "cancelled"])
async def test_bid_on_non_live_auction_is_rejected(conn, status):
    aid = await _auction(conn, status)  # inserted directly in the status under test
    bidder = await _create_auth_user(conn, {"full_name": "B"})
    await _expect_violation(
        conn, f"insert into public.bids (auction_id, bidder_id, ciphertext, iv, key_version, commitment) "
              f"values ($1, $2::uuid, {SEALED}, repeat('a', 64))", aid, bidder)


async def test_bid_after_end_time_is_rejected_even_if_status_still_live(conn):
    """The scheduler may not have flipped the status yet: the DB clock still wins."""
    aid = await _auction(conn, ends_in="1 second")
    await asyncio.sleep(1.5)
    assert await conn.fetchval("select status::text from public.auctions where id=$1", aid) == "live"
    bidder = await _create_auth_user(conn, {"full_name": "Late"})
    await _expect_violation(
        conn, f"insert into public.bids (auction_id, bidder_id, ciphertext, iv, key_version, commitment) "
              f"values ($1, $2::uuid, {SEALED}, repeat('a', 64))", aid, bidder)


async def test_revision_must_increment_by_one(conn):
    bid = await _bid(conn, await _auction(conn))
    await conn.execute("update public.bids set commitment=repeat('b',64), revision=2 where id=$1", bid)
    await _expect_violation(conn, "update public.bids set commitment=repeat('c',64), revision=4 where id=$1", bid)
    await _expect_violation(conn, "update public.bids set commitment=repeat('c',64) where id=$1", bid)  # same revision


async def test_identity_columns_are_immutable(conn):
    aid = await _auction(conn)
    bid = await _bid(conn, aid)
    other = await _create_auth_user(conn, {"full_name": "Other"})
    await _expect_violation(conn, "update public.bids set bidder_id=$2::uuid where id=$1", bid, other)


async def test_reveal_rejected_while_live(conn):
    bid = await _bid(conn, await _auction(conn))
    await _expect_violation(conn, "update public.bids set revealed_amount=500, commitment_verified=true where id=$1", bid)


async def test_reveal_allowed_once_while_closing(conn):
    aid = await _auction(conn)
    bid = await _bid(conn, aid)
    await conn.execute("update public.auctions set status='closing' where id=$1", aid)
    await conn.execute("update public.bids set revealed_amount=500, commitment_verified=true where id=$1", bid)
    await _expect_violation(conn, "update public.bids set revealed_amount=999 where id=$1", bid)


async def test_revision_rejected_after_closing(conn):
    aid = await _auction(conn)
    bid = await _bid(conn, aid)
    await conn.execute("update public.auctions set status='closing' where id=$1", aid)
    await _expect_violation(conn, "update public.bids set commitment=repeat('b',64), revision=2 where id=$1", bid)


async def test_bids_cannot_be_deleted(conn):
    bid = await _bid(conn, await _auction(conn))
    await _expect_violation(conn, "delete from public.bids where id=$1", bid)


async def test_one_bid_row_per_bidder(conn):
    aid = await _auction(conn)
    bidder = await _create_auth_user(conn, {"full_name": "Dup"})
    await _bid(conn, aid, bidder)
    with pytest.raises(asyncpg.UniqueViolationError):
        async with conn.transaction():
            await _bid(conn, aid, bidder, "b" * 64)


async def test_revision_limit(conn):
    bid = await _bid(conn, await _auction(conn))
    with pytest.raises(asyncpg.CheckViolationError):
        async with conn.transaction():
            await conn.execute("alter table public.bids disable trigger bids_guard_write")  # isolate the CHECK
            await conn.execute("update public.bids set revision=51 where id=$1", bid)


async def test_results_are_write_once(conn):
    aid = await _auction(conn)
    await conn.execute("update public.auctions set status='closing' where id=$1", aid)
    await conn.execute("insert into public.auction_results (auction_id, total_bids) values ($1, 0)", aid)
    with pytest.raises(asyncpg.InsufficientPrivilegeError):
        async with conn.transaction():
            await conn.execute("update public.auction_results set clearing_price=1 where auction_id=$1", aid)
