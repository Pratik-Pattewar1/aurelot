"""Sealed bidding end-to-end at the service layer against the REAL database,
with a real AES-256-GCM cipher. Everything is rolled back."""

import asyncio
import json
import os
import secrets
import uuid
from datetime import UTC, datetime

import pytest
from sqlalchemy import text

from app.api.deps import CurrentUser
from app.core.bid_crypto import BidCipher, commitments_root, compute_commitment
from app.core.errors import BusinessRuleError, ConflictError, NotFoundError, PermissionDeniedError
from app.schemas.auction import AuctionAdminDetail
from app.schemas.bid import BidSubmit
from app.services import bid_reveal, bidding, lifecycle, results
from tests.integration.test_database_security import _connect
from tests.integration.test_services_db import _user, db  # noqa: F401  (fixture)

pytestmark = [
    pytest.mark.integration,
    pytest.mark.skipif(os.getenv("RUN_DB_TESTS") != "1", reason="set RUN_DB_TESTS=1 to run"),
]

CIPHER = BidCipher({1: os.urandom(32)}, 1)


def as_user(uid, role="bidder") -> CurrentUser:
    return CurrentUser(id=uid, email=None, full_name="T", role=role, created_at=datetime.now(UTC))


def sealed(auction_id, bidder_id, amount):
    nonce = secrets.token_hex(32)
    return BidSubmit(amount=amount, nonce=nonce, commitment=compute_commitment(auction_id, bidder_id, amount, nonce))


async def bid(db, auction_id, uid, amount, payload=None):
    return await bidding.submit_bid(db, CIPHER, as_user(uid), auction_id, payload or sealed(auction_id, uid, amount),
                                    client_ip="203.0.113.9", user_agent="pytest")


async def auction(db, admin, *, status="live", ends="1 day", reserve=None, start=10_000):
    return await db.scalar(text(
        f"""insert into public.auctions (created_by, title, description, category, starting_price, reserve_price,
                                         start_time, end_time, status)
            values (:a, 'Sealed test lot', 'A test lot with a long enough description.', 'Test', :sp, :rp,
                    now() - interval '1 hour', clock_timestamp() + interval '{ends}', cast(:st as public.auction_status))
            returning id"""), {"a": admin, "sp": start, "rp": reserve, "st": status})


async def wait_until_ended(db, auction_id):
    """Wait on the DATABASE clock (the authority), not a fixed sleep."""
    for _ in range(80):
        if await db.scalar(text("select clock_timestamp() >= end_time from public.auctions where id=:a"), {"a": auction_id}):
            return
        await asyncio.sleep(0.25)
    raise AssertionError("auction did not end in time")


async def close_and_reveal(db, auction_id):
    await wait_until_ended(db, auction_id)
    await lifecycle.run_tick(db)
    assert await db.scalar(text("select status::text from public.auctions where id=:a"), {"a": auction_id}) == "closing"
    assert await bid_reveal.finalize_one(db, CIPHER) == auction_id


# --- submission ---------------------------------------------------------------
async def test_submit_and_revise_store_only_ciphertext(db):
    admin, bidder = await _user(db, "admin"), await _user(db)
    aid = await auction(db, admin)
    r1 = await bid(db, aid, bidder, 123_456)
    assert r1.revision == 1 and not r1.duplicate and "amount" not in r1.model_dump()

    row = (await db.execute(text("select ciphertext, revealed_amount, commitment_verified from public.bids where id=:i"),
                            {"i": r1.bid_id})).one()
    assert b"123456" not in bytes(row[0]) and row[1] is None and row[2] is None

    r2 = await bid(db, aid, bidder, 150_000)
    assert r2.revision == 2 and r2.bid_id == r1.bid_id and r2.first_submitted_at == r1.first_submitted_at
    events = (await db.execute(text("select event, revision from public.bid_events where bid_id=:i order by revision"),
                               {"i": r1.bid_id})).all()
    assert [tuple(e) for e in events] == [("submitted", 1), ("revised", 2)]
    fingerprints = await db.scalar(text("select ip_hash from public.bid_events where bid_id=:i limit 1"), {"i": r1.bid_id})
    assert fingerprints and "203.0.113.9" not in fingerprints  # pseudonymised


async def test_audit_and_events_never_contain_amounts(db):
    admin, bidder = await _user(db, "admin"), await _user(db)
    aid = await auction(db, admin)
    await bid(db, aid, bidder, 424_242)
    audit_md = await db.scalar(text("select string_agg(metadata::text, ' ') from public.audit_logs where entity_id=:a"),
                               {"a": str(aid)})
    events = await db.scalar(text("select string_agg(row_to_json(e)::text, ' ') from public.bid_events e where auction_id=:a"),
                             {"a": aid})
    assert "424242" not in audit_md and "424242" not in events


async def test_duplicate_submission_is_idempotent(db):
    admin, bidder = await _user(db, "admin"), await _user(db)
    aid = await auction(db, admin)
    payload = sealed(aid, bidder, 20_000)
    first = await bid(db, aid, bidder, 0, payload)
    again = await bid(db, aid, bidder, 0, payload)
    assert again.duplicate and again.revision == first.revision == 1


async def test_replaying_an_older_revision_is_rejected(db):
    admin, bidder = await _user(db, "admin"), await _user(db)
    aid = await auction(db, admin)
    old = sealed(aid, bidder, 20_000)
    await bid(db, aid, bidder, 0, old)
    await bid(db, aid, bidder, 30_000)
    with pytest.raises(ConflictError) as exc:
        await bid(db, aid, bidder, 0, old)
    assert exc.value.code == "commitment_reused"


async def test_commitment_is_bound_to_the_bidder(db):
    """Bidder B cannot submit a payload computed for bidder A."""
    admin, a, b = await _user(db, "admin"), await _user(db), await _user(db)
    aid = await auction(db, admin)
    with pytest.raises(BusinessRuleError) as exc:
        await bid(db, aid, b, 0, sealed(aid, a, 20_000))
    assert exc.value.code == "commitment_mismatch"


async def test_bid_below_starting_price_rejected(db):
    admin, bidder = await _user(db, "admin"), await _user(db)
    aid = await auction(db, admin, start=10_000)
    with pytest.raises(BusinessRuleError) as exc:
        await bid(db, aid, bidder, 9_999)
    assert exc.value.code == "bid_too_low"


@pytest.mark.parametrize("status, expected", [
    ("scheduled", "bidding_not_open"), ("closing", "bidding_closed"), ("cancelled", "bidding_closed"),
])
async def test_bids_rejected_outside_live(db, status, expected):
    admin, bidder = await _user(db, "admin"), await _user(db)
    aid = await auction(db, admin, status=status)
    with pytest.raises(ConflictError) as exc:
        await bid(db, aid, bidder, 20_000)
    assert exc.value.code == expected


async def test_draft_auction_is_not_found(db):
    admin, bidder = await _user(db, "admin"), await _user(db)
    aid = await auction(db, admin, status="draft")
    with pytest.raises(NotFoundError):
        await bid(db, aid, bidder, 20_000)


async def test_late_bid_rejected_even_before_scheduler_runs(db):
    admin, bidder = await _user(db, "admin"), await _user(db)
    aid = await auction(db, admin, ends="1 second")
    await wait_until_ended(db, aid)
    with pytest.raises(ConflictError) as exc:
        await bid(db, aid, bidder, 20_000)
    assert exc.value.code == "bidding_closed"


async def test_admin_cannot_bid(db):
    admin = await _user(db, "admin")
    aid = await auction(db, admin)
    with pytest.raises(PermissionDeniedError):
        await bidding.submit_bid(db, CIPHER, as_user(admin, "admin"), aid, sealed(aid, admin, 20_000),
                                 client_ip=None, user_agent=None)


async def test_results_and_admin_views_hide_amounts_before_closure(db):
    admin, bidder = await _user(db, "admin"), await _user(db)
    aid = await auction(db, admin)
    await bid(db, aid, bidder, 77_777)
    with pytest.raises(ConflictError):
        await results.public_result(db, as_user(bidder), aid)
    with pytest.raises(ConflictError):
        await results.admin_result(db, aid)
    assert not {"amount", "revealed_amount", "amounts"} & set(AuctionAdminDetail.model_fields)


# --- reveal & winner selection ---------------------------------------------------
async def test_full_reveal_latest_revision_counts_and_tie_break(db):
    admin = await _user(db, "admin")
    a, b, c = await _user(db), await _user(db), await _user(db)
    aid = await auction(db, admin, ends="10 seconds", reserve=65_000)

    await bid(db, aid, a, 50_000)
    await bid(db, aid, a, 70_000)   # A's latest revision: 70,000 (earlier)
    await bid(db, aid, b, 70_000)   # tie, but later
    await bid(db, aid, c, 60_000)
    commitments = [r[0].strip() for r in (await db.execute(text("select commitment from public.bids where auction_id=:a"), {"a": aid}))]

    await close_and_reveal(db, aid)

    res = await results.public_result(db, as_user(b), aid)
    assert res.outcome == "winner" and res.clearing_price == 70_000 and res.total_bids == 3 and res.valid_bids == 3
    assert res.commitments_root == commitments_root(commitments)
    assert [x.amount for x in res.bids] == [70_000, 70_000, 60_000]
    assert sum(x.is_winner for x in res.bids) == 1
    assert res.my_result.rank == 2 and not res.my_result.won
    dumped = json.dumps(res.model_dump(mode="json"))
    assert str(a) not in dumped and str(b) not in dumped and str(c) not in dumped  # anonymised

    for x in res.bids:  # anyone can check each reveal matches its commitment, given the bidder id
        assert x.verified and x.nonce
    adm = await results.admin_result(db, aid)
    assert adm.winner_id == a and adm.bids[0].bidder_id == a

    notes = dict((await db.execute(text("select user_id, type from public.notifications where type like 'auction.%' and payload->>'auction_id'=:a"),
                                   {"a": str(aid)})).all())
    assert notes == {a: "auction.won", b: "auction.ended", c: "auction.ended"}
    assert await db.scalar(text("select status::text from public.auctions where id=:a"), {"a": aid}) == "closed"


async def test_reserve_not_met(db):
    admin, a = await _user(db, "admin"), await _user(db)
    aid = await auction(db, admin, reserve=100_000)
    await db.execute(text("update public.auctions set end_time = clock_timestamp() + interval '2 seconds' where id=:a"), {"a": aid}) \
        if False else None
    aid = await auction(db, admin, ends="2 seconds", reserve=100_000)
    await bid(db, aid, a, 90_000)
    await close_and_reveal(db, aid)
    res = await results.public_result(db, as_user(a), aid)
    assert res.outcome == "reserve_not_met" and res.clearing_price is None and not res.reserve_met
    assert res.bids[0].amount == 90_000 and not res.bids[0].is_winner


async def test_tampered_ciphertext_is_detected_and_excluded(db):
    admin, a, b = await _user(db, "admin"), await _user(db), await _user(db)
    aid = await auction(db, admin, ends="8 seconds")
    await bid(db, aid, a, 90_000)
    await bid(db, aid, b, 50_000)
    # Attacker with DB access copies A's (higher) ciphertext into B's row.
    await db.execute(text("alter table public.bids disable trigger bids_guard_write"))
    await db.execute(text("""update public.bids t set ciphertext = s.ciphertext, iv = s.iv
                             from public.bids s where s.auction_id=:a and s.bidder_id=:src
                               and t.auction_id=:a and t.bidder_id=:dst"""), {"a": aid, "src": a, "dst": b})
    await db.execute(text("alter table public.bids enable trigger bids_guard_write"))

    await close_and_reveal(db, aid)
    adm = await results.admin_result(db, aid)
    tampered = next(x for x in adm.bids if x.bidder_id == b)
    assert not tampered.verified and tampered.invalid_reason == "decryption_failed" and tampered.amount is None
    assert adm.winner_id == a and adm.valid_bids == 1
    flagged = await db.scalar(text("select count(*) from public.audit_logs where action='bid.tamper_detected' and entity_id=:a"),
                              {"a": str(aid)})
    assert flagged == 1


async def test_reveal_is_one_time(db):
    admin, a = await _user(db, "admin"), await _user(db)
    aid = await auction(db, admin, ends="6 seconds")
    await bid(db, aid, a, 90_000)
    await close_and_reveal(db, aid)
    assert await bid_reveal.finalize_one(db, CIPHER) is None  # nothing left to reveal
    assert await db.scalar(text("select count(*) from public.auction_results where auction_id=:a"), {"a": aid}) == 1


# --- concurrency -------------------------------------------------------------------
async def test_bid_lock_blocks_concurrent_writers_on_the_same_auction():
    """Holding the auction row lock (as a bid transaction does) blocks a second
    bid/closure on that auction. Read-only on an existing live auction; rolled back."""
    a, b = await _connect(), await _connect()
    try:
        live_id = await a.fetchval("select id from public.auctions where status='live' limit 1")
        if live_id is None:
            pytest.skip("no live auction available for the lock test")
        ta, tb = a.transaction(), b.transaction()
        await ta.start()
        await tb.start()
        await a.execute("select id from public.auctions where id=$1 for update", live_id)
        # The closing step uses SKIP LOCKED: it must not see the locked auction.
        skipped = await b.fetch("select id from public.auctions where id=$1 for update skip locked", live_id)
        assert skipped == []
        await b.execute("set local lock_timeout = '1200ms'")
        import asyncpg
        with pytest.raises(asyncpg.LockNotAvailableError):
            await b.execute("select id from public.auctions where id=$1 for update", live_id)
        await ta.rollback()
        await tb.rollback()
    finally:
        await a.close()
        await b.close()
