"""Step 2 notification events: unit level (no database).

Bid notices go to the bidder only and never carry an amount; scheduler wiring
notifies the creating Admin for each transition; milestone thresholds; and a source
scan proving the event writers never read sealed-bid data and always deduplicate."""

import ast
import contextlib
import inspect
import json
import uuid
from datetime import timedelta

import pytest

from app.repositories import notification_events as events
from app.services import lifecycle
from tests.test_withdrawal_unit import CIPHER, SECRET_AMOUNT, env, sealed, submit, user, withdraw  # noqa: F401 (fixture)


def _notes(fake, uid):
    return [n for n in fake.notes if n["user_id"] == uid]


# --- bid submitted / revised / withdrawn / re-submitted --------------------------
async def test_bid_lifecycle_notifies_only_the_bidder_without_amounts(env):
    aid, fake, _ = env
    fake.auction["title"] = "Brass lamp"
    u, other = user(), user()
    await submit(aid, u)
    await submit(aid, u)                     # revision 2
    await withdraw(aid, u)
    await submit(aid, u)                     # re-submission (revision 3)
    await submit(aid, other)

    mine = _notes(fake, u.id)
    assert [(n["type"], n["payload"]["revision"]) for n in mine] == [
        ("bid.submitted", 1), ("bid.revised", 2), ("bid.withdrawn", 2), ("bid.submitted", 3)]
    assert [n["payload"].get("resubmitted") for n in mine] == [False, False, None, True]
    assert all(n["payload"]["auction_id"] == str(aid) and n["payload"]["title"] == "Brass lamp" for n in mine)
    # Each notice names only the recipient's own event; nothing about amounts or other bidders.
    blob = json.dumps(fake.notes, default=str)
    assert str(SECRET_AMOUNT) not in blob and "amount" not in blob and "nonce" not in blob and "commitment" not in blob
    assert str(other.id) not in json.dumps(mine, default=str)
    assert len(_notes(fake, other.id)) == 1
    # Every bid notice is deduplicated by bid id + revision.
    keys = [n["dedupe_key"] for n in mine]
    assert len(set(keys)) == len(keys) and all(k and k.startswith("bid.") for k in keys)


async def test_retried_submission_does_not_notify_twice(env):
    aid, fake, _ = env
    u = user()
    payload = sealed(aid, u.id)
    first = await submit(aid, u, payload)
    again = await submit(aid, u, payload)    # same commitment: idempotent retry
    assert again.duplicate and first.bid_id == again.bid_id
    assert [n["type"] for n in _notes(fake, u.id)] == ["bid.submitted"]


async def test_rejected_bid_creates_no_notification(env):
    aid, fake, _ = env
    fake.auction["is_open"] = False
    with pytest.raises(Exception):
        await submit(aid, user())
    assert fake.notes == []


# --- scheduler wiring ------------------------------------------------------------
@pytest.fixture
def tick(monkeypatch):
    rec = {"admin": [], "leads": []}

    @contextlib.asynccontextmanager
    async def no_tx(session):
        yield session

    async def nothing(*_a, **_k):
        return []

    async def notify_admin(_s, kind, ids):
        rec["admin"].append((kind, list(ids)))
        return len(ids)

    async def reminders(_s, lead):
        rec["leads"].append(lead)
        return 3

    monkeypatch.setattr(lifecycle, "unit_of_work", no_tx)
    monkeypatch.setattr(lifecycle.audit, "record", nothing)
    monkeypatch.setattr(lifecycle.bids_repo, "notify_withdrawn_at_close", nothing)
    monkeypatch.setattr(lifecycle.events, "notify_admin", notify_admin)
    monkeypatch.setattr(lifecycle.events, "send_closing_reminders", reminders)
    return rec


async def test_tick_notifies_the_admin_for_each_transition_and_sends_reminders(tick, monkeypatch):
    live, closing, closed = uuid.uuid4(), uuid.uuid4(), uuid.uuid4()
    for name, ids in (("activate_due", [live]), ("begin_closing_due", [closing]), ("finalize_without_bids", [closed])):
        async def f(_s, ids=ids):
            return ids
        monkeypatch.setattr(lifecycle.repo, name, f)
    counts = await lifecycle.run_tick(None)
    assert tick["admin"] == [(events.ADMIN_LIVE, [live]), (events.ADMIN_CLOSING, [closing]),
                             (events.ADMIN_RESULTS, [closed])]
    assert tick["leads"] == [timedelta(hours=24)] and counts["reminders"] == 3


async def test_reminders_can_be_disabled(tick, monkeypatch):
    for name in ("activate_due", "begin_closing_due", "finalize_without_bids"):
        async def f(_s):
            return []
        monkeypatch.setattr(lifecycle.repo, name, f)
    counts = await lifecycle.run_tick(None, reminder_lead=None)
    assert tick["leads"] == [] and counts["reminders"] == 0


async def test_notify_admin_rejects_unknown_kinds_and_skips_empty_batches():
    with pytest.raises(ValueError):
        await events.notify_admin(None, "admin.anything", [uuid.uuid4()])
    assert await events.notify_admin(None, events.ADMIN_LIVE, []) == 0  # no query for an empty batch


# --- milestones ------------------------------------------------------------------
@pytest.mark.parametrize("count, expected", [(0, None), (9, None), (10, 10), (24, 10), (25, 25), (120, 100),
                                             (999, 500), (1000, 1000), (10**7, 100000)])
def test_only_the_highest_reached_threshold_is_used(count, expected):
    assert events.highest_threshold(count) == expected


def test_milestone_metrics_are_real_counts_excluding_demo_listings():
    assert set(events.MILESTONE_METRICS) == {"registered_accounts", "sealed_bids", "auctions_sold"}
    assert "catalog_key is null" in events.MILESTONE_METRICS["sealed_bids"]
    assert "catalog_key is null" in events.MILESTONE_METRICS["auctions_sold"]


# --- confidentiality and exactly-once, by construction ---------------------------
def test_event_writers_never_touch_sealed_data_and_always_deduplicate():
    # Scan only the SQL (string literals containing a statement), not comments or docstrings.
    tree = ast.parse(inspect.getsource(events))
    sql = [n.value for n in ast.walk(tree) if isinstance(n, ast.Constant) and isinstance(n.value, str)
           and ("select" in n.value or "insert" in n.value)]
    sql += [part.value for n in ast.walk(tree) if isinstance(n, ast.JoinedStr)
            for part in n.values if isinstance(part, ast.Constant)]
    src = " ".join(sql).lower()
    assert "insert into public.notifications" in src
    for forbidden in ("ciphertext", "revealed_amount", "revealed_nonce", "clearing_price", "winner_id",
                      "winner_bid_id", "commitment", "full_name", "email"):
        assert forbidden not in src, forbidden
    module = inspect.getsource(events)
    inserts = module.count("insert into public.notifications")
    assert inserts == 3 and module.count("{ON_CONFLICT}") == inserts


def test_auctions_sold_milestone_matches_the_reveal_engines_sale_outcome():
    from app.services.bid_reveal import RevealedBid, select_winner
    from datetime import UTC, datetime
    winner, outcome = select_winner([RevealedBid(uuid.uuid4(), uuid.uuid4(), 5_000, "n", datetime.now(UTC), True, None)], None)
    assert winner is not None
    assert f"r.outcome = '{outcome}'" in events.MILESTONE_METRICS["auctions_sold"]
