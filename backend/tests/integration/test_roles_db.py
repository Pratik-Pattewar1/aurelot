"""Role model, per-admin ownership, suspension and registration directory against the REAL
database (every test runs in a transaction that is rolled back)."""

import json
import os
import uuid

import pytest
from sqlalchemy import text
from sqlalchemy.exc import DBAPIError

from app.core.errors import ConflictError, NotFoundError, PermissionDeniedError
from app.schemas.auction import AuctionUpdate, CancelRequest, CloseRequest
from app.services import accounts, auction_admin
from tests.integration.test_bidding_db import CIPHER, auction, bid
from tests.integration.test_services_db import _user, db  # noqa: F401  (fixture)

pytestmark = [
    pytest.mark.integration,
    pytest.mark.skipif(os.getenv("RUN_DB_TESTS") != "1", reason="set RUN_DB_TESTS=1 to run"),
]


async def signup(db, meta: dict) -> str:
    uid = uuid.uuid4()
    await db.execute(text("""insert into auth.users (id, aud, role, email, raw_user_meta_data, created_at, updated_at)
                             values (:id, 'authenticated', 'authenticated', :e, cast(:m as jsonb), now(), now())"""),
                     {"id": uid, "e": f"role-{uid.hex[:8]}@example.invalid", "m": json.dumps(meta)})
    return await db.scalar(text("select role::text from public.profiles where id=:i"), {"i": uid})


async def test_public_signup_yields_only_bidder_or_admin(db):
    assert await signup(db, {"full_name": "U"}) == "bidder"
    assert await signup(db, {"account_type": "admin"}) == "admin"          # self-service admin, no approval
    assert await signup(db, {"account_type": "owner"}) == "bidder"         # never owner
    assert await signup(db, {"role": "owner", "account_type": "superuser"}) == "bidder"


async def test_there_is_exactly_one_owner_and_it_is_protected(db):
    assert await db.scalar(text("select count(*) from public.profiles where role='owner'")) == 1
    other = await _user(db)
    with pytest.raises(DBAPIError):
        async with db.begin_nested():
            await db.execute(text("update public.profiles set role='owner' where id=:i"), {"i": other})
    with pytest.raises(DBAPIError):
        async with db.begin_nested():
            await db.execute(text("update public.profiles set is_suspended=true where role='owner'"))
    with pytest.raises(DBAPIError):
        async with db.begin_nested():
            await db.execute(text("delete from public.profiles where role='owner'"))


async def test_admins_and_suspended_bidders_cannot_hold_bids_at_database_level(db):
    admin, bidder = await _user(db, "admin"), await _user(db)
    aid = await auction(db, admin)
    for who in (admin,):
        with pytest.raises(DBAPIError):
            async with db.begin_nested():
                await db.execute(text("""insert into public.bids (auction_id, bidder_id, commitment, ciphertext, key_version)
                                         values (:a, :b, repeat('a',64), '\\x00', 1)"""), {"a": aid, "b": who})
    await db.execute(text("update public.profiles set is_suspended=true where id=:i"), {"i": bidder})
    with pytest.raises(Exception):
        await bid(db, aid, bidder, 20_000)


async def test_admin_a_cannot_touch_admin_b_auctions(db):
    a, b = await _user(db, "admin"), await _user(db, "admin")
    b_live = await auction(db, b, ends="1 day")
    a_own = await auction(db, a, status="draft")
    ids_a = {x.id for x in (await auction_admin.list_admin(db, None, 100, 0, created_by=a)).items}
    ids_b = {x.id for x in (await auction_admin.list_admin(db, None, 100, 0, created_by=b)).items}
    assert a_own in ids_a and b_live not in ids_a and b_live in ids_b and a_own not in ids_b
    # Every operation on another admin's auction is refused before any write (404: ids cannot be probed).
    # (A refused call rolls back the test transaction, so each runs last-in-line or alone.)
    for call in (
        lambda: auction_admin.get_detail(db, None, b_live, a),
        lambda: auction_admin.update_auction(db, None, a, b_live, AuctionUpdate(version=1, title="Hijacked title")),
    ):
        with pytest.raises(NotFoundError):
            await call()


@pytest.mark.parametrize("op", ["cancel", "close", "delete", "image"])
async def test_each_cross_admin_operation_is_refused(db, op):
    a, b = await _user(db, "admin"), await _user(db, "admin")
    target = await auction(db, b, status="draft" if op == "delete" else "live", ends="1 day")
    call = {
        "cancel": lambda: auction_admin.cancel(db, None, a, target, CancelRequest(version=1, reason="not mine at all")),
        "close": lambda: auction_admin.close_now(db, a, target, CloseRequest(version=1, confirm=True)),
        "delete": lambda: auction_admin.delete_draft(db, None, a, target, 1),
        "image": lambda: auction_admin.delete_image(db, None, a, target, uuid.uuid4()),
    }[op]
    with pytest.raises(NotFoundError):
        await call()


async def test_database_rejects_cross_admin_writes_even_bypassing_the_service(db):
    a, b = await _user(db, "admin"), await _user(db, "admin")
    b_draft = await auction(db, b, status="draft")
    await db.execute(text("select set_config('app.actor_id', :a, true)"), {"a": str(a)})
    for sql in ("update public.auctions set title='x hijack' where id=:i", "delete from public.auctions where id=:i",
                """insert into public.auction_images (auction_id, storage_path, alt_text, is_primary, sort_order, width, height, size_bytes, content_type)
                   values (:i, 'x/y.webp', 'x', true, 0, 10, 10, 10, 'image/webp')"""):
        with pytest.raises(DBAPIError):
            async with db.begin_nested():
                await db.execute(text(sql), {"i": b_draft})
    await db.execute(text("select set_config('app.actor_id', :b, true)"), {"b": str(b)})
    await db.execute(text("update public.auctions set title='Owner edit ok' where id=:i"), {"i": b_draft})  # creator may


async def test_creator_can_delete_a_draft_with_photos(db):
    """Regression (migration 017): the photo rows' cascade must not be refused by the ownership trigger."""
    a = await _user(db, "admin")
    draft = await auction(db, a, status="draft")
    await db.execute(text("""insert into public.auction_images (auction_id, storage_path, alt_text, is_primary, sort_order,
                                                             width, height, size_bytes, content_type)
                             values (:i, 'x/y.webp', 'x', true, 0, 10, 10, 10, 'image/webp')"""), {"i": draft})
    await db.execute(text("select set_config('app.actor_id', :a, true)"), {"a": str(a)})
    await db.execute(text("delete from public.auctions where id=:i"), {"i": draft})
    assert await db.scalar(text("select count(*) from public.auction_images where auction_id=:i"), {"i": draft}) == 0


async def test_system_jobs_without_an_actor_still_work(db):
    admin = await _user(db, "admin")
    aid = await auction(db, admin, ends="1 day")
    await db.execute(text("select set_config('app.actor_id', '', true)"))
    await db.execute(text("update public.auctions set status='closing' where id=:i"), {"i": aid})


async def test_suspend_and_activate_cycle(db, monkeypatch):
    class FakeAuth:
        calls = []

        async def set_banned(self, uid, banned):
            self.calls.append((uid, banned))
    owner = await db.scalar(text("select id from public.profiles where role='owner'"))
    user, admin = await _user(db), await _user(db, "admin")
    auth = FakeAuth()
    await accounts.suspend(db, auth, owner, user, "Repeated abusive messages")
    await accounts.suspend(db, auth, owner, admin, "Fraudulent listings reported")
    row = (await db.execute(text("select is_suspended, suspended_by, suspension_reason from public.profiles where id=:i"),
                            {"i": user})).one()
    assert row[0] and row[1] == owner and row[2] == "Repeated abusive messages"
    with pytest.raises(ConflictError):
        await accounts.suspend(db, auth, owner, user, "again please")
    with pytest.raises(PermissionDeniedError):
        await accounts.suspend(db, auth, owner, owner, "suspend myself")
    await accounts.activate(db, auth, owner, admin)
    assert await db.scalar(text("select role::text from public.profiles where id=:i"), {"i": admin}) == "admin"  # role unchanged
    detail = await accounts.account_detail(db, admin)
    assert [h["action"] for h in detail["status_history"]] == ["activated", "suspended"]
    assert auth.calls == [(user, True), (admin, True), (admin, False)]
    actions = [r[0] for r in (await db.execute(text(
        "select action from public.audit_logs where entity_id in (:u, :a) order by chain_seq"), {"u": str(user), "a": str(admin)})).all()]
    assert actions == ["account.suspended", "account.suspended", "account.activated"]


async def test_directory_filters_and_separation(db):
    user, admin = await _user(db), await _user(db, "admin")
    await db.execute(text("update public.profiles set created_at = now() - interval '45 days' where id=:i"), {"i": user})
    users30 = await accounts.directory(db, "bidder", "30", 200, 0)
    users90 = await accounts.directory(db, "bidder", "90", 200, 0)
    admins7 = await accounts.directory(db, "admin", "7", 200, 0)
    assert all(r["id"] != user for r in users30["items"]) and any(r["id"] == user for r in users90["items"])
    assert any(r["id"] == admin for r in admins7["items"]) and all(r["role"] == "admin" for r in admins7["items"])
    assert users90["total"] == await db.scalar(text(
        "select count(*) from public.profiles where role='bidder' and created_at >= now() - interval '90 days'"))
    stats = await accounts.registration_stats(db, "90")
    assert stats["admins_7d"] >= 1 and stats["users_90d"] >= 1 and stats["daily"]
