"""Tamper-evident audit chain (migration 007) against the REAL database.
All changes are rolled back; the real audit log is never modified."""

import os

import asyncpg
import pytest

from tests.integration.test_database_security import _connect

pytestmark = [
    pytest.mark.integration,
    pytest.mark.skipif(os.getenv("RUN_DB_TESTS") != "1", reason="set RUN_DB_TESTS=1 to run"),
]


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


async def _append(conn, action="test.chain"):
    return await conn.fetchrow(
        "insert into public.audit_logs (action, entity_type, metadata) values ($1, 'test', '{\"k\": 1}') "
        "returning chain_seq, prev_hash, hash", action)


async def _verify(conn):
    return await conn.fetchrow("select * from public.audit_chain_verify()")


async def test_existing_chain_is_intact(conn):
    assert (await _verify(conn))["first_broken_seq"] is None


async def test_appends_link_to_previous_head(conn):
    head = await _verify(conn)
    a = await _append(conn)
    b = await _append(conn)
    assert a["prev_hash"] == head["head_hash"]
    assert b["chain_seq"] == a["chain_seq"] + 1 and b["prev_hash"] == a["hash"]
    assert (await _verify(conn))["first_broken_seq"] is None


async def test_caller_cannot_forge_chain_fields(conn):
    row = await conn.fetchrow(
        "insert into public.audit_logs (action, entity_type, chain_seq, prev_hash, hash) "
        "values ('test.forge', 'test', 999999, repeat('0',64), repeat('f',64)) returning chain_seq, hash")
    assert row["chain_seq"] != 999999 and row["hash"] != "f" * 64
    assert (await _verify(conn))["first_broken_seq"] is None


async def test_edited_row_is_detected(conn):
    target = await _append(conn, "test.original")
    await _append(conn)
    await conn.execute("alter table public.audit_logs disable trigger audit_logs_append_only")  # simulate an attacker
    await conn.execute("update public.audit_logs set metadata = '{\"k\": 2}' where chain_seq = $1", target["chain_seq"])
    assert (await _verify(conn))["first_broken_seq"] == target["chain_seq"]


async def test_deleted_row_is_detected(conn):
    first = await _append(conn)
    gone = await _append(conn)
    await _append(conn)
    await conn.execute("alter table public.audit_logs disable trigger audit_logs_append_only")
    await conn.execute("delete from public.audit_logs where chain_seq = $1", gone["chain_seq"])
    broken = (await _verify(conn))["first_broken_seq"]
    assert broken is not None and broken > first["chain_seq"]


async def test_appends_are_serialised_across_transactions():
    """A second writer blocks until the first transaction ends (strict chain order)."""
    a, b = await _connect(), await _connect()
    ta, tb = a.transaction(), b.transaction()
    await ta.start()
    await tb.start()
    try:
        await _append(a)
        await b.execute("set local statement_timeout = '1500ms'")
        with pytest.raises(asyncpg.QueryCanceledError):
            await _append(b)  # waits on A's advisory lock
    finally:
        await ta.rollback()
        await tb.rollback()
        await a.close()
        await b.close()


async def test_clients_cannot_call_chain_functions(conn):
    await conn.execute("set local role authenticated")
    with pytest.raises(asyncpg.InsufficientPrivilegeError):
        await conn.fetch("select * from public.audit_chain_verify()")
