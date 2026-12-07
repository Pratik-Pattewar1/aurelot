"""Bid withdrawal, re-submission, My Bids, categories and public detail against a
REAL database (migration 020). Everything runs in a transaction that is rolled back.

Run ONLY against an isolated test database or local Supabase, never production:
    RUN_DB_TESTS=1 pytest tests/integration/test_withdrawal_db.py
"""

import asyncio
import os

import pytest
from sqlalchemy import text

from app.core.bid_crypto import commitments_root
from app.core.errors import ConflictError, NotFoundError, PermissionDeniedError
from app.repositories import bids as bids_repo
from app.services import accounts, auctions as auction_service, bidding, lifecycle, my_bids, results
from tests.integration.test_bid_guards import _auction as raw_auction, _bid as raw_bid, conn  # noqa: F401
from tests.integration.test_bidding_db import (
    CIPHER, as_user, auction, bid, close_and_reveal, sealed, wait_until_ended,
)
from tests.integration.test_database_security import _create_auth_user
from tests.integration.test_lifecycle_guards import _expect_violation
from tests.integration.test_services_db import _user, db  # noqa: F401  (fixture)

pytestmark = [
    pytest.mark.integration,
    pytest.mark.skipif(os.getenv("RUN_DB_TESTS") != "1", reason="set RUN_DB_TESTS=1 to run"),
]


class _Storage:
    def public_url(self, path):
        return f"https://storage.invalid/{path}"


async def withdraw(db, auction_id, uid, role="bidder"):
    return await bidding.withdraw_bid(db, CIPHER, as_user(uid, role), auction_id,
                                      client_ip="203.0.113.9", user_agent="pytest")


# --- database guard (raw SQL, bypassing the API) ---------------------------------
async def test_db_allows_withdrawing_the_current_revision_while_live(conn):
    bid_id = await raw_bid(conn, await raw_auction(conn))
    await conn.execute("update public.bids set withdrawn_at=clock_timestamp(), withdrawn_revision=revision where id=$1",
                       bid_id)
    assert await conn.fetchval("select withdrawn_revision from public.bids where id=$1", bid_id) == 1


async def test_db_rejects_withdrawal_after_deadline_even_if_still_live(conn):
    aid = await raw_auction(conn, ends_in="2 seconds")
    bid_id = await raw_bid(conn, aid)
    await asyncio.sleep(2.5)
    await _expect_violation(
        conn, "update public.bids set withdrawn_at=clock_timestamp(), withdrawn_revision=revision where id=$1", bid_id)


@pytest.mark.parametrize("status", ["closing", "closed", "cancelled"])
async def test_db_rejects_withdrawal_outside_live(conn, status):
    aid = await raw_auction(conn)
    bid_id = await raw_bid(conn, aid)
    await conn.execute(f"update public.auctions set status='{'closing' if status == 'closed' else status}' where id=$1", aid)
    if status == "closed":
        await conn.execute("insert into public.auction_results (auction_id, total_bids) values ($1, 0)", aid)
        await conn.execute("update public.auctions set status='closed' where id=$1", aid)
    await _expect_violation(
        conn, "update public.bids set withdrawn_at=clock_timestamp(), withdrawn_revision=revision where id=$1", bid_id)


async def test_db_rejects_withdrawing_a_non_current_revision(conn):
    bid_id = await raw_bid(conn, await raw_auction(conn))
    await conn.execute("update public.bids set commitment=repeat('b',64), revision=2 where id=$1", bid_id)
    await _expect_violation(
        conn, "update public.bids set withdrawn_at=clock_timestamp(), withdrawn_revision=1 where id=$1", bid_id)


async def test_db_withdrawal_can_only_be_cleared_by_a_new_revision(conn):
    bid_id = await raw_bid(conn, await raw_auction(conn))
    await conn.execute("update public.bids set withdrawn_at=clock_timestamp(), withdrawn_revision=revision where id=$1",
                       bid_id)
    await _expect_violation(conn, "update public.bids set withdrawn_at=null, withdrawn_revision=null where id=$1", bid_id)
    # A new sealed revision that stays withdrawn is refused...
    await _expect_violation(conn, "update public.bids set commitment=repeat('c',64), revision=2, "
                                  "withdrawn_revision=2 where id=$1", bid_id)
    # ...a new sealed revision that clears the withdrawal is accepted.
    await conn.execute("update public.bids set commitment=repeat('c',64), revision=2, withdrawn_at=null, "
                       "withdrawn_revision=null where id=$1", bid_id)


async def test_db_rejects_a_bid_inserted_as_withdrawn(conn):
    aid = await raw_auction(conn)
    bidder = await _create_auth_user(conn, {"full_name": "W"})
    await _expect_violation(
        conn, "insert into public.bids (auction_id, bidder_id, ciphertext, iv, key_version, commitment, "
              "withdrawn_at, withdrawn_revision) values ($1, $2::uuid, '\\x01'::bytea, '\\x02'::bytea, 1, "
              "repeat('a', 64), now(), 1)", aid, bidder)


async def test_db_never_reveals_a_withdrawn_bid(conn):
    aid = await raw_auction(conn)
    bid_id = await raw_bid(conn, aid)
    await conn.execute("update public.bids set withdrawn_at=clock_timestamp(), withdrawn_revision=revision where id=$1",
                       bid_id)
    await conn.execute("update public.auctions set status='closing' where id=$1", aid)
    await _expect_violation(conn, "update public.bids set revealed_amount=500, commitment_verified=true where id=$1",
                            bid_id)


async def test_db_withdrawn_bid_still_cannot_be_deleted(conn):
    bid_id = await raw_bid(conn, await raw_auction(conn))
    await conn.execute("update public.bids set withdrawn_at=clock_timestamp(), withdrawn_revision=revision where id=$1",
                       bid_id)
    await _expect_violation(conn, "delete from public.bids where id=$1", bid_id)


async def test_db_bid_events_accept_new_types_and_stay_append_only(conn):
    import asyncpg
    aid = await raw_auction(conn)
    bidder = await _create_auth_user(conn, {"full_name": "E"})
    bid_id = await raw_bid(conn, aid, bidder)
    for event in ("withdrawn", "resubmitted"):
        await conn.execute("insert into public.bid_events (bid_id, auction_id, bidder_id, event, revision, commitment) "
                           "values ($1, $2, $3::uuid, $4, 1, repeat('a', 64))", bid_id, aid, bidder, event)
    await _expect_violation(conn, "insert into public.bid_events (bid_id, auction_id, bidder_id, event, revision, "
                                  "commitment) values ($1, $2, $3::uuid, 'deleted', 1, repeat('a', 64))",
                            bid_id, aid, bidder)
    with pytest.raises(asyncpg.PostgresError):
        async with conn.transaction():
            await conn.execute("update public.bid_events set event='submitted' where bid_id=$1", bid_id)


# --- service level ------------------------------------------------------------------
async def test_withdraw_marks_row_appends_event_and_audit_without_amount(db):
    admin, bidder = await _user(db, "admin"), await _user(db)
    aid = await auction(db, admin)
    r1 = await bid(db, aid, bidder, 424_242)
    w = await withdraw(db, aid, bidder)
    assert w.bid_id == r1.bid_id and w.withdrawn_revision == 1 and w.commitment == r1.commitment

    row = (await db.execute(text("select withdrawn_at, withdrawn_revision, commitment, revision from public.bids "
                                 "where id=:i"), {"i": r1.bid_id})).one()
    assert row[0] is not None and row[1] == 1 and row[2].strip() == r1.commitment and row[3] == 1
    events = (await db.execute(text("select event, revision from public.bid_events where bid_id=:i order by id"),
                               {"i": r1.bid_id})).all()
    assert [tuple(e) for e in events] == [("submitted", 1), ("withdrawn", 1)]
    audit_md = await db.scalar(text("select string_agg(action || ' ' || metadata::text, ' | ') from public.audit_logs "
                                    "where entity_id=:a"), {"a": str(aid)})
    assert "bid.withdrawn" in audit_md and "424242" not in audit_md
    assert (await db.scalar(text("select first_broken_seq from public.audit_chain_verify()"))) is None


async def test_other_bidder_admin_and_duplicate_withdrawals_are_refused(db):
    admin, a, b = await _user(db, "admin"), await _user(db), await _user(db)
    aid = await auction(db, admin)
    await bid(db, aid, a, 20_000)
    with pytest.raises(NotFoundError):
        await withdraw(db, aid, b)
    with pytest.raises(PermissionDeniedError):
        await withdraw(db, aid, admin, role="admin")
    await withdraw(db, aid, a)
    with pytest.raises(ConflictError) as exc:
        await withdraw(db, aid, a)
    assert exc.value.code == "already_withdrawn"


async def test_withdrawal_after_deadline_is_refused_before_the_scheduler_runs(db):
    admin, bidder = await _user(db, "admin"), await _user(db)
    aid = await auction(db, admin, ends="3 seconds")
    await bid(db, aid, bidder, 20_000)
    await wait_until_ended(db, aid)
    with pytest.raises(ConflictError) as exc:
        await withdraw(db, aid, bidder)
    assert exc.value.code == "bidding_closed"


async def test_withdrawn_bid_is_excluded_from_winner_selection(db):
    admin, a, b = await _user(db, "admin"), await _user(db), await _user(db)
    aid = await auction(db, admin, ends="8 seconds")
    await bid(db, aid, a, 90_000)       # highest, but withdrawn
    await bid(db, aid, b, 50_000)
    await withdraw(db, aid, a)
    b_commitment = (await db.scalar(text("select commitment from public.bids where auction_id=:a and bidder_id=:b"),
                                    {"a": aid, "b": b})).strip()
    await close_and_reveal(db, aid)

    res = await results.public_result(db, as_user(b), aid)
    assert res.outcome == "winner" and res.clearing_price == 50_000 and res.total_bids == 1 and res.valid_bids == 1
    assert res.commitments_root == commitments_root([b_commitment])
    assert all(x.amount != 90_000 for x in res.bids)
    a_row = (await db.execute(text("select revealed_amount, commitment_verified from public.bids "
                                   "where auction_id=:a and bidder_id=:b"), {"a": aid, "b": a})).one()
    assert tuple(a_row) == (None, None)  # never decrypted
    assert (await results.public_result(db, as_user(a), aid)).my_result is None


async def test_auction_whose_bids_were_all_withdrawn_closes_as_no_bids(db):
    admin, a = await _user(db, "admin"), await _user(db)
    aid = await auction(db, admin, ends="5 seconds")
    await bid(db, aid, a, 30_000)
    await withdraw(db, aid, a)
    await wait_until_ended(db, aid)
    await lifecycle.run_tick(db)
    row = (await db.execute(text("select a.status::text, r.outcome, r.total_bids from public.auctions a "
                                 "join public.auction_results r on r.auction_id = a.id where a.id=:a"), {"a": aid})).one()
    assert tuple(row) == ("closed", "no_bids", 0)


async def test_resubmission_after_withdrawal_is_the_revision_used_at_closure(db):
    admin, a = await _user(db, "admin"), await _user(db)
    aid = await auction(db, admin, ends="8 seconds")
    old = sealed(aid, a, 40_000)
    r1 = await bid(db, aid, a, 0, old)
    await withdraw(db, aid, a)
    with pytest.raises(ConflictError):
        await bid(db, aid, a, 0, old)  # the withdrawn commitment can never be replayed
    still = await db.scalar(text("select withdrawn_at is not null from public.bids where id=:i"), {"i": r1.bid_id})
    assert still
    r2 = await bid(db, aid, a, 45_000)
    assert r2.bid_id == r1.bid_id and r2.revision == 2 and r2.commitment != r1.commitment and not r2.withdrawn
    events = (await db.execute(text("select event, revision from public.bid_events where bid_id=:i order by id"),
                               {"i": r1.bid_id})).all()
    assert [tuple(e) for e in events] == [("submitted", 1), ("withdrawn", 1), ("resubmitted", 2)]

    await close_and_reveal(db, aid)
    res = await results.public_result(db, as_user(a), aid)
    assert res.outcome == "winner" and res.clearing_price == 45_000 and res.my_result.won


async def test_my_bids_are_own_only_amount_free_before_close_and_ranked_after(db):
    admin, a, b = await _user(db, "admin"), await _user(db), await _user(db)
    aid = await auction(db, admin, ends="8 seconds")
    await bid(db, aid, a, 61_234)
    await bid(db, aid, b, 70_000)

    page = await my_bids.list_my_bids(db, _Storage(), as_user(a), 20, 0)
    assert page.total == 1 and page.items[0].auction_id == aid
    assert "61234" not in page.model_dump_json() and page.items[0].result is None

    history = await my_bids.my_bid_history(db, as_user(a), aid)
    assert [e.event for e in history.events] == ["submitted"]
    other = await _user(db)
    with pytest.raises(NotFoundError):
        await my_bids.my_bid_history(db, as_user(other), aid)

    await close_and_reveal(db, aid)
    after = (await my_bids.list_my_bids(db, _Storage(), as_user(a), 20, 0)).items[0]
    assert after.is_closed and after.result.my_amount == 61_234 and after.result.my_rank == 2 and not after.result.won
    assert after.result.clearing_price == 70_000  # the published clearing price; no other bidder identity or row


async def test_my_bids_pagination(db):
    admin, a = await _user(db, "admin"), await _user(db)
    for _ in range(3):
        await bid(db, await auction(db, admin), a, 20_000)
    first = await my_bids.list_my_bids(db, _Storage(), as_user(a), 2, 0)
    second = await my_bids.list_my_bids(db, _Storage(), as_user(a), 2, 2)
    assert first.total == second.total == 3 and len(first.items) == 2 and len(second.items) == 1
    assert {i.auction_id for i in first.items}.isdisjoint({i.auction_id for i in second.items})


# --- categories & public detail ----------------------------------------------------
async def test_category_filter_combines_with_status_and_never_widens_visibility(db):
    admin = await _user(db, "admin")
    live_art = await auction(db, admin)
    draft_art = await auction(db, admin, status="draft")
    live_other = await auction(db, admin)
    await db.execute(text("update public.auctions set category='Art' where id = any(:ids)"),
                     {"ids": [live_art, draft_art]})
    await db.execute(text("update public.auctions set category='Books' where id=:i"), {"i": live_other})

    page = await auction_service.list_marketplace(db, _Storage(), "live", 100, 0, "Art")
    ids = {i.id for i in page.items}
    assert live_art in ids and draft_art not in ids and live_other not in ids
    assert all(i.category == "Art" and i.status == "live" for i in page.items)
    none = await auction_service.list_marketplace(db, _Storage(), "scheduled", 100, 0, "Art")
    assert live_art not in {i.id for i in none.items}


async def test_public_detail_has_no_reserve_or_bid_data(db):
    admin, a = await _user(db, "admin"), await _user(db)
    aid = await auction(db, admin, reserve=99_999)
    await bid(db, aid, a, 88_888)
    detail = await auction_service.get_marketplace_auction(db, _Storage(), aid)
    dumped = detail.model_dump_json()
    assert "99999" not in dumped and "88888" not in dumped and str(a) not in dumped


# --- refinements: deletion preview & withdrawn-at-close notice -----------------------
async def _notes(db, uid, aid):
    rows = (await db.execute(text("select type, payload from public.notifications "
                                  "where user_id=:u and type like 'auction.%' and payload->>'auction_id' = :a order by created_at"),
                             {"u": uid, "a": str(aid)})).all()
    return [(r[0], r[1]) for r in rows]


async def test_deletion_preview_ignores_withdrawn_bid_but_counts_resubmission(db):
    admin, a = await _user(db, "admin"), await _user(db)
    aid = await auction(db, admin)
    await bid(db, aid, a, 30_000)
    assert (await accounts.deletion_preview(db, a))["open_bids"] == 1
    await withdraw(db, aid, a)
    p = await accounts.deletion_preview(db, a)
    assert p["open_bids"] == 0 and p["blockers"] == []
    assert p["bids"] == 1 and p["bid_events"] == 2 and p["outcome"] == "anonymize"  # history kept
    await bid(db, aid, a, 31_000)  # re-submission -> active and binding again
    p = await accounts.deletion_preview(db, a)
    assert p["open_bids"] == 1 and p["blockers"]


async def test_close_sends_neutral_notice_to_withdrawn_and_normal_notices_to_others(db):
    admin, w, r, n = await _user(db, "admin"), await _user(db), await _user(db), await _user(db)
    aid = await auction(db, admin, ends="8 seconds")
    await bid(db, aid, w, 95_000)   # withdrawn, stays withdrawn
    await bid(db, aid, r, 40_000)   # withdrawn, then re-submitted
    await bid(db, aid, n, 60_000)   # normal active bid
    await withdraw(db, aid, w)
    await withdraw(db, aid, r)
    await bid(db, aid, r, 45_000)
    await close_and_reveal(db, aid)

    w_notes = await _notes(db, w, aid)
    assert [t for t, _ in w_notes] == ["auction.ended_withdrawn"]
    payload = w_notes[0][1]
    assert payload["bid_considered"] is False and payload["message"].startswith("An auction you participated in")
    assert not {"amount", "outcome", "winner_id", "clearing_price"} & payload.keys()
    assert "95000" not in str(payload) and str(n) not in str(payload)
    assert [t for t, _ in await _notes(db, r, aid)] == ["auction.ended"]
    assert [t for t, _ in await _notes(db, n, aid)] == ["auction.won"]
    # A repeated pass (e.g. a retried close) never duplicates the notice.
    await bids_repo.notify_withdrawn_at_close(db, aid)
    assert len(await _notes(db, w, aid)) == 1


async def test_all_withdrawn_close_notifies_each_withdrawn_bidder_once(db):
    admin, a, b = await _user(db, "admin"), await _user(db), await _user(db)
    # end_time is locked once live (guard_auction_update), so the window must cover all four
    # bid/withdraw calls (each writes a notification + email-outbox row over the network);
    # wait_until_ended then waits on the database clock for the remainder.
    aid = await auction(db, admin, ends="20 seconds")
    await bid(db, aid, a, 30_000)
    await bid(db, aid, b, 31_000)
    await withdraw(db, aid, a)
    await withdraw(db, aid, b)
    await wait_until_ended(db, aid)
    await lifecycle.run_tick(db)
    await lifecycle.run_tick(db)  # already closed: nothing more is sent
    for uid in (a, b):
        assert [t for t, _ in await _notes(db, uid, aid)] == ["auction.ended_withdrawn"]
