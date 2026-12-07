"""Withdrawal, re-submission, My Bids, public detail and categories: unit level.

The service logic runs against an in-memory fake of the bids repository (no
database). The database guard itself is covered by tests/integration/test_withdrawal_db.py.
"""

import contextlib
import os
import uuid
from datetime import UTC, datetime, timedelta

import pytest

from app.api.deps import CurrentUser, get_current_user
from app.core.bid_crypto import BidCipher, compute_commitment
from app.core.errors import ConflictError, NotFoundError, PermissionDeniedError, ServiceUnavailableError
from app.repositories import bids as bids_repo, lifecycle as lifecycle_repo
from app.schemas.auction import CATEGORIES, AuctionPublicDetail
from app.schemas.bid import BidSubmit, MyBidEvent, MyBidSummary, WithdrawalReceipt
from app.services import bidding, my_bids

T0 = datetime(2026, 12, 7, 12, 0, tzinfo=UTC)
CIPHER = BidCipher({1: os.urandom(32)}, 1)
SECRET_AMOUNT = 734_519


def user(role="bidder"):
    return CurrentUser(id=uuid.uuid4(), email=None, full_name="U", role=role, created_at=T0)


def sealed(aid, uid, amount=SECRET_AMOUNT):
    nonce = os.urandom(32).hex()
    return BidSubmit(amount=amount, nonce=nonce, commitment=compute_commitment(aid, uid, amount, nonce))


class FakeRepo:
    """Minimal in-memory stand-in for app.repositories.bids (one bid row per bidder per auction)."""

    def __init__(self, auction):
        self.auction = auction
        self.rows: dict[tuple, dict] = {}
        self.events: list[dict] = []
        self.notes: list[dict] = []

    async def lock_auction_for_bidding(self, _s, auction_id):
        return self.auction if self.auction and self.auction["id"] == auction_id else None

    async def get_for_update(self, _s, auction_id, bidder_id):
        row = self.rows.get((auction_id, bidder_id))
        return dict(row) if row else None

    async def commitment_used_before(self, _s, auction_id, bidder_id, commitment):
        return any(e["auction_id"] == auction_id and e["bidder_id"] == bidder_id and e["commitment"] == commitment
                   for e in self.events)

    def _find(self, bid_id):
        return next(r for r in self.rows.values() if r["id"] == bid_id)

    async def insert_bid(self, _s, data):
        row = {"id": uuid.uuid4(), "auction_id": data["auction_id"], "bidder_id": data["bidder_id"], "revision": 1,
               "commitment": data["commitment"], "submitted_at": T0, "first_submitted_at": T0,
               "withdrawn_at": None, "withdrawn_revision": None}
        self.rows[(data["auction_id"], data["bidder_id"])] = row
        return dict(row)

    async def revise_bid(self, _s, bid_id, data):
        row = self._find(bid_id)
        row.update(commitment=data["commitment"], revision=row["revision"] + 1,
                   submitted_at=row["submitted_at"] + timedelta(seconds=1), withdrawn_at=None, withdrawn_revision=None)
        return dict(row)

    async def mark_withdrawn(self, _s, bid_id):
        row = self._find(bid_id)
        row.update(withdrawn_at=T0 + timedelta(minutes=5), withdrawn_revision=row["revision"])
        return dict(row)

    async def insert_event(self, _s, **kw):
        self.events.append(kw)

    async def insert_notification(self, _s, user_id, type_, payload, dedupe_key=None):
        if dedupe_key and any(n["user_id"] == user_id and n["dedupe_key"] == dedupe_key for n in self.notes):
            return  # mirrors the unique (user_id, dedupe_key) index
        self.notes.append({"user_id": user_id, "type": type_, "payload": payload, "dedupe_key": dedupe_key})


@pytest.fixture
def env(monkeypatch):
    aid = uuid.uuid4()
    fake = FakeRepo({"id": aid, "status": "live", "is_open": True, "starting_price": 1_000})
    audits: list[dict] = []

    @contextlib.asynccontextmanager
    async def no_tx(session):
        yield session

    async def record(_s, **kw):
        audits.append(kw)

    for name in ("lock_auction_for_bidding", "get_for_update", "commitment_used_before", "insert_bid",
                 "revise_bid", "mark_withdrawn", "insert_event", "insert_notification"):
        monkeypatch.setattr(bidding.repo, name, getattr(fake, name))
    monkeypatch.setattr(bidding, "unit_of_work", no_tx)
    monkeypatch.setattr(bidding.audit, "record", record)
    return aid, fake, audits


async def submit(aid, u, payload=None):
    return await bidding.submit_bid(None, CIPHER, u, aid, payload or sealed(aid, u.id),
                                    client_ip="203.0.113.7", user_agent="pytest")


async def withdraw(aid, u, cipher=CIPHER):
    return await bidding.withdraw_bid(None, cipher, u, aid, client_ip="203.0.113.7", user_agent="pytest")


# --- withdrawal ---------------------------------------------------------------
async def test_own_active_bid_can_be_withdrawn(env):
    aid, fake, audits = env
    u = user()
    r1 = await submit(aid, u)
    w = await withdraw(aid, u)
    assert isinstance(w, WithdrawalReceipt)
    assert w.bid_id == r1.bid_id and w.withdrawn_revision == 1 and w.commitment == r1.commitment
    assert w.revisions_remaining == bidding.MAX_REVISIONS - 1
    assert fake.events[-1]["event"] == "withdrawn" and fake.events[-1]["revision"] == 1
    assert fake.events[-1]["commitment"] == r1.commitment
    assert audits[-1]["action"] == "bid.withdrawn" and audits[-1]["actor_id"] == u.id


async def test_withdrawal_audit_and_event_never_contain_amount_or_nonce(env):
    aid, fake, audits = env
    u = user()
    payload = sealed(aid, u.id)
    await submit(aid, u, payload)
    w = await withdraw(aid, u)
    blob = repr(audits) + repr(fake.events) + w.model_dump_json()
    assert str(SECRET_AMOUNT) not in blob and payload.nonce not in blob
    assert set(audits[-1]["metadata"]) == {"bid_id", "revision"}
    assert "203.0.113.7" not in repr(fake.events)  # IP is pseudonymised
    assert not {"amount", "nonce"} & set(WithdrawalReceipt.model_fields)


async def test_bid_of_another_bidder_cannot_be_withdrawn(env):
    aid, _, _ = env
    await submit(aid, user())
    with pytest.raises(NotFoundError) as exc:
        await withdraw(aid, user())  # the bid row is looked up by the CALLER's id only
    assert exc.value.code == "no_bid"


@pytest.mark.parametrize("role", ["admin", "owner"])
async def test_admin_and_owner_cannot_withdraw(env, role):
    aid, fake, _ = env
    with pytest.raises(PermissionDeniedError):
        await withdraw(aid, user(role))
    assert fake.events == []


async def test_duplicate_withdrawal_is_refused(env):
    aid, fake, _ = env
    u = user()
    await submit(aid, u)
    await withdraw(aid, u)
    with pytest.raises(ConflictError) as exc:
        await withdraw(aid, u)
    assert exc.value.code == "already_withdrawn"
    assert [e["event"] for e in fake.events] == ["submitted", "withdrawn"]


@pytest.mark.parametrize("status, is_open, code", [
    ("live", False, "bidding_closed"),       # past the deadline on the DATABASE clock
    ("closing", False, "bidding_closed"),
    ("closed", False, "bidding_closed"),
    ("cancelled", True, "bidding_closed"),
    ("scheduled", True, "bidding_not_open"),
])
async def test_withdrawal_outside_live_window_is_refused(env, status, is_open, code):
    aid, fake, _ = env
    u = user()
    await submit(aid, u)
    fake.auction.update(status=status, is_open=is_open)
    with pytest.raises(ConflictError) as exc:
        await withdraw(aid, u)
    assert exc.value.code == code
    assert fake.rows[(aid, u.id)]["withdrawn_at"] is None


async def test_withdrawal_on_unknown_or_draft_auction_is_404(env):
    aid, fake, _ = env
    with pytest.raises(NotFoundError):
        await withdraw(uuid.uuid4(), user())
    fake.auction["status"] = "draft"
    with pytest.raises(NotFoundError):
        await withdraw(aid, user())


async def test_withdrawal_without_bid_is_404(env):
    aid, _, _ = env
    with pytest.raises(NotFoundError):
        await withdraw(aid, user())


async def test_withdrawal_fails_closed_without_keys(env):
    aid, _, _ = env
    with pytest.raises(ServiceUnavailableError):
        await withdraw(aid, user(), cipher=None)


# --- re-submission after withdrawal --------------------------------------------
async def test_resubmission_is_a_new_revision_that_clears_the_withdrawal(env):
    aid, fake, audits = env
    u = user()
    r1 = await submit(aid, u)
    await withdraw(aid, u)
    r2 = await submit(aid, u)
    assert r2.bid_id == r1.bid_id and r2.revision == 2 and r2.commitment != r1.commitment
    assert not r2.withdrawn and r2.withdrawn_at is None
    assert [(e["event"], e["revision"]) for e in fake.events] == [("submitted", 1), ("withdrawn", 1), ("resubmitted", 2)]
    assert audits[-1]["action"] == "bid.resubmitted"


async def test_resubmitting_the_withdrawn_commitment_is_a_replay(env):
    aid, fake, _ = env
    u = user()
    payload = sealed(aid, u.id)
    await submit(aid, u, payload)
    await withdraw(aid, u)
    with pytest.raises(ConflictError) as exc:
        await submit(aid, u, payload)  # same nonce: never accepted as a duplicate of a withdrawn bid
    assert exc.value.code == "commitment_reused"
    assert fake.rows[(aid, u.id)]["withdrawn_at"] is not None  # withdrawal stays until a NEW bid is accepted


async def test_withdrawal_stays_when_resubmission_is_rejected(env):
    aid, fake, _ = env
    u = user()
    await submit(aid, u)
    await withdraw(aid, u)
    fake.auction["is_open"] = False
    with pytest.raises(ConflictError) as exc:
        await submit(aid, u)
    assert exc.value.code == "bidding_closed"
    assert fake.rows[(aid, u.id)]["withdrawn_at"] is not None


async def test_resubmissions_count_toward_the_revision_limit(env):
    aid, fake, _ = env
    u = user()
    await submit(aid, u)
    fake.rows[(aid, u.id)]["revision"] = bidding.MAX_REVISIONS
    await withdraw(aid, u)
    with pytest.raises(ConflictError) as exc:
        await submit(aid, u)
    assert exc.value.code == "revision_limit"


async def test_identical_retry_of_active_bid_is_still_idempotent(env):
    aid, fake, _ = env
    u = user()
    payload = sealed(aid, u.id)
    await submit(aid, u, payload)
    again = await submit(aid, u, payload)
    assert again.duplicate and again.revision == 1 and len(fake.events) == 1


# --- closing: withdrawn bids are never eligible ----------------------------------
def test_reveal_engine_never_loads_or_waits_for_withdrawn_bids():
    import inspect
    load_sql = inspect.getsource(bids_repo.load_sealed_for_reveal)
    pick_sql = inspect.getsource(bids_repo.lock_next_closing_auction_with_bids)
    no_bid_sql = inspect.getsource(lifecycle_repo.finalize_without_bids)
    assert "withdrawn_at is null" in load_sql      # never decrypted, never counted, not in commitments_root
    assert "withdrawn_at is null" in pick_sql
    assert "withdrawn_at is null" in no_bid_sql    # all withdrawn -> closed as 'no_bids'


def test_my_bids_queries_never_read_sealed_columns():
    import inspect
    src = inspect.getsource(bids_repo.list_mine) + bids_repo._MY_BID_COLUMNS + inspect.getsource(bids_repo.list_my_events)
    for forbidden in ("ciphertext", "b.iv", "revealed_nonce", "ip_hash", "ua_hash"):
        assert forbidden not in src
    assert "where b.bidder_id = :u" in src and "bidder_id = :u" in inspect.getsource(bids_repo.list_my_events)


# --- My Bids ---------------------------------------------------------------------
class _Storage:
    def public_url(self, path):
        return f"https://storage.example/{path}"


def _my_row(status, **extra):
    base = {
        "bid_id": uuid.uuid4(), "auction_id": uuid.uuid4(), "revision": 3, "commitment": "ab" * 32,
        "first_submitted_at": T0, "submitted_at": T0, "withdrawn_at": None,
        "title": "Lot", "status": status, "category": "Art", "starting_price": 1000, "currency": "INR",
        "start_time": T0, "end_time": T0, "primary_image_path": "a/b.webp",
        "has_result": status == "closed", "outcome": "winner" if status == "closed" else None,
        "clearing_price": 5000 if status == "closed" else None, "finalized_at": T0 if status == "closed" else None,
        "won": status == "closed", "my_amount": 5000 if status == "closed" else None,
        "my_bid_verified": True if status == "closed" else None, "my_rank": 1 if status == "closed" else None,
    }
    return {**base, **extra}


@pytest.mark.parametrize("status", ["live", "closing", "cancelled"])
def test_my_bids_never_carry_an_amount_before_official_closure(status):
    # Even if a row somehow carried a value, nothing amount-like is emitted before 'closed'.
    s = my_bids._summary(_my_row(status, my_amount=SECRET_AMOUNT, has_result=True), _Storage())
    assert s.result is None and str(SECRET_AMOUNT) not in s.model_dump_json()
    assert not {"amount", "my_amount"} & set(MyBidSummary.model_fields)


def test_my_bids_show_own_outcome_after_closure_and_withdrawn_state():
    s = my_bids._summary(_my_row("closed"), _Storage())
    assert s.is_closed and s.result.won and s.result.my_rank == 1 and s.result.my_amount == 5000
    assert s.primary_image_url == "https://storage.example/a/b.webp" and s.revisions_remaining == 47
    w = my_bids._summary(_my_row("live", withdrawn_at=T0), _Storage())
    assert w.withdrawn and w.withdrawn_at == T0 and w.result is None


async def test_my_bids_list_uses_the_callers_id_and_paginates(monkeypatch):
    seen = {}

    async def list_mine(_s, bidder_id, limit, offset):
        seen.update(bidder_id=bidder_id, limit=limit, offset=offset)
        return [_my_row("live")], 41

    monkeypatch.setattr(my_bids.repo, "list_mine", list_mine)
    u = user()
    page = await my_bids.list_my_bids(None, _Storage(), u, 20, 40)
    assert seen == {"bidder_id": u.id, "limit": 20, "offset": 40}
    assert page.total == 41 and page.limit == 20 and page.offset == 40 and len(page.items) == 1


async def test_bid_history_is_own_only_and_404_otherwise(monkeypatch):
    calls = []

    async def list_my_events(_s, auction_id, bidder_id):
        calls.append(bidder_id)
        return [] if bidder_id != owner.id else [
            {"bid_id": bid_id, "event": "submitted", "revision": 1, "commitment": "ab" * 32, "occurred_at": T0},
            {"bid_id": bid_id, "event": "withdrawn", "revision": 1, "commitment": "ab" * 32, "occurred_at": T0},
        ]

    owner, other, bid_id, aid = user(), user(), uuid.uuid4(), uuid.uuid4()
    monkeypatch.setattr(my_bids.repo, "list_my_events", list_my_events)
    h = await my_bids.my_bid_history(None, owner, aid)
    assert [e.event for e in h.events] == ["submitted", "withdrawn"] and h.bid_id == bid_id
    with pytest.raises(NotFoundError):
        await my_bids.my_bid_history(None, other, aid)
    assert calls == [owner.id, other.id]
    assert set(MyBidEvent.model_fields) == {"event", "revision", "commitment", "occurred_at"}


@pytest.mark.parametrize("role", ["admin", "owner"])
async def test_my_bids_are_for_bidders_only(role):
    with pytest.raises(PermissionDeniedError):
        await my_bids.list_my_bids(None, _Storage(), user(role), 20, 0)
    with pytest.raises(PermissionDeniedError):
        await my_bids.my_bid_history(None, user(role), uuid.uuid4())


# --- HTTP: authentication boundaries ------------------------------------------------
def test_protected_bidding_endpoints_still_require_sign_in(client):
    aid = uuid.uuid4()
    assert client.post(f"/api/v1/auctions/{aid}/bid/withdraw").status_code == 401
    assert client.post(f"/api/v1/auctions/{aid}/bid", json={}).status_code in (401, 422)
    assert client.get("/api/v1/me/bids").status_code == 401
    assert client.get(f"/api/v1/me/bids/{aid}/events").status_code == 401
    assert client.get(f"/api/v1/auctions/{aid}/my-bid").status_code == 401
    assert client.get(f"/api/v1/auctions/{aid}/results").status_code == 401


def test_admin_withdraw_over_http_is_403(client):
    client.app.dependency_overrides[get_current_user] = lambda: user("admin")
    client.app.state.bid_cipher = CIPHER
    try:
        r = client.post(f"/api/v1/auctions/{uuid.uuid4()}/bid/withdraw")
    finally:
        client.app.dependency_overrides.clear()
        client.app.state.bid_cipher = None
    assert r.status_code == 403 and r.json()["error"]["code"] == "admins_cannot_bid"


def test_public_detail_schema_has_no_confidential_fields():
    fields = set(AuctionPublicDetail.model_fields)
    assert not {"reserve_price", "created_by", "bidder_id", "bidder_name", "winner_id", "amount",
                "revealed_amount", "clearing_price"} & fields


# --- categories ---------------------------------------------------------------------
EXPECTED = ["Art", "Cameras", "Books", "Collectibles", "Electronics", "Furniture", "Textiles", "Antiques",
            "Musical Instruments", "Handcrafted", "Home Decor", "Jewellery", "Tech Accessories", "Vintage",
            "Watches", "Fashion", "Sports"]


def test_category_list_is_the_canonical_17(client):
    r = client.get("/api/v1/auctions/categories")
    assert r.status_code == 200 and r.json() == {"items": EXPECTED}
    assert list(CATEGORIES) == EXPECTED


def test_category_list_matches_admin_form_and_ai_assistant():
    from app.ai.listing import CATEGORIES as AI
    assert set(EXPECTED) == set(AI) - {"Other"}


@pytest.mark.parametrize("category", EXPECTED)
def test_every_category_is_accepted(client, category):
    # Unreachable unit-test DB: a valid request gets past validation (503), never 422.
    r = client.get("/api/v1/auctions", params={"category": category, "status": "live", "limit": 12, "offset": 24})
    assert r.status_code == 503


@pytest.mark.parametrize("bad", ["jewelry", "art", "Other", "Test", "", "Art'; drop table auctions;--"])
def test_invalid_category_is_rejected(client, bad):
    assert client.get("/api/v1/auctions", params={"category": bad}).status_code == 422
    assert client.get("/api/v1/search", params={"q": "lamp", "category": bad}).status_code == 422


def test_category_cannot_widen_visibility():
    import inspect

    from app.repositories import auctions as auctions_repo
    src = inspect.getsource(auctions_repo.list_by_status)
    assert "a.status::text = any(:statuses) and" in src  # category is ANDed with the public-status filter
