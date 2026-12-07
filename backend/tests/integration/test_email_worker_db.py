"""Step 3 Phases B + D against the ISOLATED test database: the email worker, preferences,
unsubscribe and the Owner's delivery view. Everything is rolled back. Nothing is sent:
the worker is driven with in-memory fake providers (and the real log adapter).

Pre-existing committed outbox rows in the test database are parked inside the rolled-back
transaction first, so each test only ever claims the rows it created."""

import inspect
import os
import uuid
from datetime import timedelta

import pytest
from sqlalchemy import text

from app.api.deps import CurrentUser
from app.core.errors import ConflictError, NotFoundError
from app.mail import modes, providers, tokens, worker
from app.services import email_center
from tests.integration.test_email_outbox_db import SECRET, email_of, notify, set_prefs, sha
from tests.integration.test_services_db import _user, db  # noqa: F401  (fixture)

pytestmark = [
    pytest.mark.integration,
    pytest.mark.skipif(os.getenv("RUN_DB_TESTS") != "1", reason="set RUN_DB_TESTS=1 to run"),
]

TOKEN_SECRET = "integration-test-token-secret"
AUCTION = {"auction_id": str(uuid.uuid4()), "title": "Brass lamp"}


def config(mode="log", max_attempts=3, allowlist=frozenset()):
    return modes.MailConfig(mode=mode, sender="AURELOT <no-reply@example.invalid>", allowlist=allowlist,
                            app_url="https://app.test", api_url="https://api.test/api/v1",
                            max_attempts=max_attempts, preview_dir=None)


class Recorder:
    """Fake provider: records what it was asked to send, or fails as told."""

    name = "fake"

    def __init__(self, fail: Exception | None = None):
        self.fail = fail
        self.sent: list[providers.OutgoingEmail] = []

    async def send(self, message):
        self.sent.append(message)
        if self.fail is not None:
            raise self.fail
        return providers.SendResult("fake", f"msg-{len(self.sent)}")


@pytest.fixture
async def clean(db):
    """Park every pre-existing committed row (inside the rolled-back transaction)."""
    await db.execute(text(
        """update public.email_outbox set next_attempt_at = 'infinity', locked_until = 'infinity'
           where status in ('queued', 'failed_retrying', 'sending')"""))
    return db


async def run(db, provider, cfg=None):
    return await worker.process_batch(db, provider, cfg or config(), TOKEN_SECRET, batch=50)


async def row_of(db, user_id, template=None):
    rows = (await db.execute(text(
        """select id, template, status, attempts, last_error, provider, provider_message_id, sent_at,
                  next_attempt_at > clock_timestamp() + interval '20 seconds' as backed_off, locked_until
           from public.email_outbox where user_id = :u and (cast(:t as text) is null or template = :t)"""),
        {"u": user_id, "t": template})).mappings().all()
    assert len(rows) == 1, rows
    return dict(rows[0])


# --- delivery ----------------------------------------------------------------------
async def test_worker_sends_once_with_the_address_resolved_at_send_time_and_no_amount(clean):
    db = clean
    me = await _user(db)
    await notify(db, me, "auction.won", {**AUCTION, "amount": SECRET, "currency": "INR"})
    fake = Recorder()
    assert await run(db, fake) == {"sent": 1, "retrying": 0, "dead": 0, "cancelled": 0}
    [message] = fake.sent
    assert message.to == await email_of(db, me) and message.template == "result_won"
    blob = message.subject + message.html + message.text
    assert str(SECRET) not in blob and "765,432" not in blob and "INR" not in blob
    assert "https://app.test/auctions/" + AUCTION["auction_id"] in message.text
    row = await row_of(db, me)
    assert (row["status"], row["attempts"], row["provider"], row["provider_message_id"]) == ("sent", 1, "fake", "msg-1")
    assert row["sent_at"] is not None and row["locked_until"] is None and row["last_error"] is None
    # Idempotent: nothing is due any more, so a second tick sends nothing.
    assert (await run(db, fake))["sent"] == 0 and len(fake.sent) == 1


async def test_log_mode_records_without_sending_anywhere(clean, caplog):
    db = clean
    me = await _user(db)
    await notify(db, me, "auction.cancelled", {**AUCTION, "reason": "private admin note"})
    caplog.set_level("INFO", logger="app.mail")
    assert (await run(db, providers.LogProvider()))["sent"] == 1
    row = await row_of(db, me)
    assert row["status"] == "sent" and row["provider"] == "log"
    assert await email_of(db, me) not in caplog.text


async def test_transient_failures_back_off_then_go_dead_at_the_attempt_limit(clean):
    db = clean
    me = await _user(db)
    await notify(db, me, "auction.won", AUCTION)
    flaky = Recorder(fail=providers.TransientEmailError("http_503"))
    cfg = config(max_attempts=2)
    assert (await run(db, flaky, cfg))["retrying"] == 1
    row = await row_of(db, me)
    assert (row["status"], row["attempts"], row["last_error"], row["backed_off"]) == ("failed_retrying", 1, "http_503", True)
    assert (await run(db, flaky, cfg))["retrying"] == 0           # not due yet: backoff respected
    await db.execute(text("update public.email_outbox set next_attempt_at = clock_timestamp() where id = :i"), {"i": row["id"]})
    assert (await run(db, flaky, cfg))["dead"] == 1
    row = await row_of(db, me)
    assert (row["status"], row["attempts"], row["last_error"]) == ("dead", 2, "http_503")
    # Every attempt used the same outbox id, i.e. the same provider Idempotency-Key.
    assert {m.outbox_id for m in flaky.sent} == {row["id"]}


async def test_permanent_failure_goes_dead_immediately(clean):
    db = clean
    me = await _user(db)
    await notify(db, me, "auction.won", AUCTION)
    assert (await run(db, Recorder(fail=providers.PermanentEmailError("http_422"))))["dead"] == 1
    row = await row_of(db, me)
    assert (row["status"], row["attempts"], row["last_error"]) == ("dead", 1, "http_422")


async def test_unexpected_errors_never_stop_the_batch(clean):
    db = clean
    a, b = await _user(db), await _user(db)
    await notify(db, a, "auction.won", AUCTION)
    await notify(db, b, "auction.won", AUCTION)

    class Boom(Recorder):
        async def send(self, message):
            self.sent.append(message)
            if len(self.sent) == 1:
                raise RuntimeError("bug")
            return providers.SendResult("fake", "ok")

    counts = await run(db, Boom())
    assert counts["sent"] == 1 and counts["retrying"] == 1
    statuses = sorted([(await row_of(db, a))["status"], (await row_of(db, b))["status"]])
    assert statuses == ["failed_retrying", "sent"]


# --- claiming ------------------------------------------------------------------------
async def test_claim_is_exclusive_and_an_expired_lease_is_reclaimed(clean):
    db = clean
    me = await _user(db)
    await notify(db, me, "auction.won", AUCTION)
    [claimed] = await worker.claim(db, 50)
    assert claimed["user_id"] == me and claimed["attempts"] == 1
    assert await worker.claim(db, 50) == []                         # leased: no second claim
    await db.execute(text("update public.email_outbox set locked_until = clock_timestamp() - interval '1 second' "
                          "where id = :i"), {"i": claimed["id"]})
    [again] = await worker.claim(db, 50)                            # crashed worker: lease expired
    assert again["id"] == claimed["id"] and again["attempts"] == 2


def test_claim_uses_skip_locked_so_parallel_workers_never_share_a_row():
    source = inspect.getsource(worker.claim).lower()
    assert "for update skip locked" in source and "status = 'sending'" in source


async def test_a_row_is_finished_only_once(clean):
    db = clean
    me = await _user(db)
    await notify(db, me, "auction.won", AUCTION)
    [claimed] = await worker.claim(db, 50)
    await worker._finish(db, claimed["id"], "status = 'sent', sent_at = clock_timestamp()", {})
    await worker._finish(db, claimed["id"], "status = 'dead', last_error = 'late'", {})   # stale worker
    row = await row_of(db, me)
    assert (row["status"], row["last_error"]) == ("sent", None)


async def test_skipped_rows_are_never_claimed(clean):
    db = clean
    me = await _user(db)
    await set_prefs(db, me, bid_receipts=False)
    await notify(db, me, "bid.submitted", {**AUCTION, "revision": 1})
    assert (await row_of(db, me))["status"] == "skipped"
    fake = Recorder()
    assert await run(db, fake) == {"sent": 0, "retrying": 0, "dead": 0, "cancelled": 0} and fake.sent == []


# --- send-time re-checks ---------------------------------------------------------------
async def test_account_changes_after_enqueue_cancel_the_email(clean):
    db = clean
    suspended, unsubscribed, suppressed, essential = [await _user(db) for _ in range(4)]
    for u in (suspended, suppressed, essential):
        await notify(db, u, "auction.won", AUCTION)
    await notify(db, unsubscribed, "bid.revised", {**AUCTION, "revision": 2})
    await set_prefs(db, essential, bid_receipts=False, closing_reminders=False)   # cannot block essential mail
    await db.execute(text("update public.profiles set is_suspended = true where id = :u"), {"u": suspended})
    await set_prefs(db, unsubscribed, bid_receipts=False)
    await db.execute(text("insert into public.email_suppressions (email_sha256, reason) values (:h, 'hard_bounce')"),
                     {"h": sha(await email_of(db, suppressed))})
    fake = Recorder()
    assert await run(db, fake) == {"sent": 1, "retrying": 0, "dead": 0, "cancelled": 3}
    assert [m.to for m in fake.sent] == [await email_of(db, essential)]
    assert (await row_of(db, suspended))["last_error"] == "recipient_suspended"
    assert (await row_of(db, unsubscribed))["last_error"] == "recipient_preference"
    assert (await row_of(db, suppressed))["last_error"] == "recipient_suppressed"


async def test_sandbox_holds_back_recipients_outside_the_allowlist(clean):
    db = clean
    held, allowed = await _user(db), await _user(db)
    await notify(db, held, "auction.won", AUCTION)
    await notify(db, allowed, "auction.won", AUCTION)
    inner = Recorder()
    sandbox = providers.SandboxProvider(inner, frozenset({(await email_of(db, allowed)).lower()}))
    counts = await run(db, sandbox, config(mode="sandbox"))
    assert counts["sent"] == 1 and counts["cancelled"] == 1
    assert [m.to for m in inner.sent] == [await email_of(db, allowed)]
    assert (await row_of(db, held))["last_error"] == "sandbox_not_allowlisted"
    assert (await row_of(db, allowed))["provider"] == "sandbox:fake"


async def test_optional_emails_carry_a_working_one_click_unsubscribe(clean):
    db = clean
    me = await _user(db)
    await notify(db, me, "bid.revised", {**AUCTION, "revision": 2})
    fake = Recorder()
    await run(db, fake)
    header = fake.sent[0].headers["List-Unsubscribe"]
    token = header.split("token=", 1)[1].rstrip(">")
    assert tokens.read_token(TOKEN_SECRET, token) == (me, "bid_receipts")
    await email_center.unsubscribe(db, TOKEN_SECRET, token)
    assert await db.scalar(text("select bid_receipts from public.email_preferences where user_id = :u"), {"u": me}) is False


async def test_mode_guard_detects_the_isolated_test_database(db):
    assert await modes.is_test_database(db) is True


async def the_owner(db):
    """The single Owner (a unique index allows only one, so tests use the existing test Owner)."""
    owner = await db.scalar(text("select id from public.profiles where role = 'owner' and deleted_at is null"))
    assert owner is not None
    return owner


# --- preferences and unsubscribe ---------------------------------------------------------
def principal(uid, role):
    from datetime import datetime, timezone
    return CurrentUser(id=uid, email=None, full_name="T", role=role, created_at=datetime.now(timezone.utc))


async def test_preferences_default_on_and_are_role_scoped(db):
    bidder = principal(await _user(db), "bidder")
    prefs = await email_center.get_preferences(db, bidder)
    assert [o["key"] for o in prefs["optional"]] == ["bid_receipts", "closing_reminders"]
    assert all(o["enabled"] for o in prefs["optional"]) and any("verification" in e for e in prefs["essential"])
    updated = await email_center.update_preferences(db, bidder, {"closing_reminders": False})
    assert {o["key"]: o["enabled"] for o in updated["optional"]} == {"bid_receipts": True, "closing_reminders": False}
    with pytest.raises(ConflictError):
        await email_center.update_preferences(db, bidder, {"owner_alerts": False})
    owner = principal(await the_owner(db), "owner")
    assert [o["key"] for o in (await email_center.get_preferences(db, owner))["optional"]] == ["admin_lifecycle", "owner_alerts"]


async def test_unsubscribe_is_idempotent_and_rejects_bad_tokens(db):
    me = await _user(db)
    token = tokens.make_token(TOKEN_SECRET, me, "closing_reminders")
    for _ in range(2):
        assert (await email_center.unsubscribe(db, TOKEN_SECRET, token))["unsubscribed"] is True
    row = (await db.execute(text("select bid_receipts, closing_reminders from public.email_preferences where user_id = :u"),
                            {"u": me})).one()
    assert tuple(row) == (True, False)                        # only that one category
    with pytest.raises(NotFoundError):
        await email_center.unsubscribe(db, "wrong-secret", token)
    with pytest.raises(NotFoundError):                         # valid signature, unknown user
        await email_center.unsubscribe(db, TOKEN_SECRET, tokens.make_token(TOKEN_SECRET, uuid.uuid4(), "bid_receipts"))


# --- Owner delivery view ------------------------------------------------------------------
async def test_delivery_overview_has_no_addresses_or_identities_and_retry_is_audited(clean):
    db = clean
    owner, me = await the_owner(db), await _user(db)
    await notify(db, me, "auction.won", AUCTION)
    await run(db, Recorder(fail=providers.PermanentEmailError("http_422")))
    overview = await email_center.delivery_overview(db, "log", 30)
    assert overview["by_status"]["dead"] >= 1 and overview["mode"] == "log"
    mine = [p for p in overview["problems"] if p["template"] == "result_won" and p["last_error"] == "http_422"]
    assert mine
    blob = repr(overview)
    assert str(me) not in blob and (await email_of(db, me)) not in blob and AUCTION["auction_id"] not in blob
    assert set(mine[0]) == {"id", "template", "category", "status", "attempts", "last_error", "next_attempt_at", "created_at"}

    row = await row_of(db, me)
    assert (await email_center.retry(db, owner, row["id"]))["status"] == "queued"
    again = await row_of(db, me)
    assert (again["status"], again["attempts"], again["last_error"]) == ("queued", 0, None)
    audited = await db.scalar(text("select count(*) from public.audit_logs where action = 'email.retried' "
                                   "and entity_id = :i and actor_id = :o"), {"i": str(row["id"]), "o": owner})
    assert audited == 1
    with pytest.raises(NotFoundError):                         # only failed rows can be retried
        await email_center.retry(db, owner, row["id"])
    assert (await run(db, Recorder()))["sent"] == 1


def test_backoff_constant_matches_the_documented_schedule():
    assert worker.backoff(1, 0) == timedelta(seconds=30) and worker.backoff(20, 0) == timedelta(hours=6)
