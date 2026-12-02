"""Bidding: pure winner selection, input strictness and HTTP-level guarantees."""

import os
import uuid
from datetime import UTC, datetime, timedelta

import pytest
from pydantic import ValidationError

from app.api.deps import CurrentUser, get_current_user
from app.core.bid_crypto import BidCipher, compute_commitment
from app.schemas.bid import BidSubmit
from app.services.bid_reveal import RevealedBid, select_winner

T0 = datetime(2026, 12, 2, 12, 0, tzinfo=UTC)
NONCE = "cd" * 32


def rb(amount, seconds=0, valid=True, bid_id=None):
    return RevealedBid(bid_id or uuid.uuid4(), uuid.uuid4(), amount, NONCE, T0 + timedelta(seconds=seconds), valid,
                       None if valid else "commitment_mismatch")


# --- deterministic winner selection -----------------------------------------
def test_highest_amount_wins():
    bids = [rb(500), rb(900), rb(700)]
    winner, outcome = select_winner(bids, None)
    assert outcome == "winner" and winner.amount == 900


def test_tie_broken_by_earliest_final_revision():
    early, late = rb(900, seconds=1), rb(900, seconds=5)
    assert select_winner([late, early], None)[0] is early


def test_full_tie_broken_by_lowest_bid_id():
    a = rb(900, bid_id=uuid.UUID("00000000-0000-4000-8000-000000000001"))
    b = rb(900, bid_id=uuid.UUID("00000000-0000-4000-8000-000000000002"))
    assert select_winner([b, a], None)[0] is a


def test_result_is_independent_of_input_order():
    import itertools
    bids = [rb(900, 3), rb(900, 1), rb(400), rb(900, 1, bid_id=uuid.UUID(int=1))]
    winners = {select_winner(list(p), None)[0].bid_id for p in itertools.permutations(bids)}
    assert len(winners) == 1


def test_invalid_bids_never_win_even_if_highest():
    winner, _ = select_winner([rb(10_000, valid=False), rb(600)], None)
    assert winner.amount == 600


def test_reserve_not_met():
    assert select_winner([rb(400)], reserve_price=500) == (None, "reserve_not_met")


def test_reserve_exactly_met():
    winner, outcome = select_winner([rb(500)], reserve_price=500)
    assert outcome == "winner" and winner.amount == 500


def test_no_valid_bids():
    assert select_winner([rb(400, valid=False)], None) == (None, "no_valid_bids")


# --- strict input --------------------------------------------------------------
GOOD = {"amount": 1000, "nonce": NONCE, "commitment": "ab" * 32}


@pytest.mark.parametrize("override", [
    {"amount": "1000"}, {"amount": 10.5}, {"amount": True}, {"amount": -1}, {"amount": 10**13},
    {"nonce": "CD" * 32}, {"nonce": "cd" * 31}, {"commitment": "xyz"}, {"extra": "field"},
])
def test_bid_submit_rejects_malformed_input(override):
    with pytest.raises(ValidationError):
        BidSubmit(**{**GOOD, **override})


# --- HTTP-level ------------------------------------------------------------------
def _user(role):
    return CurrentUser(id=uuid.uuid4(), email="u@example.com", full_name="U", role=role, created_at=T0)


def _post_bid(client, user, body):
    client.app.dependency_overrides[get_current_user] = lambda: user
    try:
        return client.post(f"/api/v1/auctions/{uuid.uuid4()}/bid", json=body)
    finally:
        client.app.dependency_overrides.clear()


def test_bid_endpoints_require_authentication(client):
    aid = uuid.uuid4()
    assert client.post(f"/api/v1/auctions/{aid}/bid", json=GOOD).status_code == 401
    assert client.get(f"/api/v1/auctions/{aid}/my-bid").status_code == 401
    assert client.get(f"/api/v1/auctions/{aid}/results").status_code == 401
    assert client.get("/api/v1/me/notifications").status_code == 401


def test_bidding_unavailable_without_keys(client):
    # Test settings configure no BID_ENCRYPTION_KEYS: fail closed, never store plaintext.
    r = _post_bid(client, _user("bidder"), GOOD)
    assert r.status_code == 503 and r.json()["error"]["code"] == "bidding_unavailable"


def test_validation_errors_never_echo_the_amount(client):
    secret_amount = 987654321
    r = _post_bid(client, _user("bidder"), {**GOOD, "amount": secret_amount, "nonce": "bad"})
    assert r.status_code == 422 and str(secret_amount) not in r.text


@pytest.fixture
def cipher_client(settings, verifier):
    from fastapi.testclient import TestClient

    from app.main import create_app
    app = create_app(settings=settings, token_verifier=verifier)
    with TestClient(app) as c:
        app.state.bid_cipher = BidCipher({1: os.urandom(32)}, 1)
        yield c


def test_admins_cannot_bid(cipher_client):
    r = _post_bid(cipher_client, _user("admin"), GOOD)
    assert r.status_code == 403 and r.json()["error"]["code"] == "admins_cannot_bid"


def test_commitment_mismatch_rejected_without_echoing_amount(cipher_client):
    secret_amount = 55555
    r = _post_bid(cipher_client, _user("bidder"), {**GOOD, "amount": secret_amount})
    assert r.status_code == 422 and r.json()["error"]["code"] == "commitment_mismatch"
    assert str(secret_amount) not in r.text


def test_valid_commitment_then_unknown_auction_is_404(cipher_client):
    user, aid = _user("bidder"), uuid.uuid4()
    cipher_client.app.dependency_overrides[get_current_user] = lambda: user
    try:
        body = {"amount": 1000, "nonce": NONCE, "commitment": compute_commitment(aid, user.id, 1000, NONCE)}
        # The fake DB URL is unreachable, so this proves the commitment check passed and we reached the DB step.
        r = cipher_client.post(f"/api/v1/auctions/{aid}/bid", json=body)
    finally:
        cipher_client.app.dependency_overrides.clear()
    assert r.status_code in (404, 503)
