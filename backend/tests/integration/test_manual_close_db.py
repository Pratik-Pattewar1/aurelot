"""Manual early closure (admin "Close Auction") against the REAL database.

Proves it reuses the scheduler pipeline: the same row lock, the same reveal engine,
the same deterministic tie-break, and that admin results stay unavailable until
verified closure. Everything is rolled back."""

import os

import pytest
from sqlalchemy import text

from app.core.errors import BusinessRuleError, ConflictError
from app.schemas.auction import CloseRequest
from app.services import auction_admin, bid_reveal, lifecycle, results
from tests.integration.test_bidding_db import CIPHER, auction, bid
from tests.integration.test_services_db import _user, db  # noqa: F401  (fixture)

pytestmark = [
    pytest.mark.integration,
    pytest.mark.skipif(os.getenv("RUN_DB_TESTS") != "1", reason="set RUN_DB_TESTS=1 to run"),
]


async def version(db, aid):
    return await db.scalar(text("select version from public.auctions where id=:a"), {"a": aid})


async def status(db, aid):
    return await db.scalar(text("select status::text from public.auctions where id=:a"), {"a": aid})


async def close(db, admin, aid, confirm=True):
    """Exactly what POST /admin/auctions/{id}/close does, on the test session:
    step 1 (lock + live->closing) then step 2 (lifecycle.close_auction_now's pipeline)."""
    await auction_admin.close_now(db, admin, aid, CloseRequest(version=await version(db, aid), confirm=confirm))
    await lifecycle.run_tick(db)
    while await bid_reveal.finalize_one(db, CIPHER) is not None:
        pass


async def test_close_live_auction_reveals_and_picks_winner(db):
    admin, a, b = await _user(db, "admin"), await _user(db), await _user(db)
    aid = await auction(db, admin, ends="1 day", reserve=50_000)
    await bid(db, aid, a, 60_000)
    await bid(db, aid, b, 40_000)
    await bid(db, aid, b, 70_000)  # revision 2

    with pytest.raises(ConflictError):  # admins cannot see results (or amounts) while live
        await results.admin_result(db, aid)

    await close(db, admin, aid)
    assert await status(db, aid) == "closed"

    r = await results.admin_result(db, aid)
    assert r.outcome == "winner" and r.winner_id == b and r.clearing_price == 70_000
    s = r.summary
    assert (s.unique_bidders, s.valid_bids, s.total_submissions, s.total_revisions) == (2, 2, 3, 1)
    assert (s.highest_valid_bid, s.second_highest_valid_bid, s.winning_bid) == (70_000, 60_000, 70_000)
    assert s.reserve_price == 50_000 and s.reserve_met and s.closed_early_by_admin
    assert all(x.verified for x in r.bids)

    kinds = dict((await db.execute(text(
        "select user_id, type from public.notifications where type like 'auction.%' and payload->>'auction_id' = :a"), {"a": str(aid)})).all())
    assert kinds == {b: "auction.won", a: "auction.ended"}
    audit = [x[0] for x in (await db.execute(text(
        "select action from public.audit_logs where entity_id=:a order by chain_seq"), {"a": str(aid)})).all()]
    assert "auction.closed_early" in audit and audit[-1] == "auction.closed"


async def test_bids_are_rejected_after_manual_close(db):
    admin, a = await _user(db, "admin"), await _user(db)
    aid = await auction(db, admin, ends="1 day")
    await bid(db, aid, a, 30_000)
    await auction_admin.close_now(db, admin, aid, CloseRequest(version=await version(db, aid), confirm=True))
    with pytest.raises((ConflictError, BusinessRuleError)):
        await bid(db, aid, a, 90_000)


async def test_tie_uses_earliest_final_submission(db):
    admin, first, second = await _user(db, "admin"), await _user(db), await _user(db)
    aid = await auction(db, admin, ends="1 day")
    await bid(db, aid, first, 55_000)
    await bid(db, aid, second, 55_000)
    await close(db, admin, aid)
    r = await results.admin_result(db, aid)
    assert r.winner_id == first and r.clearing_price == 55_000


async def test_reserve_not_met_and_no_bids_close_without_winner(db):
    admin, a = await _user(db, "admin"), await _user(db)
    low = await auction(db, admin, ends="1 day", reserve=500_000)
    await bid(db, low, a, 20_000)
    await close(db, admin, low)
    r = await results.admin_result(db, low)
    assert r.outcome == "reserve_not_met" and r.winner_id is None and not r.summary.reserve_met

    empty = await auction(db, admin, ends="1 day")
    await close(db, admin, empty)
    assert await status(db, empty) == "closed"
    assert await db.scalar(text("select winner_id from public.auction_results where auction_id=:a"), {"a": empty}) is None


async def test_close_is_idempotent_and_only_for_live_auctions(db):
    admin = await _user(db, "admin")
    aid = await auction(db, admin, ends="1 day")
    await close(db, admin, aid)
    with pytest.raises(ConflictError):  # already closed: a second click changes nothing
        await close(db, admin, aid)

    sched = await auction(db, admin, status="scheduled", ends="2 days")
    with pytest.raises(ConflictError):
        await close(db, admin, sched)

    live = await auction(db, admin, ends="1 day")
    with pytest.raises(BusinessRuleError):  # explicit confirmation required
        await auction_admin.close_now(db, admin, live, CloseRequest(version=await version(db, live), confirm=False))
    assert await status(db, live) == "live"


async def test_cancel_never_announces_a_winner(db):
    from app.schemas.auction import CancelRequest
    admin, a = await _user(db, "admin"), await _user(db)
    aid = await auction(db, admin, ends="1 day")
    await bid(db, aid, a, 80_000)
    await auction_admin.cancel(db, _NoStorage(), admin, aid, CancelRequest(version=await version(db, aid), reason="Item withdrawn"))
    assert await status(db, aid) == "cancelled"
    assert await db.scalar(text("select count(*) from public.auction_results where auction_id=:a"), {"a": aid}) == 0
    assert await db.scalar(text("select count(*) from public.notifications where type='auction.won' and payload->>'auction_id'=:a"),
                           {"a": str(aid)}) == 0
    with pytest.raises(ConflictError):
        await results.admin_result(db, aid)


class _NoStorage:
    def public_url(self, path):
        return f"https://example.invalid/{path}"
