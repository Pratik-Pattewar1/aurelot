"""HTTP-level behaviour that does not need a database."""

import uuid
from datetime import UTC, datetime, timedelta

import pytest
from pydantic import ValidationError

from app.api.deps import CurrentUser, get_current_user
from app.schemas.auction import AuctionCreate, AuctionPublic
from app.services import auctions as auction_service
from tests.conftest import make_settings


def test_health_liveness(client):
    response = client.get("/api/v1/health")
    assert response.status_code == 200
    assert response.json() == {"status": "ok"}
    assert "X-Request-ID" in response.headers


def test_me_without_token_is_401_with_error_envelope(client):
    response = client.get("/api/v1/me")
    assert response.status_code == 401
    assert response.json()["error"]["code"] == "unauthenticated"
    assert response.headers["WWW-Authenticate"] == "Bearer"


def test_me_with_garbage_token_is_401(client):
    response = client.get("/api/v1/me", headers={"Authorization": "Bearer not.a.jwt"})
    assert response.status_code == 401


def test_marketplace_list_and_details_are_public_but_results_require_sign_in(client):
    # The unit-test DB URL is unreachable, so a public endpoint answers 503 (not 401).
    import uuid as _uuid
    aid = _uuid.uuid4()
    assert client.get("/api/v1/auctions").status_code != 401
    assert client.get("/api/v1/search?q=camera").status_code != 401
    assert client.get(f"/api/v1/auctions/{aid}").status_code != 401  # public detail (approved decision C)
    assert client.get(f"/api/v1/auctions/{aid}/results").status_code == 401


def test_admin_routes_reject_bidders(client):
    bidder = CurrentUser(
        id=uuid.uuid4(), email="b@example.com", full_name="Bidder",
        role="bidder", created_at=datetime.now(UTC),
    )
    client.app.dependency_overrides[get_current_user] = lambda: bidder
    try:
        response = client.get("/api/v1/admin/auctions")
    finally:
        client.app.dependency_overrides.clear()
    assert response.status_code == 403
    assert response.json()["error"]["code"] == "forbidden"


async def test_marketplace_never_lists_drafts():
    # Returns before touching the database, so no session is needed.
    page = await auction_service.list_marketplace(None, None, "draft", 10, 0)  # type: ignore[arg-type]
    assert page.items == [] and page.total == 0


def test_public_auction_schema_has_no_reserve_price():
    assert "reserve_price" not in AuctionPublic.model_fields


def _create_payload(**overrides):
    now = datetime.now(UTC)
    data = {
        "title": "Test lot",
        "starting_price": 1000,
        "start_time": now + timedelta(hours=1),
        "end_time": now + timedelta(days=1),
    }
    data.update(overrides)
    return data


def test_auction_create_valid():
    assert AuctionCreate(**_create_payload()).status == "draft"


@pytest.mark.parametrize(
    "overrides",
    [
        {"end_time": datetime.now(UTC) - timedelta(days=2),
         "start_time": datetime.now(UTC) - timedelta(days=3)},           # ends in the past
        {"end_time": datetime.now(UTC) + timedelta(minutes=30)},          # ends before start
        {"reserve_price": 500},                                           # reserve < start
        {"start_time": datetime.now() + timedelta(hours=1)},              # naive datetime
        {"starting_price": -1},
        {"status": "live"},                                               # cannot create live
        {"status": "scheduled"},                                          # publishing is a separate action
    ],
)
def test_auction_create_rejects_invalid(overrides):
    with pytest.raises(ValidationError):
        AuctionCreate(**_create_payload(**overrides))


def test_raw_at_sign_in_password_is_encoded():
    s = make_settings(database_url="postgresql://postgres.ref:p@ss@w0rd@db.example.com:5432/postgres")
    url = s.database_url.get_secret_value()
    assert url == "postgresql+asyncpg://postgres.ref:p%40ss%40w0rd@db.example.com:5432/postgres"


def test_already_encoded_password_is_unchanged():
    raw = "postgresql://postgres.ref:p%40ss@db.example.com:5432/postgres"
    assert make_settings(database_url=raw).database_url.get_secret_value().endswith("p%40ss@db.example.com:5432/postgres")


def test_database_url_is_normalised_to_asyncpg():
    s = make_settings(database_url="postgresql://u:p@host:5432/postgres")
    assert s.database_url.get_secret_value().startswith("postgresql+asyncpg://")


def test_engine_never_puts_sql_parameters_in_errors():
    from app.db.session import create_engine

    engine = create_engine(make_settings())
    assert engine.sync_engine.hide_parameters is True
