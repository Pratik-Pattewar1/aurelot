"""Self-service account deletion against the REAL database (rolled back after each test).

A refused call rolls back the test transaction, so each refusal is the last step of its test.
"""

import os
import time
import uuid

import pytest
from sqlalchemy import text
from sqlalchemy.exc import DBAPIError

from app.core.errors import ConflictError, PermissionDeniedError
from app.repositories.profiles import get_profile
from app.services import accounts, lifecycle
from tests.integration.test_bidding_db import auction, bid, close_and_reveal, wait_until_ended
from tests.integration.test_services_db import _user, db  # noqa: F401  (fixture)

pytestmark = [
    pytest.mark.integration,
    pytest.mark.skipif(os.getenv("RUN_DB_TESTS") != "1", reason="set RUN_DB_TESTS=1 to run"),
]


def fresh(method="password", age=10):
    return {"amr": [{"method": method, "timestamp": int(time.time()) - age}]}


class FakeAuth:
    def __init__(self):
        self.deleted = []

    async def delete_user(self, uid):
        self.deleted.append(uid)


class FakeStorage:
    def __init__(self):
        self.removed = []

    async def delete(self, paths):
        self.removed += paths


async def with_identity(db, uid, provider="google"):
    await db.execute(text(
        """insert into auth.identities (provider_id, user_id, identity_data, provider, created_at, updated_at)
           values (:p, :u, '{}'::jsonb, :prov, now(), now())"""), {"p": uuid.uuid4().hex, "u": uid, "prov": provider})
    await db.execute(text(
        """insert into auth.sessions (id, user_id, created_at, updated_at) values (gen_random_uuid(), :u, now(), now())"""),
        {"u": uid})


async def test_account_without_records_is_erased_and_drafts_removed(db):
    admin = await _user(db, "admin")
    draft = await auction(db, admin, status="draft")
    auth, storage = FakeAuth(), FakeStorage()
    assert (await accounts.deletion_preview(db, admin))["outcome"] == "erase"
    assert await accounts.delete_self(db, auth, storage, admin, "admin", fresh()) == {"outcome": "erased"}
    assert auth.deleted == [admin]                       # Supabase admin API removes the auth user + sessions
    assert await db.scalar(text("select count(*) from public.auctions where id=:a"), {"a": draft}) == 0
    assert await db.scalar(text(
        "select metadata->>'outcome' from public.audit_logs where action='account.self_deleted' and entity_id=:u"),
        {"u": str(admin)}) == "erased"


async def test_bidder_with_closed_history_is_anonymised_and_bids_stay_verifiable(db):
    admin, bidder = await _user(db, "admin"), await _user(db)
    await with_identity(db, bidder)
    aid = await auction(db, admin, ends="2 seconds")
    await bid(db, aid, bidder, 25_000)
    await close_and_reveal(db, aid)
    before = (await db.execute(text(
        "select id, commitment, ciphertext, revision from public.bids where bidder_id=:u order by id"), {"u": bidder})).all()
    events_before = await db.scalar(text("select count(*) from public.bid_events where bidder_id=:u"), {"u": bidder})
    await db.execute(text("insert into public.registration_context (user_id, ip_address, geo_status) values (:u, '198.51.100.7', 'ok')"),
                     {"u": bidder})

    preview = await accounts.deletion_preview(db, bidder)
    assert preview["outcome"] == "anonymize" and not preview["blockers"] and preview["wins"] == 1
    auth = FakeAuth()
    assert await accounts.delete_self(db, auth, FakeStorage(), bidder, "bidder", fresh("oauth")) == {"outcome": "anonymized"}
    assert auth.deleted == []                             # tombstone: auth row kept for the restricted foreign keys

    after = (await db.execute(text(
        "select id, commitment, ciphertext, revision from public.bids where bidder_id=:u order by id"), {"u": bidder})).all()
    assert after == before                                # commitments, ciphertext, revisions untouched
    assert await db.scalar(text("select count(*) from public.bid_events where bidder_id=:u"), {"u": bidder}) == events_before
    assert await db.scalar(text("select winner_id from public.auction_results where auction_id=:a"), {"a": aid}) == bidder
    p = (await db.execute(text("select full_name, is_suspended, deleted_at from public.profiles where id=:u"), {"u": bidder})).one()
    assert p[0] == "Deleted account" and p[1] is True and p[2] is not None
    u = (await db.execute(text("select email, encrypted_password, raw_user_meta_data, banned_until from auth.users where id=:u"),
                          {"u": bidder})).one()
    assert u[0] == f"deleted+{bidder}@deleted.invalid" and u[1] == "" and u[2] == {} and u[3].year == 2999
    for table in ("auth.identities", "auth.sessions", "public.registration_context", "public.notifications"):
        assert await db.scalar(text(f"select count(*) from {table} where user_id=:u"), {"u": bidder}) == 0
    assert (await get_profile(db, bidder))["is_deleted"] is True     # every API call with an old token is refused
    chain = (await db.execute(text("select * from public.audit_chain_verify()"))).mappings().one()
    assert chain["first_broken_seq"] is None


async def test_tombstone_cannot_be_restored_or_promoted(db):
    admin, bidder = await _user(db, "admin"), await _user(db)
    aid = await auction(db, admin, ends="2 seconds")
    await bid(db, aid, bidder, 25_000)
    await close_and_reveal(db, aid)
    await accounts.delete_self(db, FakeAuth(), FakeStorage(), bidder, "bidder", fresh())
    with pytest.raises(DBAPIError):
        await db.execute(text("update public.profiles set is_suspended=false where id=:u"), {"u": bidder})


async def test_admin_with_finished_auctions_is_anonymised_auctions_kept(db):
    admin = await _user(db, "admin")
    aid = await auction(db, admin, ends="2 seconds")
    await wait_until_ended(db, aid)
    await lifecycle.run_tick(db)                          # no bids: closes directly
    await accounts.delete_self(db, FakeAuth(), FakeStorage(), admin, "admin", fresh())
    assert await db.scalar(text("select created_by from public.auctions where id=:a"), {"a": aid}) == admin
    assert await db.scalar(text("select status::text from public.auctions where id=:a"), {"a": aid}) == "closed"


async def test_open_bid_blocks_deletion(db):
    admin, bidder = await _user(db, "admin"), await _user(db)
    aid = await auction(db, admin)
    await bid(db, aid, bidder, 25_000)
    assert (await accounts.deletion_preview(db, bidder))["blockers"]
    with pytest.raises(ConflictError) as e:
        await accounts.delete_self(db, FakeAuth(), FakeStorage(), bidder, "bidder", fresh())
    assert e.value.code == "account_deletion_blocked"


async def test_live_auction_blocks_admin_deletion(db):
    admin = await _user(db, "admin")
    await auction(db, admin)
    with pytest.raises(ConflictError):
        await accounts.delete_self(db, FakeAuth(), FakeStorage(), admin, "admin", fresh())


async def test_owner_can_never_be_deleted(db):
    owner = await db.scalar(text("select id from public.profiles where role='owner'"))
    with pytest.raises(PermissionDeniedError) as e:
        await accounts.delete_self(db, FakeAuth(), FakeStorage(), owner, "owner", fresh())
    assert e.value.code == "owner_protected"


async def test_owner_tombstone_blocked_by_database(db):
    with pytest.raises(DBAPIError):
        await db.execute(text("update public.profiles set deleted_at=now(), is_suspended=true where role='owner'"))


@pytest.mark.parametrize("claims", [None, {}, fresh(age=301), fresh("recovery"), fresh("otp")])
async def test_recent_authentication_required(db, claims):
    u = await _user(db)
    with pytest.raises(PermissionDeniedError) as e:
        await accounts.delete_self(db, FakeAuth(), FakeStorage(), u, "bidder", claims)
    assert e.value.code == "reauth_required"


async def test_unverified_email_is_reported_by_profile_lookup(db):
    u = await _user(db)
    assert (await get_profile(db, u))["email_verified"] is False   # fixture rows have no email_confirmed_at
    await db.execute(text("update auth.users set email_confirmed_at=now() where id=:u"), {"u": u})
    assert (await get_profile(db, u))["email_verified"] is True
