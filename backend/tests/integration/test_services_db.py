"""Repositories + services against the REAL database (everything rolled back).

    RUN_DB_TESTS=1 pytest tests/integration -v
"""

import json
import os
import uuid
from datetime import UTC, datetime, timedelta

import pytest
from sqlalchemy import text
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.config import get_settings
from app.core.errors import NotFoundError
from app.db.session import create_engine
from app.repositories.profiles import get_profile
from app.schemas.auction import AuctionCreate
from app.core.config import get_settings as _gs
from app.services import auction_admin as admin_svc, auctions as svc
from app.services.storage import StorageClient

STORAGE = StorageClient(_gs()) if __import__("os").getenv("RUN_DB_TESTS") == "1" else None

pytestmark = [
    pytest.mark.integration,
    pytest.mark.skipif(os.getenv("RUN_DB_TESTS") != "1", reason="set RUN_DB_TESTS=1 to run"),
]


@pytest.fixture
async def db():
    """A session bound to an outer transaction that is always rolled back.
    Service-level commits become SAVEPOINT releases, so nothing persists."""
    engine = create_engine(get_settings())
    async with engine.connect() as conn:
        outer = await conn.begin()
        session = AsyncSession(bind=conn, join_transaction_mode="create_savepoint", expire_on_commit=False)
        try:
            yield session
        finally:
            await session.close()
            await outer.rollback()
    await engine.dispose()


async def _user(session: AsyncSession, role: str = "bidder") -> uuid.UUID:
    uid = uuid.uuid4()
    await session.execute(
        text("""insert into auth.users (id, aud, role, email, raw_user_meta_data, created_at, updated_at)
                values (:id, 'authenticated', 'authenticated', :email, cast(:meta as jsonb), now(), now())"""),
        {"id": uid, "email": f"svc-{uid.hex[:8]}@example.invalid", "meta": json.dumps({"full_name": "T"})},
    )
    if role != "bidder":
        await session.execute(text("update public.profiles set role = cast(:r as public.app_role) where id = :id"),
                              {"r": role, "id": uid})
    return uid


async def _auctions(session: AsyncSession, admin: uuid.UUID) -> dict[str, uuid.UUID]:
    ids = {}
    for status, start, end in [
        ("live", "-1 hour", "1 day"),
        ("scheduled", "1 day", "2 days"),
        ("draft", "1 day", "2 days"),
        ("cancelled", "-2 days", "1 day"),
    ]:
        ids[status] = await session.scalar(
            text(f"""insert into public.auctions (created_by, title, starting_price, reserve_price, start_time, end_time, status)
                     values (:a, :t, 10000, 20000, now() + interval '{start}', now() + interval '{end}',
                             cast(:s as public.auction_status)) returning id"""),
            {"a": admin, "t": f"SVC {status} lot", "s": status},
        )
    return ids


async def test_profile_lookup_returns_role(db):
    admin = await _user(db, "admin")
    profile = await get_profile(db, admin)
    assert profile is not None and profile["role"] == "admin" and profile["is_suspended"] is False


async def test_marketplace_shows_only_published_auctions(db):
    admin = await _user(db, "admin")
    ids = await _auctions(db, admin)
    page = await svc.list_marketplace(db, STORAGE, None, 100, 0)
    mine = {a.id for a in page.items}
    assert ids["live"] in mine and ids["scheduled"] in mine
    assert ids["draft"] not in mine and ids["cancelled"] not in mine
    live = next(a for a in page.items if a.id == ids["live"])
    assert live.bid_count == 0
    assert "reserve_price" not in live.model_dump()


async def test_status_filter(db):
    admin = await _user(db, "admin")
    ids = await _auctions(db, admin)
    page = await svc.list_marketplace(db, STORAGE, "live", 100, 0)
    assert all(a.status == "live" for a in page.items)
    assert ids["live"] in {a.id for a in page.items}


async def test_draft_detail_is_not_found_for_marketplace(db):
    admin = await _user(db, "admin")
    ids = await _auctions(db, admin)
    assert (await svc.get_marketplace_auction(db, STORAGE, ids["live"])).id == ids["live"]
    with pytest.raises(NotFoundError):
        await svc.get_marketplace_auction(db, STORAGE, ids["draft"])
    with pytest.raises(NotFoundError):
        await svc.get_marketplace_auction(db, STORAGE, uuid.uuid4())


async def test_admin_list_includes_drafts_and_reserve(db):
    admin = await _user(db, "admin")
    ids = await _auctions(db, admin)
    page = await admin_svc.list_admin(db, STORAGE, 100, 0)
    by_id = {a.id: a for a in page.items}
    assert ids["draft"] in by_id
    assert by_id[ids["draft"]].reserve_price == 20000


async def test_create_auction_is_atomic_with_audit_log(db):
    admin = await _user(db, "admin")
    now = datetime.now(UTC)
    created = await admin_svc.create_auction(
        db, STORAGE, admin,
        AuctionCreate(title="SVC created lot", starting_price=5000,
                      start_time=now + timedelta(hours=1), end_time=now + timedelta(days=1)),
    )
    assert created.status == "draft" and created.created_by == admin
    audit = await db.scalar(
        text("select count(*) from public.audit_logs where action = 'auction.created' and entity_id = :id"),
        {"id": str(created.id)},
    )
    assert audit == 1
