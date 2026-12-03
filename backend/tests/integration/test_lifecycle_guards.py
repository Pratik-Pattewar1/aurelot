"""Database-level lifecycle guards (migration 004) against the REAL database.
Every test runs in a transaction that is rolled back.
"""

import json
import os
import uuid

import asyncpg
import pytest

from tests.integration.test_database_security import _connect

pytestmark = [
    pytest.mark.integration,
    pytest.mark.skipif(os.getenv("RUN_DB_TESTS") != "1", reason="set RUN_DB_TESTS=1 to run"),
]


async def _setup(conn: asyncpg.Connection, status: str) -> uuid.UUID:
    admin = uuid.uuid4()
    await conn.execute(
        """insert into auth.users (id, aud, role, email, raw_user_meta_data, created_at, updated_at)
           values ($1, 'authenticated', 'authenticated', $2, $3::jsonb, now(), now())""",
        admin, f"guard-{admin.hex[:8]}@example.invalid", json.dumps({"full_name": "G", "account_type": "admin"}),
    )
    return await conn.fetchval(
        """insert into public.auctions (created_by, title, starting_price, reserve_price, start_time, end_time, status)
           values ($1, 'Guard lot', 1000, 2000, now() - interval '1 hour', now() + interval '1 day',
                   $2::public.auction_status) returning id""",
        admin, status,
    )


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


async def _expect_violation(conn: asyncpg.Connection, sql: str, *args) -> None:
    # The error must propagate THROUGH the savepoint so it rolls back to it,
    # leaving the outer transaction usable.
    with pytest.raises(asyncpg.CheckViolationError):
        async with conn.transaction():
            await conn.execute(sql, *args)


@pytest.mark.parametrize(
    "frm, to",
    [("draft", "closed"), ("draft", "closing"), ("scheduled", "closed"), ("live", "draft"),
     ("live", "scheduled"), ("live", "closed"), ("closing", "live"), ("closed", "live"),
     ("cancelled", "draft")],
)
async def test_invalid_transitions_are_rejected(conn, frm, to):
    aid = await _setup(conn, frm)
    await _expect_violation(conn, "update public.auctions set status = $2::public.auction_status where id = $1", aid, to)


@pytest.mark.parametrize(
    "frm, to",
    [("draft", "scheduled"), ("draft", "live"), ("draft", "cancelled"), ("scheduled", "draft"),
     ("scheduled", "live"), ("scheduled", "cancelled"), ("live", "closing"), ("live", "cancelled"),
     ("closing", "closed")],
)
async def test_valid_transitions_are_allowed(conn, frm, to):
    aid = await _setup(conn, frm)
    await conn.execute("update public.auctions set status = $2::public.auction_status where id = $1", aid, to)
    assert await conn.fetchval("select status::text from public.auctions where id = $1", aid) == to


@pytest.mark.parametrize(
    "column_sql",
    ["title = 'Changed'", "starting_price = 5", "reserve_price = 9999",
     "end_time = end_time + interval '1 day'", "start_time = start_time - interval '1 hour'"],
)
async def test_live_auction_terms_are_frozen(conn, column_sql):
    aid = await _setup(conn, "live")
    await _expect_violation(conn, f"update public.auctions set {column_sql} where id = $1", aid)


async def test_live_auction_description_is_still_editable(conn):
    aid = await _setup(conn, "live")
    await conn.execute("update public.auctions set description = 'Updated details' where id = $1", aid)


@pytest.mark.parametrize("status", ["closed", "cancelled"])
async def test_finished_auctions_are_immutable(conn, status):
    aid = await _setup(conn, "closing" if status == "closed" else "draft")
    await conn.execute("update public.auctions set status = $2::public.auction_status where id = $1", aid, status)
    await _expect_violation(conn, "update public.auctions set description = 'x' where id = $1", aid)


async def test_version_increments_on_every_update(conn):
    aid = await _setup(conn, "draft")
    await conn.execute("update public.auctions set description = 'a' where id = $1", aid)
    await conn.execute("update public.auctions set description = 'b' where id = $1", aid)
    assert await conn.fetchval("select version from public.auctions where id = $1", aid) == 3


@pytest.mark.parametrize("status", ["scheduled", "live"])
async def test_only_drafts_can_be_deleted(conn, status):
    aid = await _setup(conn, status)
    await _expect_violation(conn, "delete from public.auctions where id = $1", aid)


async def test_draft_can_be_deleted(conn):
    aid = await _setup(conn, "draft")
    await conn.execute("delete from public.auctions where id = $1", aid)
    assert await conn.fetchval("select count(*) from public.auctions where id = $1", aid) == 0
