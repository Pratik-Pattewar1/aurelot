"""Notification routes without a database: authentication, validation and caller scoping."""

import uuid
from datetime import UTC, datetime

import pytest

from app.api.deps import CurrentUser, get_current_user
from app.schemas.bid import NotificationPage
from app.services import notifications


def _user() -> CurrentUser:
    return CurrentUser(id=uuid.uuid4(), email="b@example.com", full_name="Bidder", role="bidder",
                       created_at=datetime.now(UTC))


@pytest.mark.parametrize("method,path", [
    ("get", "/api/v1/me/notifications"),
    ("get", "/api/v1/me/notifications/page"),
    ("post", "/api/v1/me/notifications/read-all"),
    ("post", f"/api/v1/me/notifications/{uuid.uuid4()}/read"),
])
def test_notification_routes_require_sign_in(client, method, path):
    response = getattr(client, method)(path)
    assert response.status_code == 401
    assert response.json()["error"]["code"] == "unauthenticated"


def test_mark_all_read_is_scoped_to_the_caller(client, monkeypatch):
    user, seen = _user(), {}

    async def fake(session, user_id):
        seen["user_id"] = user_id
        return 3

    monkeypatch.setattr(notifications, "mark_all_read", fake)
    client.app.dependency_overrides[get_current_user] = lambda: user
    try:
        response = client.post("/api/v1/me/notifications/read-all")
    finally:
        client.app.dependency_overrides.clear()
    assert response.status_code == 200
    assert response.json() == {"updated": 3}
    assert seen["user_id"] == user.id  # never a client-supplied id


def test_page_passes_caller_and_paging_parameters(client, monkeypatch):
    user, seen = _user(), {}

    async def fake(session, user_id, limit, offset, unread_only):
        seen.update(user_id=user_id, limit=limit, offset=offset, unread_only=unread_only)
        return NotificationPage(items=[], total=0, unread=0, limit=limit, offset=offset)

    monkeypatch.setattr(notifications, "page", fake)
    client.app.dependency_overrides[get_current_user] = lambda: user
    try:
        response = client.get("/api/v1/me/notifications/page?limit=10&offset=20&unread_only=true")
    finally:
        client.app.dependency_overrides.clear()
    assert response.status_code == 200
    assert response.json() == {"items": [], "total": 0, "unread": 0, "limit": 10, "offset": 20}
    assert seen == {"user_id": user.id, "limit": 10, "offset": 20, "unread_only": True}


@pytest.mark.parametrize("query", ["limit=0", "limit=101", "offset=-1"])
def test_page_rejects_out_of_range_paging(client, query):
    client.app.dependency_overrides[get_current_user] = _user
    try:
        response = client.get(f"/api/v1/me/notifications/page?{query}")
    finally:
        client.app.dependency_overrides.clear()
    assert response.status_code == 422
