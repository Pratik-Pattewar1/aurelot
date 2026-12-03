"""Every admin endpoint must reject anonymous users (401) and bidders (403)
before any business logic or database access runs."""

import uuid
from datetime import UTC, datetime

import pytest

from app.api.deps import CurrentUser, get_current_user

AID, IMG = uuid.uuid4(), uuid.uuid4()

ADMIN_ENDPOINTS = [
    ("GET", "/api/v1/admin/auctions", None),
    ("POST", "/api/v1/admin/auctions", {"title": "x"}),
    ("GET", f"/api/v1/admin/auctions/{AID}", None),
    ("PATCH", f"/api/v1/admin/auctions/{AID}", {"version": 1, "title": "Changed"}),
    ("POST", f"/api/v1/admin/auctions/{AID}/publish", {"version": 1}),
    ("POST", f"/api/v1/admin/auctions/{AID}/unpublish", {"version": 1}),
    ("POST", f"/api/v1/admin/auctions/{AID}/cancel", {"version": 1, "reason": "testing"}),
    ("POST", f"/api/v1/admin/auctions/{AID}/close", {"version": 1, "confirm": True}),
    ("DELETE", f"/api/v1/admin/auctions/{AID}?version=1", None),
    ("PATCH", f"/api/v1/admin/auctions/{AID}/images/{IMG}", {"is_primary": True}),
    ("DELETE", f"/api/v1/admin/auctions/{AID}/images/{IMG}", None),
    ("GET", f"/api/v1/admin/auctions/{AID}/results", None),
    ("GET", "/api/v1/admin/audit/verify", None),
    ("GET", "/api/v1/admin/analytics", None),
    ("POST", "/api/v1/admin/analytics/report", None),
]


def _bidder() -> CurrentUser:
    return CurrentUser(id=uuid.uuid4(), email="b@example.com", full_name="B", role="bidder",
                       created_at=datetime.now(UTC))


@pytest.mark.parametrize("method, path, body", ADMIN_ENDPOINTS)
def test_admin_endpoints_require_authentication(client, method, path, body):
    r = client.request(method, path, json=body)
    assert r.status_code == 401


@pytest.mark.parametrize("method, path, body", ADMIN_ENDPOINTS)
def test_admin_endpoints_forbid_bidders(client, method, path, body):
    client.app.dependency_overrides[get_current_user] = _bidder
    try:
        r = client.request(method, path, json=body)
    finally:
        client.app.dependency_overrides.clear()
    assert r.status_code == 403, (method, path, r.status_code)


def test_image_upload_forbids_bidders(client, make_token):
    # A VALID token passes the pre-body guard; the role dependency must then return 403.
    client.app.dependency_overrides[get_current_user] = _bidder
    try:
        r = client.post(f"/api/v1/admin/auctions/{AID}/images",
                        headers={"Authorization": f"Bearer {make_token()}"},
                        files={"file": ("x.jpg", b"\xff\xd8\xff", "image/jpeg")})
    finally:
        client.app.dependency_overrides.clear()
    assert r.status_code == 403


def test_every_admin_route_is_covered():
    """Guard against adding an admin route without adding it to this test."""
    from app.api.routers.admin import router

    tested = {(m, p.split("?")[0].replace(str(AID), "{auction_id}").replace(str(IMG), "{image_id}"))
              for m, p, _ in ADMIN_ENDPOINTS}
    tested.add(("POST", "/api/v1/admin/auctions/{auction_id}/images"))
    actual = {(m, "/api/v1" + r.path) for r in router.routes for m in r.methods}
    assert actual <= tested, f"untested admin routes: {actual - tested}"
