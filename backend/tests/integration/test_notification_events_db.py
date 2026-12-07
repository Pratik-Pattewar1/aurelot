"""Step 2 notifications against the REAL (isolated test) database. Everything is rolled back.

Covers migration 021 (exactly-once per user and key), bid submitted/revised/withdrawn,
Admin live/closing/results, the closing reminder and Owner milestones, plus privacy:
no amount or other bidder in any new payload, and RLS shows users only their own rows."""

import json
import os
import uuid
from datetime import timedelta

import pytest
from sqlalchemy import text

from app.repositories import bids as bids_repo, notification_events as events
from app.services import bidding, lifecycle
from tests.integration.test_bidding_db import CIPHER, as_user, auction, bid, close_and_reveal
from tests.integration.test_services_db import _user, db  # noqa: F401  (fixture)

pytestmark = [
    pytest.mark.integration,
    pytest.mark.skipif(os.getenv("RUN_DB_TESTS") != "1", reason="set RUN_DB_TESTS=1 to run"),
]

SECRET = 987_654
LEAD = timedelta(hours=24)


async def notes(db, user_id, type_=None):
    rows = await db.execute(text(
        """select type, payload, dedupe_key from public.notifications
           where user_id = :u and (cast(:t as text) is null or type = :t) order by created_at, id"""),
        {"u": user_id, "t": type_})
    return [dict(r._mapping) for r in rows]


async def withdraw(db, auction_id, uid):
    return await bidding.withdraw_bid(db, CIPHER, as_user(uid), auction_id, client_ip="203.0.113.9", user_agent="pytest")


async def raw_bid(db, auction_id, bidder, first_submitted_ago: str):
    """A sealed-bid row with an explicit first submission time (bytes are opaque test data)."""
    return await db.scalar(text(
        f"""insert into public.bids (auction_id, bidder_id, ciphertext, iv, key_version, commitment, first_submitted_at)
            values (:a, :b, '\\x00ff', '\\x0102', 1, :c, now() - interval '{first_submitted_ago}') returning id"""),
        {"a": auction_id, "b": bidder, "c": uuid.uuid4().hex * 2})


# --- migration 021 ---------------------------------------------------------------
async def test_dedupe_key_is_unique_per_user_but_not_across_users(db):
    a, b = await _user(db), await _user(db)
    for _ in range(3):
        await bids_repo.insert_notification(db, a, "test.event", {"x": 1}, dedupe_key="test.event:1")
    await bids_repo.insert_notification(db, b, "test.event", {"x": 1}, dedupe_key="test.event:1")
    await bids_repo.insert_notification(db, a, "test.plain", {})   # no key: unaffected (old behaviour)
    await bids_repo.insert_notification(db, a, "test.plain", {})
    assert len(await notes(db, a, "test.event")) == 1
    assert len(await notes(db, b, "test.event")) == 1
    assert len(await notes(db, a, "test.plain")) == 2


# --- bid submitted / revised / withdrawn ------------------------------------------
async def test_bid_notices_reach_only_the_bidder_and_never_carry_the_amount(db):
    admin, me, other = await _user(db, "admin"), await _user(db), await _user(db)
    aid = await auction(db, admin)
    await bid(db, aid, me, SECRET)
    await bid(db, aid, me, SECRET + 1)
    await withdraw(db, aid, me)
    await bid(db, aid, me, SECRET + 2)
    await bid(db, aid, other, SECRET + 3)

    # One transaction gives every row the same created_at, so compare contents, not order.
    mine = await notes(db, me)
    assert sorted((n["payload"]["revision"], n["type"]) for n in mine) == [
        (1, "bid.submitted"), (2, "bid.revised"), (2, "bid.withdrawn"), (3, "bid.submitted")]
    assert {n["payload"]["revision"]: n["payload"].get("resubmitted") for n in mine if n["type"] == "bid.submitted"} == {
        1: False, 3: True}
    assert all(n["payload"]["title"] == "Sealed test lot" for n in mine)
    blob = json.dumps(mine, default=str)
    for secret in (SECRET, SECRET + 1, SECRET + 2, SECRET + 3):
        assert str(secret) not in blob
    assert str(other) not in blob and "amount" not in blob
    assert [n["type"] for n in await notes(db, other)] == ["bid.submitted"]
    assert await notes(db, admin) == []          # the Admin is not told who bid


async def test_bid_notices_are_visible_only_to_their_owner_under_rls(db):
    admin, me, other = await _user(db, "admin"), await _user(db), await _user(db)
    aid = await auction(db, admin)
    await bid(db, aid, me, SECRET)
    for viewer, expected in ((me, 1), (other, 0), (admin, 0)):
        await db.execute(text("select set_config('request.jwt.claims', :c, true)"),
                         {"c": json.dumps({"role": "authenticated", "sub": str(viewer)})})
        await db.execute(text("set role authenticated"))
        seen = await db.scalar(text("select count(*) from public.notifications where type like 'bid.%'"))
        await db.execute(text("reset role"))
        assert seen == expected, viewer


# --- Admin: live, closing, results ------------------------------------------------
async def test_admin_hears_live_closing_and_results_once_each_with_no_amounts(db):
    admin, bidder_a, bidder_b = await _user(db, "admin"), await _user(db), await _user(db)
    aid = await auction(db, admin, status="scheduled", ends="8 seconds")   # start_time is in the past
    counts = await lifecycle.run_tick(db, reminder_lead=None)
    assert counts["went_live"] >= 1
    assert [n["type"] for n in await notes(db, admin)] == [events.ADMIN_LIVE]

    await bid(db, aid, bidder_a, SECRET)
    await bid(db, aid, bidder_b, SECRET + 10)
    await close_and_reveal(db, aid)              # tick -> closing, then the reveal engine -> closed

    got = await notes(db, admin)
    assert sorted(n["type"] for n in got) == sorted(events.ADMIN_TYPES)
    results = next(n["payload"] for n in got if n["type"] == events.ADMIN_RESULTS)
    assert results["outcome"] == "winner" and results["total_bids"] == 2 and results["auction_id"] == str(aid)
    # Strict privacy contract, checked on the WHOLE stored row (every column), one assertion per
    # leak so a failure names the exact field. "winner" as an outcome VALUE is the public outcome
    # code ("sold"), also returned by the public results endpoint after close; winner IDENTITY
    # fields are what must never appear.
    await assert_admin_rows_are_private(db, admin, aid, bidder_ids=[bidder_a, bidder_b],
                                        amounts=[SECRET, SECRET + 10])

    # Re-running every writer changes nothing.
    for kind in events.ADMIN_TYPES:
        assert await events.notify_admin(db, kind, [aid]) == 0
    await lifecycle.run_tick(db, reminder_lead=None)
    assert len(await notes(db, admin)) == 3


ADMIN_PAYLOAD_KEYS = {
    events.ADMIN_LIVE: {"auction_id", "title", "end_time"},
    events.ADMIN_CLOSING: {"auction_id", "title", "end_time"},
    events.ADMIN_RESULTS: {"auction_id", "title", "outcome", "total_bids"},
}
PUBLIC_OUTCOMES = {"winner", "reserve_not_met", "no_valid_bids", "no_bids"}
FORBIDDEN_KEY_PARTS = ("bidder", "winner", "amount", "price", "commitment", "nonce", "cipher", "name", "email", "user")


def _walk(value, path="$"):
    """Yield (path, key_or_None, leaf) for every key and scalar in a JSON value."""
    if isinstance(value, dict):
        for k, v in value.items():
            yield f"{path}.{k}", k, None
            yield from _walk(v, f"{path}.{k}")
    elif isinstance(value, list):
        for i, v in enumerate(value):
            yield from _walk(v, f"{path}[{i}]")
    else:
        yield path, None, value


async def assert_admin_rows_are_private(db, admin, aid, *, bidder_ids, amounts):
    rows = [r[0] for r in (await db.execute(text(
        "select to_jsonb(n) from public.notifications n where n.user_id = :u and n.type like 'admin.%'"),
        {"u": admin})).all()]
    assert rows, "the Admin received no notifications"
    for row in rows:
        kind = row["type"]
        # Exact allow-list of payload fields per type, and the only permitted key format.
        assert set(row["payload"]) == ADMIN_PAYLOAD_KEYS[kind], (kind, sorted(row["payload"]))
        assert row["dedupe_key"] == f"{kind}:{aid}", (kind, row["dedupe_key"])
        assert row["user_id"] == str(admin) and row["payload"]["auction_id"] == str(aid)
        if kind == events.ADMIN_RESULTS:
            assert row["payload"]["outcome"] in PUBLIC_OUTCOMES, row["payload"]["outcome"]
            assert isinstance(row["payload"]["total_bids"], int)
        for path, key, leaf in _walk(row):
            if key is not None and path.startswith("$.payload"):
                assert not any(part in key.lower() for part in FORBIDDEN_KEY_PARTS), f"forbidden key at {path}"
            if leaf is None:
                continue
            text_value = str(leaf)
            for bidder_id in bidder_ids:
                assert str(bidder_id) not in text_value, f"bidder id leaked at {path} ({kind})"
            if path.startswith(("$.payload", "$.dedupe_key")):   # row id/timestamps are random digits
                for amount in amounts:
                    assert str(amount) not in text_value, f"bid amount leaked at {path} ({kind})"


async def test_admin_privacy_check_detects_planted_leaks(db):
    """Regression guard for the guard itself: each kind of leak is caught and located."""
    admin, bidder = await _user(db, "admin"), await _user(db)
    aid = uuid.uuid4()
    leaks = [
        {"auction_id": str(aid), "title": "T", "outcome": "winner", "total_bids": 1, "winner_id": str(bidder)},
        {"auction_id": str(aid), "title": "T", "outcome": "winner", "total_bids": SECRET},
        {"auction_id": str(aid), "title": f"T {bidder}", "outcome": "winner", "total_bids": 1},
    ]
    for payload in leaks:
        await db.execute(text("delete from public.notifications where user_id = :u"), {"u": admin})
        await bids_repo.insert_notification(db, admin, events.ADMIN_RESULTS, payload,
                                            dedupe_key=f"{events.ADMIN_RESULTS}:{aid}")
        with pytest.raises(AssertionError):
            await assert_admin_rows_are_private(db, admin, aid, bidder_ids=[bidder], amounts=[SECRET])


async def test_no_bid_close_gives_the_admin_closing_and_results(db):
    admin = await _user(db, "admin")
    aid = await auction(db, admin, ends="1 second")
    await close_and_reveal_without_bids(db, aid)
    got = {n["type"]: n["payload"] for n in await notes(db, admin)}
    assert set(got) == {events.ADMIN_CLOSING, events.ADMIN_RESULTS}
    assert got[events.ADMIN_RESULTS]["outcome"] == "no_bids" and got[events.ADMIN_RESULTS]["total_bids"] == 0
    await assert_admin_rows_are_private(db, admin, aid, bidder_ids=[], amounts=[])


async def close_and_reveal_without_bids(db, aid):
    from tests.integration.test_bidding_db import wait_until_ended
    await wait_until_ended(db, aid)
    await lifecycle.run_tick(db, reminder_lead=None)     # closing and closed in one tick (no bids)
    assert await db.scalar(text("select status::text from public.auctions where id=:a"), {"a": aid}) == "closed"


async def test_suspended_deleted_or_demoted_creators_are_not_notified(db):
    for change in ("update public.profiles set is_suspended = true where id = :id",
                   "update public.profiles set role = 'bidder' where id = :id"):
        admin = await _user(db, "admin")
        aid = await auction(db, admin)
        await db.execute(text(change), {"id": admin})
        assert await events.notify_admin(db, events.ADMIN_LIVE, [aid]) == 0
        assert await notes(db, admin) == []


# --- closing reminders ------------------------------------------------------------
async def test_closing_reminder_once_for_eligible_bidders_only(db):
    admin = await _user(db, "admin")
    early, withdrawn, late, suspended, elsewhere = [await _user(db) for _ in range(5)]
    soon = await auction(db, admin, ends="2 hours")
    later = await auction(db, admin, ends="3 days")
    await raw_bid(db, soon, early, "3 days")
    await raw_bid(db, soon, withdrawn, "3 days")
    await db.execute(text("update public.bids set withdrawn_at = clock_timestamp(), withdrawn_revision = 1 "
                          "where auction_id = :a and bidder_id = :b"), {"a": soon, "b": withdrawn})
    await raw_bid(db, soon, late, "0 seconds")          # bid inside the final 24 h: no reminder needed
    just_before = await _user(db)
    await raw_bid(db, soon, just_before, "22 hours 30 minutes")  # 30 min before the window opened: within the grace
    await raw_bid(db, soon, suspended, "3 days")
    await db.execute(text("update public.profiles set is_suspended = true where id = :id"), {"id": suspended})
    await raw_bid(db, later, elsewhere, "3 days")        # closes in 3 days: not yet

    await events.send_closing_reminders(db, LEAD)
    await events.send_closing_reminders(db, LEAD)        # second sweep: nothing new
    await lifecycle.run_tick(db, reminder_lead=LEAD)     # and through the scheduler: still nothing new

    got_early = await notes(db, early, events.CLOSING_REMINDER)
    got_withdrawn = await notes(db, withdrawn, events.CLOSING_REMINDER)
    assert len(got_early) == 1 and got_early[0]["payload"]["bid_active"] is True
    assert len(got_withdrawn) == 1 and got_withdrawn[0]["payload"]["bid_active"] is False
    assert got_early[0]["dedupe_key"] == f"reminder.closing:{soon}"
    for uid in (late, just_before, suspended, elsewhere):
        assert await notes(db, uid, events.CLOSING_REMINDER) == []
    blob = json.dumps(got_early + got_withdrawn, default=str)
    assert str(withdrawn) not in json.dumps(got_early, default=str) and "amount" not in blob


# --- Owner milestones -------------------------------------------------------------
async def test_owner_gets_each_milestone_once_and_only_the_highest_reached(db):
    owner = await db.scalar(text("select id from public.profiles where role = 'owner' and deleted_at is null"))
    if owner is None:
        pytest.skip("the isolated test database has no Owner account")
    admin = await _user(db, "admin")
    await events.notify_owner_milestones(db)
    assert await events.notify_owner_milestones(db) == 0             # exactly once

    got = await notes(db, owner, events.OWNER_MILESTONE)
    for metric, count_sql in events.MILESTONE_METRICS.items():
        threshold = events.highest_threshold(await db.scalar(text(count_sql)))
        rows = [n for n in got if n["payload"]["metric"] == metric]
        if threshold is None:
            assert rows == []
            continue
        top = [n for n in rows if n["payload"]["threshold"] == threshold]
        assert len(top) == 1 and top[0]["dedupe_key"] == f"owner.milestone:{metric}:{threshold}"
    assert all(set(n["payload"]) == {"metric", "threshold"} for n in got)   # aggregate only
    assert await notes(db, admin, events.OWNER_MILESTONE) == []           # Owners only
