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
@pytest.mark.parametrize("table", ["bids", "bid_events", "audit_logs"])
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


async def test_user_cannot_promote_self_to_admin():
    conn = await _connect()
    tx = conn.transaction()
    await tx.start()
    try:
        await _as_role(conn, "authenticated", str(uuid.uuid4()))
        with pytest.raises(asyncpg.InsufficientPrivilegeError):
            await conn.execute("update public.profiles set role = 'admin'")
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
