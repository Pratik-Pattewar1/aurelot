"""Verify Row Level Security against the REAL Supabase database.

    RUN_DB_TESTS=1 pytest tests/integration -v

Each test impersonates a client role (`anon` / `authenticated`) inside a
transaction that is always rolled back, so nothing is persisted.
"""

import json
import os
import uuid

import asyncpg
import pytest

pytestmark = [
    pytest.mark.integration,
    pytest.mark.skipif(os.getenv("RUN_DB_TESTS") != "1", reason="set RUN_DB_TESTS=1 to run"),
]


async def _connect() -> asyncpg.Connection:
    from app.core.config import get_settings

    url = get_settings().database_url.get_secret_value().replace(
        "postgresql+asyncpg://", "postgresql://", 1
    )
    return await asyncpg.connect(url, ssl="require", timeout=15)


async def _as_role(conn: asyncpg.Connection, role: str, user_id: str | None = None) -> None:
    claims = {"role": role, **({"sub": user_id} if user_id else {})}
    await conn.execute("select set_config('request.jwt.claims', $1, true)", json.dumps(claims))
    await conn.execute(f"set local role {role}")


@pytest.mark.parametrize("role", ["anon", "authenticated"])
@pytest.mark.parametrize("table", ["bids", "bid_events", "audit_logs", "page_views", "ai_usage",
                                   "email_outbox", "email_suppressions", "email_templates_map"])
async def test_confidential_tables_are_unreadable_by_clients(role, table):
    conn = await _connect()
    tx = conn.transaction()
    await tx.start()
    try:
        await _as_role(conn, role, str(uuid.uuid4()) if role == "authenticated" else None)
        with pytest.raises(asyncpg.InsufficientPrivilegeError):
            await conn.fetch(f"select * from public.{table} limit 1")
    finally:
        await tx.rollback()
        await conn.close()


async def test_anon_cannot_read_auctions():
    conn = await _connect()
    tx = conn.transaction()
    await tx.start()
    try:
        await _as_role(conn, "anon")
        with pytest.raises(asyncpg.InsufficientPrivilegeError):
            await conn.fetch("select id from public.auctions limit 1")
    finally:
        await tx.rollback()
        await conn.close()


async def test_authenticated_sees_no_drafts_and_no_reserve_price():
    conn = await _connect()
    tx = conn.transaction()
    await tx.start()
    try:
        await _as_role(conn, "authenticated", str(uuid.uuid4()))
        drafts = await conn.fetchval("select count(*) from public.auctions where status = 'draft'")
        assert drafts == 0
        with pytest.raises(asyncpg.InsufficientPrivilegeError):
            await conn.fetch("select reserve_price from public.auctions limit 1")
    finally:
        await tx.rollback()
        await conn.close()


@pytest.mark.parametrize("role", ["anon", "authenticated"])
async def test_demo_catalog_marker_is_not_readable_by_clients(role):
    """Migration 014 adds auctions.catalog_key without a grant: browser roles cannot read it."""
    conn = await _connect()
    tx = conn.transaction()
    await tx.start()
    try:
        await _as_role(conn, role, str(uuid.uuid4()))
        with pytest.raises(asyncpg.InsufficientPrivilegeError):
            await conn.fetch("select catalog_key from public.auctions limit 1")
    finally:
        await tx.rollback()
        await conn.close()


@pytest.mark.parametrize("target", ["admin", "owner"])
async def test_user_cannot_promote_self(target):
    conn = await _connect()
    tx = conn.transaction()
    await tx.start()
    try:
        await _as_role(conn, "authenticated", str(uuid.uuid4()))
        with pytest.raises(asyncpg.InsufficientPrivilegeError):
            await conn.execute(f"update public.profiles set role = '{target}'")
    finally:
        await tx.rollback()
        await conn.close()


async def test_audit_log_is_append_only():
    conn = await _connect()
    tx = conn.transaction()
    await tx.start()
    try:
        await conn.execute(
            "insert into public.audit_logs (action, entity_type) values ('test.event', 'test')"
        )
        with pytest.raises(asyncpg.InsufficientPrivilegeError):
            await conn.execute("update public.audit_logs set action = 'tampered'")
        # The trigger aborts the transaction; nothing persists after rollback.
    finally:
        await tx.rollback()
        await conn.close()


# ---------------------------------------------------------------------------
# Data-driven tests: create real rows inside a transaction, then roll back.
# ---------------------------------------------------------------------------
async def _create_auth_user(conn: asyncpg.Connection, metadata: dict) -> str:
    """Insert a minimal auth.users row; the 002 trigger provisions the profile."""
    user_id = str(uuid.uuid4())
    await conn.execute(
        """
        insert into auth.users (id, aud, role, email, raw_user_meta_data, created_at, updated_at)
        values ($1::uuid, 'authenticated', 'authenticated', $2, $3::jsonb, now(), now())
        """,
        user_id, f"rls-test-{user_id[:8]}@example.invalid", json.dumps(metadata),
    )
    return user_id


async def test_signup_trigger_ignores_role_in_user_metadata():
    conn = await _connect()
    tx = conn.transaction()
    await tx.start()
    try:
        uid = await _create_auth_user(conn, {"full_name": "Mallory", "role": "admin"})
        row = await conn.fetchrow("select role::text, full_name from public.profiles where id = $1", uuid.UUID(uid))
        assert row is not None, "profile was not auto-provisioned"
        assert row["role"] == "bidder"
        assert row["full_name"] == "Mallory"
    finally:
        await tx.rollback()
        await conn.close()


async def test_users_see_only_their_own_profile():
    conn = await _connect()
    tx = conn.transaction()
    await tx.start()
    try:
        alice = await _create_auth_user(conn, {"full_name": "Alice"})
        await _create_auth_user(conn, {"full_name": "Bob"})
        await _as_role(conn, "authenticated", alice)
        rows = await conn.fetch("select id from public.profiles")
        assert [str(r["id"]) for r in rows] == [alice]
    finally:
        await tx.rollback()
        await conn.close()


async def test_bidder_view_hides_drafts_with_real_rows():
    conn = await _connect()
    tx = conn.transaction()
    await tx.start()
    try:
        admin = await _create_auth_user(conn, {"full_name": "Admin", "account_type": "admin"})
        bidder = await _create_auth_user(conn, {"full_name": "Bidder"})
        await conn.execute("update public.profiles set role = 'admin' where id = $1::uuid", admin)
        await conn.execute(
            """
            insert into public.auctions (created_by, title, starting_price, reserve_price, start_time, end_time, status)
            values ($1::uuid, 'RLS live lot',  1000, 5000, now() - interval '1 hour', now() + interval '1 day', 'live'),
                   ($1::uuid, 'RLS draft lot', 1000, null, now() + interval '1 day', now() + interval '2 days', 'draft')
            """,
            admin,
        )
        await _as_role(conn, "authenticated", bidder)
        titles = {r["title"] for r in await conn.fetch("select title from public.auctions where title like 'RLS %'")}
        assert titles == {"RLS live lot"}
    finally:
        await tx.rollback()
        await conn.close()


async def test_user_with_audit_history_can_be_deleted_and_audit_keeps_actor():
    """Regression (migration 005): append-only audit_logs must not block account deletion."""
    conn = await _connect()
    tx = conn.transaction()
    await tx.start()
    try:
        uid = await _create_auth_user(conn, {"full_name": "Departing admin"})
        await conn.execute(
            "insert into public.audit_logs (actor_id, action, entity_type) values ($1::uuid, 'test.action', 'test')", uid
        )
        await conn.execute("delete from auth.users where id = $1::uuid", uid)
        kept = await conn.fetchval("select count(*) from public.audit_logs where actor_id = $1::uuid", uid)
        assert kept == 1
    finally:
        await tx.rollback()
        await conn.close()


async def test_realtime_publication_is_exactly_the_safe_tables():
    conn = await _connect()
    try:
        tables = {r[0] for r in await conn.fetch(
            "select tablename from pg_publication_tables where pubname = 'supabase_realtime'")}
        assert tables == {"notifications", "auction_events"}
        assert "bids" not in tables and "bid_events" not in tables and "auctions" not in tables
    finally:
        await conn.close()


async def test_anon_reads_zero_rows_from_realtime_tables():
    conn = await _connect()
    tx = conn.transaction()
    await tx.start()
    try:
        uid = await _create_auth_user(conn, {"full_name": "R"})
        await conn.execute("insert into public.notifications (user_id, type) values ($1::uuid, 'test')", uid)
        await _as_role(conn, "anon")
        assert await conn.fetchval("select count(*) from public.notifications") == 0
        assert await conn.fetchval("select count(*) from public.auction_events") == 0
    finally:
        await tx.rollback()
        await conn.close()


async def test_auction_events_never_describe_drafts():
    conn = await _connect()
    tx = conn.transaction()
    await tx.start()
    try:
        admin = await _create_auth_user(conn, {"full_name": "A", "account_type": "admin"})
        aid = await conn.fetchval(
            """insert into public.auctions (created_by, title, starting_price, start_time, end_time, status)
               values ($1::uuid, 'Draft only', 100, now(), now() + interval '1 day', 'draft') returning id""", admin)
        await conn.execute("update public.auctions set status='cancelled' where id=$1", aid)  # draft -> cancelled
        assert await conn.fetchval("select count(*) from public.auction_events where auction_id=$1", aid) == 0
    finally:
        await tx.rollback()
        await conn.close()
