"""Unit tests: Google OAuth intent signing and the account-type mismatch rule (no database)."""

import pytest

from app.core.errors import ServiceUnavailableError
from app.services import oauth
from tests.conftest import make_settings

S = make_settings(oauth_intent_secret="unit-test-secret")


def test_round_trip():
    token, ttl = oauth.issue_intent(S, "admin", "register")
    assert ttl == 600
    i = oauth.verify_intent(S, token)
    assert (i.account_type, i.mode) == ("admin", "register") and len(i.nonce) >= 16


def test_tampered_role_is_rejected():
    token, _ = oauth.issue_intent(S, "user", "register")
    v, body, sig = token.split(".")
    forged_body = oauth._b64(oauth._unb64(body).replace(b'"t":"user"', b'"t":"admin"'))
    with pytest.raises(oauth.IntentError):
        oauth.verify_intent(S, f"{v}.{forged_body}.{sig}")


def test_other_secret_and_garbage_rejected():
    token, _ = oauth.issue_intent(S, "user", "signin")
    with pytest.raises(oauth.IntentError):
        oauth.verify_intent(make_settings(oauth_intent_secret="different"), token)
    for bad in ("", "v1.a", "v2.a.b", "v1.!!.b", "x" * 600):
        with pytest.raises(oauth.IntentError):
            oauth.verify_intent(S, bad)


def test_expired_intent():
    token, _ = oauth.issue_intent(S, "user", "signin", now=1_000_000)
    with pytest.raises(oauth.IntentError) as e:
        oauth.verify_intent(S, token, now=1_000_000 + 601)
    assert e.value.code == "oauth_intent_expired"


def test_owner_and_unknown_types_cannot_be_requested():
    for t, m in (("owner", "register"), ("bidder", "register"), ("user", "other")):
        with pytest.raises(oauth.IntentError):
            oauth.issue_intent(S, t, m)


def test_not_configured():
    with pytest.raises(ServiceUnavailableError):
        oauth.issue_intent(make_settings(), "user", "signin")


@pytest.mark.parametrize(("selected", "role", "code"), [
    ("user", "bidder", None), ("admin", "admin", None), ("user", "owner", None), ("admin", "owner", None),
    ("admin", "bidder", "role_mismatch_user"), ("user", "admin", "role_mismatch_admin"),
])
def test_mismatch_rule(selected, role, code):
    assert oauth.mismatch_code(selected, role) == code


def test_intent_endpoint():
    from fastapi.testclient import TestClient

    from app.main import create_app
    app = create_app(make_settings(oauth_intent_secret="unit-test-secret"))
    with TestClient(app) as c:
        r = c.post("/api/v1/auth/oauth/intent", json={"account_type": "admin", "mode": "register"})
        assert r.status_code == 200 and r.json()["intent"].startswith("v1.")
        assert c.post("/api/v1/auth/oauth/intent", json={"account_type": "owner", "mode": "register"}).status_code == 422
        assert c.post("/api/v1/auth/oauth/complete", json={"intent": "v1.aaaaaaaaaa.b"}).status_code == 401
