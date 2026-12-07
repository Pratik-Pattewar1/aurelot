"""Admin auction management + lifecycle against the REAL database (rolled back)."""

import asyncio
import os
import uuid
from datetime import UTC, datetime, timedelta

import pytest
from sqlalchemy import text

from app.core.errors import BusinessRuleError, ConflictError
from app.schemas.auction import AuctionCreate, AuctionUpdate, CancelRequest
from app.services import auction_admin as svc, lifecycle
from tests.integration.test_services_db import STORAGE, _user, db  # noqa: F401  (fixture re-export)

pytestmark = [
    pytest.mark.integration,
    pytest.mark.skipif(os.getenv("RUN_DB_TESTS") != "1", reason="set RUN_DB_TESTS=1 to run"),
]

DESC = "A detailed description that is long enough to publish."


async def _create(db, admin, *, start_in=timedelta(hours=1), duration=timedelta(days=1), **kw):
    now = datetime.now(UTC)
    payload = AuctionCreate(title=kw.pop("title", "Admin flow lot"), description=kw.pop("description", DESC),
                            category="Art", starting_price=10_000, reserve_price=kw.pop("reserve_price", 20_000),
                            start_time=now + start_in, end_time=now + start_in + duration, **kw)
    return await svc.create_auction(db, STORAGE, admin, payload)


async def _audit_actions(db, auction_id) -> list[str]:
    rows = await db.execute(text("select action from public.audit_logs where entity_id = :id order by id"),
                            {"id": str(auction_id)})
    return [r[0] for r in rows]


async def test_create_starts_as_draft_and_is_audited(db):
    admin = await _user(db, "admin")
    a = await _create(db, admin)
    assert a.status == "draft" and a.version == 1 and a.images == []
    assert await _audit_actions(db, a.id) == ["auction.created"]


async def test_edit_bumps_version_and_audits_field_names_only(db):
    admin = await _user(db, "admin")
    a = await _create(db, admin)
    b = await svc.update_auction(db, STORAGE, admin, a.id, AuctionUpdate(version=1, title="Renamed lot", reserve_price=None))
    assert b.title == "Renamed lot" and b.reserve_price is None and b.version == 2
    md = await db.scalar(text("select metadata::text from public.audit_logs where entity_id=:id and action='auction.updated'"),
                         {"id": str(a.id)})
    assert "reserve_price" in md and "20000" not in md  # names, never values


async def test_noop_edit_does_not_bump_version(db):
    admin = await _user(db, "admin")
    a = await _create(db, admin)
    b = await svc.update_auction(db, STORAGE, admin, a.id, AuctionUpdate(version=1, title=a.title))
    assert b.version == 1


async def test_stale_version_is_rejected(db):
    admin = await _user(db, "admin")
    a = await _create(db, admin)
    await svc.update_auction(db, STORAGE, admin, a.id, AuctionUpdate(version=1, title="First edit"))
    with pytest.raises(ConflictError) as exc:
        await svc.update_auction(db, STORAGE, admin, a.id, AuctionUpdate(version=1, title="Stale edit"))
    assert exc.value.code == "version_conflict"


async def test_invalid_merged_terms_rejected(db):
    admin = await _user(db, "admin")
    a = await _create(db, admin)
    with pytest.raises(BusinessRuleError):
        await svc.update_auction(db, STORAGE, admin, a.id, AuctionUpdate(version=1, starting_price=50_000))  # > reserve


async def test_publish_future_start_becomes_scheduled(db):
    admin = await _user(db, "admin")
    a = await _create(db, admin)
    p = await svc.publish(db, STORAGE, admin, a.id, 1)
    assert p.status == "scheduled"


async def test_publish_past_start_goes_live_now(db):
    admin = await _user(db, "admin")
    a = await _create(db, admin, start_in=timedelta(minutes=-30))
    p = await svc.publish(db, STORAGE, admin, a.id, 1)
    assert p.status == "live"
    assert p.start_time >= a.start_time  # opened now, not at the stale past time


async def test_publish_checklist_blocks_incomplete_listing(db):
    admin = await _user(db, "admin")
    a = await _create(db, admin, description="too short")
    with pytest.raises(BusinessRuleError) as exc:
        await svc.publish(db, STORAGE, admin, a.id, 1)
    assert exc.value.code == "publish_blocked" and exc.value.problems


async def test_live_auction_terms_locked_but_description_editable(db):
    admin = await _user(db, "admin")
    a = await svc.publish(db, STORAGE, admin, (await _create(db, admin, start_in=timedelta(minutes=-1))).id, 1)
    with pytest.raises(ConflictError) as exc:
        await svc.update_auction(db, STORAGE, admin, a.id, AuctionUpdate(version=a.version, starting_price=1))
    assert exc.value.code == "fields_locked"
    b = await svc.update_auction(db, STORAGE, admin, a.id, AuctionUpdate(version=a.version, description=DESC + " More."))
    assert b.description.endswith("More.")


async def test_unpublish_and_delete_draft(db):
    admin = await _user(db, "admin")
    s = await svc.publish(db, STORAGE, admin, (await _create(db, admin)).id, 1)
    d = await svc.unpublish(db, STORAGE, admin, s.id, s.version)
    assert d.status == "draft"
    await svc.delete_draft(db, STORAGE, admin, d.id, d.version)
    assert await db.scalar(text("select count(*) from public.auctions where id=:id"), {"id": d.id}) == 0
    assert (await _audit_actions(db, d.id))[-1] == "auction.deleted"  # audit survives deletion


async def test_cannot_delete_published_auction(db):
    admin = await _user(db, "admin")
    s = await svc.publish(db, STORAGE, admin, (await _create(db, admin)).id, 1)
    with pytest.raises(ConflictError):
        await svc.delete_draft(db, STORAGE, admin, s.id, s.version)


async def test_cancel_live_auction_records_reason(db):
    admin = await _user(db, "admin")
    live = await svc.publish(db, STORAGE, admin, (await _create(db, admin, start_in=timedelta(minutes=-1))).id, 1)
    c = await svc.cancel(db, STORAGE, admin, live.id, CancelRequest(version=live.version, reason="Item withdrawn by donor"))
    assert c.status == "cancelled" and c.cancel_reason == "Item withdrawn by donor"
    with pytest.raises(ConflictError):
        await svc.update_auction(db, STORAGE, admin, c.id, AuctionUpdate(version=c.version, description=DESC + " Edited."))


# --- scheduler ---------------------------------------------------------------
async def _insert_raw(db, admin, status, start, end):
    return await db.scalar(text(
        """insert into public.auctions (created_by, title, description, category, starting_price, start_time, end_time, status)
           values (:a, 'Lifecycle lot', :d, 'Art', 100, now() + cast(cast(:s as text) as interval),
                   now() + cast(cast(:e as text) as interval),
                   cast(:st as public.auction_status)) returning id"""),
        {"a": admin, "d": DESC, "s": start, "e": end, "st": status})


async def _status(db, aid):
    return await db.scalar(text("select status::text from public.auctions where id=:id"), {"id": aid})


async def test_lifecycle_tick_moves_auctions_through_states(db):
    admin = await _user(db, "admin")
    due_start = await _insert_raw(db, admin, "scheduled", "-1 minute", "1 day")
    not_due = await _insert_raw(db, admin, "scheduled", "1 hour", "1 day")
    ended_no_bids = await _insert_raw(db, admin, "live", "-2 hours", "-1 minute")
    # Migration 006 forbids bids after end_time, so: end in 2s, bid now, then wait.
    ended_with_bid = await db.scalar(text(
        """insert into public.auctions (created_by, title, description, category, starting_price,
                                        start_time, end_time, status)
           values (:a, 'Lifecycle lot', :d, 'Art', 100, now() - interval '2 hours',
                   clock_timestamp() + interval '2 seconds', 'live') returning id"""), {"a": admin, "d": DESC})
    bidder = await _user(db)
    await db.execute(text(
        """insert into public.bids (auction_id, bidder_id, ciphertext, iv, key_version, commitment)
           values (:a, :b, '\\x00', '\\x00', 1, repeat('a', 64))"""), {"a": ended_with_bid, "b": bidder})
    await asyncio.sleep(2.5)

    # No bid cipher configured: auctions with bids must stay in 'closing' (never guessed).
    counts = await lifecycle.run_tick(db)

    assert await _status(db, due_start) == "live"
    assert await _status(db, not_due) == "scheduled"
    assert await _status(db, ended_no_bids) == "closed"
    assert await _status(db, ended_with_bid) == "closing"  # waits for the sealed-bid engine
    assert counts["went_live"] >= 1 and counts["closed"] >= 1
    result = await db.execute(text("select total_bids, winner_id, reserve_met from public.auction_results where auction_id=:id"),
                              {"id": ended_no_bids})
    assert tuple(result.one()) == (0, None, False)
    assert "auction.closed" in await _audit_actions(db, ended_no_bids)


async def test_lifecycle_tick_is_idempotent(db):
    admin = await _user(db, "admin")
    aid = await _insert_raw(db, admin, "live", "-2 hours", "-1 minute")
    await lifecycle.run_tick(db)
    await lifecycle.run_tick(db)
    assert await _status(db, aid) == "closed"
    assert await db.scalar(text("select count(*) from public.auction_results where auction_id=:id"), {"id": aid}) == 1


async def test_bidder_marketplace_never_shows_cancelled_or_draft(db):
    from app.services import auctions as market

    admin = await _user(db, "admin")
    draft = await _create(db, admin, title="Hidden draft lot")
    live = await svc.publish(db, STORAGE, admin, (await _create(db, admin, title="Cancel me lot", start_in=timedelta(minutes=-1))).id, 1)
    await svc.cancel(db, STORAGE, admin, live.id, CancelRequest(version=live.version, reason="Withdrawn"))
    ids = {a.id for a in (await market.list_marketplace(db, STORAGE, None, 100, 0)).items}
    assert draft.id not in ids and live.id not in ids


async def test_publish_notifies_active_bidders_only(db):
    admin = await _user(db, "admin")
    bidder, suspended = await _user(db), await _user(db)
    await db.execute(text("update public.profiles set is_suspended = true where id = :id"), {"id": suspended})
    a = await _create(db, admin)
    await svc.publish(db, STORAGE, admin, a.id, a.version)
    rows = dict((await db.execute(text(
        "select user_id, type from public.notifications where type like 'auction.%' and payload->>'auction_id' = :a"), {"a": str(a.id)})).all())
    assert rows.get(bidder) == "auction.published"
    assert suspended not in rows and admin not in rows


async def test_cancel_notifies_bidders_without_amounts(db):
    admin, bidder = await _user(db, "admin"), await _user(db)
    live = await svc.publish(db, STORAGE, admin, (await _create(db, admin, start_in=timedelta(minutes=-1))).id, 1)
    await db.execute(text(
        """insert into public.bids (auction_id, bidder_id, ciphertext, iv, key_version, commitment)
           values (:a, :b, '\x01', '\x02', 1, repeat('c', 64))"""), {"a": live.id, "b": bidder})
    cur = await svc.get_detail(db, STORAGE, live.id)
    await svc.cancel(db, STORAGE, admin, live.id, CancelRequest(version=cur.version, reason="Donor withdrew the item"))
    payload = await db.scalar(text(
        "select payload::text from public.notifications where user_id=:u and type='auction.cancelled'"), {"u": bidder})
    assert payload and "Donor withdrew" in payload and "amount" not in payload
