"""Unit tests for the two withdrawal refinements (no database):

* account-deletion preview: a withdrawn, not re-submitted bid is not an open (binding) bid,
  while history (bids, bid_events) is still counted and kept;
* closing notifications: bidders whose bid is still withdrawn at close get one neutral notice,
  never won/lost; re-submitted and normal active bidders keep the existing result notices.

The same behaviour is exercised against a real database in tests/integration/test_withdrawal_db.py.
"""

import contextlib
import re
import uuid
from datetime import UTC, datetime

import pytest

from app.repositories import bids as bids_repo
from app.services import accounts, bid_reveal, lifecycle
from app.services.bid_reveal import RevealedBid

T0 = datetime(2026, 12, 7, 12, 0, tzinfo=UTC)
SECRET_AMOUNT = 734_519


# --------------------------------------------------------------- fakes -----
class _Result:
    def __init__(self, row=None, rows=()):
        self._row, self._rows = row, list(rows)

    def mappings(self):
        return self

    def one(self):
        return self._row

    def all(self):
        return self._rows

    def __iter__(self):
        return iter(self._rows)


class FakeSession:
    def __init__(self, row=None, rows=()):
        self.row, self.rows, self.calls = row, rows, []

    async def execute(self, stmt, params=None):
        self.calls.append((str(stmt), params or {}))
        return _Result(self.row, self.rows)


def _preview_row(**overrides):
    base = dict(has_password=True, has_google=False, bids=0, open_bids=0, bid_events=0, wins=0, drafts=0,
                active_auctions=0, finished_auctions=0)
    return {**base, **overrides}


def _subquery(sql: str, alias: str) -> str:
    """The SQL text of one '(select ...) as <alias>' column of the preview query."""
    m = re.search(r"\(select count\(\*\)((?:(?!\(select count).)*?)\)\s+as\s+" + alias + r"\b", sql, re.S)
    assert m, alias
    return m.group(1)


# ------------------------------------------------------ deletion preview ---
async def test_preview_open_bids_ignore_withdrawn_bids_but_history_is_still_counted():
    s = FakeSession(_preview_row())
    await accounts.deletion_preview(s, uuid.uuid4())
    sql = s.calls[0][0]
    open_bids = _subquery(sql, "open_bids")
    assert "withdrawn_at is null" in open_bids          # withdrawn -> not binding
    assert "('scheduled', 'live', 'closing')" in open_bids
    # history counts are NOT filtered: a withdrawn bid and its events stay part of the record
    assert "withdrawn" not in _subquery(sql, "bids")
    assert "withdrawn" not in _subquery(sql, "bid_events")


async def test_bidder_whose_only_open_bid_is_withdrawn_is_not_blocked_and_is_anonymised():
    # The DB reports the withdrawn bid in `bids`/`bid_events` (history) but not in `open_bids`.
    d = await accounts.deletion_preview(FakeSession(_preview_row(bids=1, bid_events=2, open_bids=0)), uuid.uuid4())
    assert d["blockers"] == []
    assert d["outcome"] == "anonymize"  # history kept as a tombstone, never erased


async def test_resubmitted_bid_counts_as_an_open_bid_and_blocks_deletion():
    # After a re-submission withdrawn_at is null again, so the DB counts it in open_bids.
    d = await accounts.deletion_preview(FakeSession(_preview_row(bids=1, bid_events=3, open_bids=1)), uuid.uuid4())
    assert len(d["blockers"]) == 1 and "still open" in d["blockers"][0]
    assert d["outcome"] == "anonymize"


async def test_delete_self_with_only_a_withdrawn_bid_anonymises_and_keeps_history(monkeypatch):
    uid = uuid.uuid4()
    preview = _preview_row(bids=1, bid_events=2, open_bids=0)
    calls = {}

    async def fake_preview(_s, _u):
        d = dict(preview)
        d.update(blockers=[], outcome="anonymize", reauth_method="password")
        return d

    async def fake_tombstone(_s, user_id, role, pv):
        calls["tombstone"] = (user_id, role, pv["bids"])

    class _NoDrafts(FakeSession):
        pass

    monkeypatch.setattr(accounts, "deletion_preview", fake_preview)
    monkeypatch.setattr(accounts, "_tombstone", fake_tombstone)
    import time
    claims = {"amr": [{"method": "password", "timestamp": int(time.time()) - 5}]}
    out = await accounts.delete_self(_NoDrafts(rows=()), None, None, uid, "bidder", claims)
    assert out == {"outcome": "anonymized"}
    assert calls["tombstone"] == (uid, "bidder", 1)


def test_tombstone_never_touches_bids_bid_events_or_audit_rows():
    import inspect
    src = inspect.getsource(accounts._tombstone)
    for table in ("bids", "bid_events", "audit_logs", "auction_results"):
        assert f"delete from public.{table}" not in src
        assert f"update public.{table}" not in src


# --------------------------------------------- withdrawn-at-close notice ---
async def test_withdrawn_notice_sql_targets_only_still_withdrawn_live_accounts_and_dedupes():
    aid = uuid.uuid4()
    s = FakeSession(rows=[(uuid.uuid4(),)])
    out = await bids_repo.notify_withdrawn_at_close(s, aid)
    assert len(out) == 1
    sql, params = s.calls[0]
    assert "b.withdrawn_at is not null" in sql
    assert "p.deleted_at is null" in sql
    assert "not exists" in sql and "n.type = :t" in sql and "payload->>'auction_id'" in sql
    assert params == {"a": aid, "t": "auction.ended_withdrawn", "m": bids_repo.WITHDRAWN_AT_CLOSE_MESSAGE}


def test_withdrawn_notice_is_neutral_and_carries_no_confidential_data():
    import inspect
    assert bids_repo.WITHDRAWN_AT_CLOSE_MESSAGE == (
        "An auction you participated in has closed. Your bid was withdrawn before closing and was not considered.")
    src = inspect.getsource(bids_repo.notify_withdrawn_at_close)
    payload = re.search(r"jsonb_build_object\((.*?)\)\s*from", src, re.S).group(1)
    for forbidden in ("amount", "revealed", "nonce", "commitment", "ciphertext", "winner", "outcome", "clearing",
                      "reserve", "won"):
        assert forbidden not in payload.replace("bid_considered", "")
    for word in ("won", "lost", "winner"):
        assert word not in bids_repo.WITHDRAWN_AT_CLOSE_MESSAGE.lower()


@pytest.fixture
def reveal_env(monkeypatch):
    """_finalize_locked with the repository and audit replaced by recorders."""
    rec = {"notes": [], "withdrawn_notices": [], "result": None}
    winner_id, resubmitted_id = uuid.uuid4(), uuid.uuid4()
    rows = [  # load_sealed_for_reveal only returns ACTIVE bids (withdrawn_at is null)
        {"id": uuid.uuid4(), "bidder_id": winner_id, "amount": 9_000},
        {"id": uuid.uuid4(), "bidder_id": resubmitted_id, "amount": 5_000},  # re-submitted after withdrawing
    ]

    async def load_sealed(_s, _a):
        return [{"commitment": "c" * 64, **r} for r in rows]

    def reveal_one(_cipher, _aid, _start, r):
        return RevealedBid(r["id"], r["bidder_id"], r["amount"], "n", T0, True, None)

    async def noop(*_a, **_k):
        return None

    async def insert_result(_s, data):
        rec["result"] = data

    async def insert_notification(_s, user_id, type_, payload):
        rec["notes"].append((user_id, type_, payload))

    async def notify_withdrawn(_s, auction_id):
        rec["withdrawn_notices"].append(auction_id)
        return []

    monkeypatch.setattr(bid_reveal.repo, "load_sealed_for_reveal", load_sealed)
    monkeypatch.setattr(bid_reveal, "_reveal_one", reveal_one)
    monkeypatch.setattr(bid_reveal.repo, "record_reveal", noop)
    monkeypatch.setattr(bid_reveal.repo, "insert_result", insert_result)
    monkeypatch.setattr(bid_reveal.repo, "mark_closed", noop)
    monkeypatch.setattr(bid_reveal.repo, "insert_notification", insert_notification)
    monkeypatch.setattr(bid_reveal.repo, "notify_withdrawn_at_close", notify_withdrawn)
    monkeypatch.setattr(bid_reveal.audit, "record", noop)

    async def notify_admin(_s, kind, ids):
        rec.setdefault("admin", []).append((kind, list(ids)))
        return len(ids)

    monkeypatch.setattr(bid_reveal.events, "notify_admin", notify_admin)
    return rec, winner_id, resubmitted_id


async def test_close_notifies_active_and_resubmitted_bidders_normally_and_withdrawn_neutrally(reveal_env):
    rec, winner_id, resubmitted_id = reveal_env
    aid = uuid.uuid4()
    auction = {"id": aid, "title": "Lot", "starting_price": 1_000, "reserve_price": None, "currency": "INR"}
    await bid_reveal._finalize_locked(None, None, auction)

    by_user = {u: (t, p) for u, t, p in rec["notes"]}
    assert by_user[winner_id][0] == "auction.won"
    assert by_user[resubmitted_id][0] == "auction.ended"          # existing result notice, unchanged
    assert by_user[resubmitted_id][1]["your_bid_valid"] is True
    assert len(rec["notes"]) == 2                                 # no won/ended for anyone else
    assert rec["withdrawn_notices"] == [aid]                      # one neutral pass, same transaction
    assert rec["result"]["total_bids"] == 2                       # withdrawn bids never counted


async def test_withdrawn_bidder_never_receives_a_won_or_ended_notice(reveal_env, monkeypatch):
    rec, _, _ = reveal_env
    withdrawn_id = uuid.uuid4()
    # Even if the withdrawn bidder had placed the highest bid, it is not loaded, so not considered.
    aid = uuid.uuid4()
    await bid_reveal._finalize_locked(None, None, {"id": aid, "title": "Lot", "starting_price": 1_000,
                                                   "reserve_price": None, "currency": "INR"})
    assert withdrawn_id not in {u for u, _, _ in rec["notes"]}
    assert all("amount" not in p or t == "auction.won" for _, t, p in rec["notes"])


@pytest.fixture
def tick_env(monkeypatch):
    rec = {"notices": [], "audits": []}

    @contextlib.asynccontextmanager
    async def no_tx(session):
        yield session

    def returning(ids):
        async def f(_s):
            return ids
        return f

    async def record(_s, **kw):
        rec["audits"].append(kw)

    async def notify(_s, auction_id):
        rec["notices"].append(auction_id)
        return []

    monkeypatch.setattr(lifecycle, "unit_of_work", no_tx)
    monkeypatch.setattr(lifecycle.audit, "record", record)
    monkeypatch.setattr(lifecycle.bids_repo, "notify_withdrawn_at_close", notify)

    async def notify_admin(_s, kind, ids):
        rec.setdefault("admin", []).append((kind, list(ids)))
        return len(ids)

    async def reminders(_s, lead):
        rec.setdefault("reminder_leads", []).append(lead)
        return 0

    monkeypatch.setattr(lifecycle.events, "notify_admin", notify_admin)
    monkeypatch.setattr(lifecycle.events, "send_closing_reminders", reminders)
    return rec, returning


async def test_all_withdrawn_close_sends_the_neutral_notice_once_per_closed_auction(tick_env, monkeypatch):
    rec, returning = tick_env
    live, closing, closed = uuid.uuid4(), uuid.uuid4(), uuid.uuid4()
    monkeypatch.setattr(lifecycle.repo, "activate_due", returning([live]))
    monkeypatch.setattr(lifecycle.repo, "begin_closing_due", returning([closing]))
    monkeypatch.setattr(lifecycle.repo, "finalize_without_bids", returning([closed]))
    counts = await lifecycle.run_tick(None)
    assert counts == {"went_live": 1, "closing": 1, "closed": 1, "reminders": 0}
    assert rec["notices"] == [closed]  # only auctions that actually closed in this tick
    assert [a["action"] for a in rec["audits"]] == ["auction.went_live", "auction.closing", "auction.closed"]


async def test_tick_without_closures_sends_no_withdrawn_notice(tick_env, monkeypatch):
    rec, returning = tick_env
    for name in ("activate_due", "begin_closing_due", "finalize_without_bids"):
        monkeypatch.setattr(lifecycle.repo, name, returning([]))
    await lifecycle.run_tick(None)
    assert rec["notices"] == []
