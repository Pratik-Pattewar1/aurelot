"""Step 3 Phase A: the transactional email outbox (migration 022) against the ISOLATED test
database. Everything is rolled back. No email is sent: Phase A only enqueues.

Covers: enqueue in the same transaction (and nothing after a rollback), one row per source
notification, the allow-list (no amount ever, including the winner), essential vs optional
preferences, suspended / deleted / suppressed / address-less accounts, failure isolation,
no back-fill, and client access (RLS + grants)."""

import hashlib
import json
import os
import uuid

import pytest
from sqlalchemy import text
from sqlalchemy.exc import DBAPIError

from app.repositories import bids as bids_repo
from app.services import bidding
from tests.integration.test_bidding_db import CIPHER, as_user, auction, bid, close_and_reveal
from tests.integration.test_services_db import _user, db  # noqa: F401  (fixture)

pytestmark = [
    pytest.mark.integration,
    pytest.mark.skipif(os.getenv("RUN_DB_TESTS") != "1", reason="set RUN_DB_TESTS=1 to run"),
]

SECRET = 765_432
CONFIDENTIAL_KEYS = {"amount", "currency", "clearing_price", "reserve_price", "revealed_amount", "nonce",
                     "commitment", "ciphertext", "winner_id", "winner_bid_id", "bidder_id", "user_id",
                     "email", "full_name", "reason", "message"}


async def outbox(db, user_id):
    rows = await db.execute(text(
        """select o.template, o.category, o.params, o.status, o.skip_reason, n.type
           from public.email_outbox o join public.notifications n on n.id = o.notification_id
           where o.user_id = :u"""), {"u": user_id})
    return [dict(r._mapping) for r in rows]


async def notify(db, user_id, type_, payload, key=None):
    await bids_repo.insert_notification(db, user_id, type_, payload, dedupe_key=key)


async def set_prefs(db, user_id, **prefs):
    cols = ", ".join(prefs)
    vals = ", ".join(f":{k}" for k in prefs)
    await db.execute(text(f"insert into public.email_preferences (user_id, {cols}) values (:u, {vals})"),
                     {"u": user_id, **prefs})


async def email_of(db, user_id):
    return await db.scalar(text("select email from auth.users where id = :u"), {"u": user_id})


def sha(email):
    return hashlib.sha256(email.strip().lower().encode()).hexdigest()


AUCTION = {"auction_id": str(uuid.uuid4()), "title": "Brass lamp"}


# --- transactional enqueue --------------------------------------------------------
async def test_mapped_notification_enqueues_one_queued_row_with_allow_listed_params(db):
    me = await _user(db)
    await notify(db, me, "bid.submitted", {**AUCTION, "revision": 1, "resubmitted": False, "extra": "x"})
    [row] = await outbox(db, me)
    assert (row["template"], row["category"], row["status"], row["skip_reason"]) == (
        "bid_submitted", "bid_receipts", "queued", None)
    assert row["params"] == {**AUCTION, "revision": 1}          # "resubmitted" and "extra" are not allow-listed


async def test_rolled_back_event_leaves_no_notification_and_no_email(db):
    me = await _user(db)
    try:
        async with db.begin_nested():
            await notify(db, me, "auction.won", {**AUCTION, "amount": SECRET, "currency": "INR"})
            assert len(await outbox(db, me)) == 1                   # visible inside the transaction
            raise RuntimeError("event failed after the notification was written")
    except RuntimeError:
        pass
    assert await outbox(db, me) == []
    assert await db.scalar(text("select count(*) from public.notifications where user_id = :u"), {"u": me}) == 0


async def test_real_bid_and_close_events_enqueue_the_right_templates_without_amounts(db):
    admin, winner, other = await _user(db, "admin"), await _user(db), await _user(db)
    aid = await auction(db, admin, ends="12 seconds")
    await bid(db, aid, winner, SECRET)
    await bid(db, aid, winner, SECRET + 5)                          # revision 2
    await bidding.withdraw_bid(db, CIPHER, as_user(winner), aid, client_ip="203.0.113.9", user_agent="pytest")
    await bid(db, aid, winner, SECRET + 9)                          # re-submission, revision 3
    await bid(db, aid, other, SECRET - 1)
    await close_and_reveal(db, aid)

    mine = await outbox(db, winner)
    assert sorted(r["template"] for r in mine) == sorted(
        ["bid_submitted", "bid_revised", "bid_withdrawn", "bid_resubmitted", "result_won"])
    won = next(r for r in mine if r["template"] == "result_won")
    assert won["category"] == "essential" and won["params"] == {"auction_id": str(aid), "title": "Sealed test lot"}
    assert sorted(r["template"] for r in await outbox(db, other)) == ["bid_submitted", "result_closed"]
    admin_rows = await outbox(db, admin)
    assert sorted(r["template"] for r in admin_rows) == ["admin_closing", "admin_results"]

    every = json.dumps([r["params"] for r in mine + await outbox(db, other) + admin_rows])
    for amount in (SECRET, SECRET + 5, SECRET + 9, SECRET - 1):
        assert str(amount) not in every
    assert str(winner) not in json.dumps([r["params"] for r in await outbox(db, other) + admin_rows])


@pytest.mark.parametrize("type_, payload, template", [
    ("auction.ended", {"outcome": "winner", "your_bid_valid": True}, "result_closed"),
    ("auction.ended", {"outcome": "reserve_not_met", "your_bid_valid": True}, "result_reserve_not_met"),
    ("auction.ended", {"outcome": "winner", "your_bid_valid": False}, "result_not_considered"),
    ("auction.ended_withdrawn", {"bid_considered": False, "message": "m"}, "result_withdrawn"),
    ("auction.cancelled", {"reason": "Donor withdrew"}, "auction_cancelled"),
    ("auction.closing_soon", {"end_time": "2026-12-08T10:00:00Z", "bid_active": True}, "closing_reminder"),
    ("bid.submitted", {"revision": 3, "resubmitted": True}, "bid_resubmitted"),
    ("admin.auction_live", {"end_time": "2026-12-08T10:00:00Z"}, "admin_live"),
    ("admin.results_available", {"outcome": "no_bids", "total_bids": 0}, "admin_results"),
])
async def test_each_notification_variant_selects_its_template(db, type_, payload, template):
    me = await _user(db)
    await notify(db, me, type_, {**AUCTION, **payload})
    [row] = await outbox(db, me)
    assert row["template"] == template and not (set(row["params"]) & CONFIDENTIAL_KEYS)


async def test_unmapped_notifications_send_no_email(db):
    me = await _user(db)
    await notify(db, me, "auction.published", {**AUCTION, "status": "live"})    # broadcast stays in-app
    await notify(db, me, "test.anything", {})
    assert await outbox(db, me) == []


# --- duplicate prevention --------------------------------------------------------
async def test_one_outbox_row_per_notification(db):
    me = await _user(db)
    for _ in range(3):   # the same deduplicated event three times -> one notification -> one email
        await notify(db, me, "bid.withdrawn", {**AUCTION, "revision": 1}, key="bid.withdrawn:x:1")
    assert len(await outbox(db, me)) == 1
    nid = await db.scalar(text("select notification_id from public.email_outbox where user_id = :u"), {"u": me})
    with pytest.raises(DBAPIError, match="email_outbox_one_per_notification"):
        async with db.begin_nested():
            await db.execute(text("""insert into public.email_outbox (notification_id, user_id, template, category)
                                     values (:n, :u, 'bid_withdrawn', 'bid_receipts')"""), {"n": nid, "u": me})


# --- preferences -----------------------------------------------------------------
async def test_optional_categories_follow_preferences_and_default_on(db):
    off, default = await _user(db), await _user(db)
    await set_prefs(db, off, bid_receipts=False, closing_reminders=False, admin_lifecycle=False, owner_alerts=False)
    for uid in (off, default):
        await notify(db, uid, "bid.revised", {**AUCTION, "revision": 2})
        await notify(db, uid, "auction.closing_soon", {**AUCTION, "bid_active": True})
        await notify(db, uid, "admin.auction_live", AUCTION)
        await notify(db, uid, "owner.milestone", {"metric": "sealed_bids", "threshold": 10})
    assert {(r["template"], r["status"], r["skip_reason"]) for r in await outbox(db, off)} == {
        ("bid_revised", "skipped", "preference"), ("closing_reminder", "skipped", "preference"),
        ("admin_live", "skipped", "preference"), ("owner_milestone", "skipped", "preference")}
    assert {r["status"] for r in await outbox(db, default)} == {"queued"}          # no row = all on


async def test_essential_emails_ignore_preferences(db):
    me = await _user(db)
    await set_prefs(db, me, bid_receipts=False, closing_reminders=False, admin_lifecycle=False, owner_alerts=False)
    await notify(db, me, "auction.won", {**AUCTION, "amount": SECRET, "currency": "INR"})
    await notify(db, me, "auction.cancelled", {**AUCTION, "reason": "x"})
    await notify(db, me, "ai.quota_threshold", {"provider": "groq", "threshold": 100, "used": 100, "limit": 100})
    await notify(db, me, "ai.quota_threshold", {"provider": "groq", "threshold": 85, "used": 85, "limit": 100})
    rows = {r["template"]: r for r in await outbox(db, me)}
    for essential in ("result_won", "auction_cancelled", "owner_quota_limit"):
        assert (rows[essential]["category"], rows[essential]["status"]) == ("essential", "queued")
    assert (rows["owner_quota_warning"]["status"], rows["owner_quota_warning"]["skip_reason"]) == ("skipped", "preference")
    assert "amount" not in rows["result_won"]["params"] and "currency" not in rows["result_won"]["params"]


async def test_preferences_are_per_user(db):
    a, b = await _user(db), await _user(db)
    await set_prefs(db, a, bid_receipts=False)
    await notify(db, a, "bid.revised", {**AUCTION, "revision": 2})
    await notify(db, b, "bid.revised", {**AUCTION, "revision": 2})
    assert [r["status"] for r in await outbox(db, a)] == ["skipped"]
    assert [r["status"] for r in await outbox(db, b)] == ["queued"]


# --- account state and suppression ------------------------------------------------
async def test_suspended_deleted_suppressed_and_addressless_accounts_are_skipped_even_for_essential(db):
    suspended, deleted, suppressed, case_variant, blank, fine = [await _user(db) for _ in range(6)]
    await db.execute(text("update public.profiles set is_suspended = true where id = :u"), {"u": suspended})
    await db.execute(text("update public.profiles set is_suspended = true, deleted_at = now() where id = :u"),
                     {"u": deleted})
    await db.execute(text("insert into public.email_suppressions (email_sha256, reason) values (:h, 'hard_bounce')"),
                     {"h": sha(await email_of(db, suppressed))})
    # Suppression matches regardless of letter case and surrounding spaces.
    await db.execute(text("insert into public.email_suppressions (email_sha256, reason) values (:h, 'complaint')"),
                     {"h": sha(f"  {(await email_of(db, case_variant)).upper()} ")})
    await db.execute(text("update auth.users set email = null where id = :u"), {"u": blank})
    expected = {suspended: "suspended", deleted: "deleted", suppressed: "suppressed",
                case_variant: "suppressed", blank: "no_address", fine: None}
    for uid in expected:
        await notify(db, uid, "auction.won", {**AUCTION, "amount": SECRET})
    for uid, reason in expected.items():
        [row] = await outbox(db, uid)
        assert (row["status"], row["skip_reason"]) == (("skipped", reason) if reason else ("queued", None)), reason


# --- privacy constraints and failure isolation --------------------------------------
async def test_confidential_keys_can_never_be_stored_or_allow_listed(db):
    me = await _user(db)
    await notify(db, me, "bid.submitted", {**AUCTION, "revision": 1})
    nid = await db.scalar(text("select notification_id from public.email_outbox where user_id = :u"), {"u": me})
    await db.execute(text("delete from public.email_outbox where notification_id = :n"), {"n": nid})
    with pytest.raises(DBAPIError, match="email_outbox_no_confidential_params"):
        async with db.begin_nested():
            await db.execute(text("""insert into public.email_outbox (notification_id, user_id, template, category, params)
                                     values (:n, :u, 'result_won', 'essential', '{"amount": 1}')"""), {"n": nid, "u": me})
    with pytest.raises(DBAPIError, match="email_templates_map_no_confidential_keys"):
        async with db.begin_nested():
            await db.execute(text("update public.email_templates_map set param_keys = '{auction_id,amount}' "
                                  "where template = 'result_won'"))


async def test_an_email_failure_never_blocks_the_event(db):
    me = await _user(db)
    # Make every outbox insert fail (rolled back with the test), then write a notification.
    await db.execute(text("alter table public.email_outbox add constraint test_block_all check (false) not valid"))
    await notify(db, me, "auction.won", {**AUCTION, "amount": SECRET})
    assert await db.scalar(text("select count(*) from public.notifications where user_id = :u"), {"u": me}) == 1
    assert await outbox(db, me) == []


async def test_disabled_template_sends_nothing(db):
    me = await _user(db)
    await db.execute(text("update public.email_templates_map set enabled = false where template = 'bid_revised'"))
    await notify(db, me, "bid.revised", {**AUCTION, "revision": 2})
    assert await outbox(db, me) == []


async def test_every_selected_template_exists_for_its_notification_type(db):
    rows = (await db.execute(text("select template, notification_type from public.email_templates_map"))).all()
    mapped = dict(rows)
    for type_, payload in [("bid.submitted", {}), ("bid.submitted", {"resubmitted": True}), ("bid.revised", {}),
                           ("bid.withdrawn", {}), ("auction.won", {}), ("auction.ended", {}),
                           ("auction.ended", {"outcome": "reserve_not_met"}), ("auction.ended", {"your_bid_valid": False}),
                           ("auction.ended_withdrawn", {}), ("auction.cancelled", {}), ("auction.closing_soon", {}),
                           ("admin.auction_live", {}), ("admin.auction_closing", {}), ("admin.results_available", {}),
                           ("ai.quota_threshold", {"threshold": 100}), ("ai.quota_threshold", {"threshold": "bad"}),
                           ("owner.milestone", {})]:
        template = await db.scalar(text("select public.email_template_for(:t, cast(:p as jsonb))"),
                                   {"t": type_, "p": json.dumps(payload)})
        assert mapped.get(template) == type_, (type_, payload, template)
    assert await db.scalar(text("select public.email_template_for('auction.published', '{}')")) is None


async def test_old_notifications_were_not_back_filled(db):
    if not await db.scalar(text("select to_regclass('aurelot_test.applied') is not null")):
        pytest.skip("not the prepared test database")
    applied = await db.scalar(text("select applied_at from aurelot_test.applied where file = '022_email_outbox.sql'"))
    assert applied is not None
    assert await db.scalar(text(
        """select count(*) from public.email_outbox o join public.notifications n on n.id = o.notification_id
           where n.created_at < :t"""), {"t": applied}) == 0


# --- client access (RLS and grants) ---------------------------------------------------
async def as_client(db, role, user_id, sql, params=None):
    """Run one statement as a browser client inside a savepoint; returns rows or raises."""
    async with db.begin_nested():
        claims = {"role": role, **({"sub": str(user_id)} if user_id else {})}
        await db.execute(text("select set_config('request.jwt.claims', :c, true)"), {"c": json.dumps(claims)})
        await db.execute(text(f"set local role {role}"))
        result = await db.execute(text(sql), params or {})
        out = result.all() if result.returns_rows else result.rowcount
        await db.execute(text("reset role"))    # on error, the savepoint rollback undoes SET LOCAL instead
        return out


@pytest.mark.parametrize("role", ["anon", "authenticated"])
@pytest.mark.parametrize("table", ["email_outbox", "email_suppressions", "email_templates_map"])
async def test_backend_only_email_tables_refuse_clients(db, role, table):
    me = await _user(db)
    await notify(db, me, "auction.won", {**AUCTION})
    for sql in (f"select * from public.{table}", f"delete from public.{table}"):
        with pytest.raises(DBAPIError, match="permission denied"):
            await as_client(db, role, me if role == "authenticated" else None, sql)


async def test_users_see_and_change_only_their_own_preferences(db):
    me, other = await _user(db), await _user(db)
    await set_prefs(db, other, closing_reminders=True)
    # Create and change my own row.
    await as_client(db, "authenticated", me,
                    "insert into public.email_preferences (user_id, closing_reminders) values (:u, false)", {"u": me})
    rows = await as_client(db, "authenticated", me, "select user_id, closing_reminders from public.email_preferences")
    assert rows == [(me, False)]                                       # the other user's row is invisible
    assert await as_client(db, "authenticated", me,
                           "update public.email_preferences set closing_reminders = true") == 1   # only mine
    assert await db.scalar(text("select closing_reminders from public.email_preferences where user_id = :u"),
                           {"u": other}) is True
    # Cannot create a row for someone else, re-point a row, or touch it as anon.
    with pytest.raises(DBAPIError, match="row-level security"):
        await as_client(db, "authenticated", me,
                        "insert into public.email_preferences (user_id) values (:u)", {"u": other})
    with pytest.raises(DBAPIError, match="permission denied"):
        await as_client(db, "authenticated", me, "update public.email_preferences set user_id = :o", {"o": other})
    with pytest.raises(DBAPIError, match="permission denied"):
        await as_client(db, "anon", None, "select * from public.email_preferences")


async def test_clients_cannot_call_the_trigger_function(db):
    with pytest.raises(DBAPIError, match="permission denied"):
        await as_client(db, "authenticated", await _user(db), "select public.email_template_for('auction.won', '{}')")
