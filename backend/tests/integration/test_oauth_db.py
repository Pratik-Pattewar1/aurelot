"""Google OAuth account-type rules against the REAL database (rolled back after each test).

A refused call rolls back the test transaction, so each refusal is the last step of its test.
"""

import json
import os
import uuid

import pytest
from sqlalchemy import text

from app.core.errors import ConflictError
from app.services import oauth
from tests.conftest import make_settings
from tests.integration.test_bidding_db import auction, bid
from tests.integration.test_services_db import db  # noqa: F401  (fixture)

pytestmark = [
    pytest.mark.integration,
    pytest.mark.skipif(os.getenv("RUN_DB_TESTS") != "1", reason="set RUN_DB_TESTS=1 to run"),
]

S = make_settings(oauth_intent_secret="db-test-secret")


async def google_user(db, *, password: bool = False, role: str | None = None) -> uuid.UUID:
    """Like a Supabase Google sign-up: Google metadata (no account_type) + a google identity."""
    uid = uuid.uuid4()
    email = f"oauth-{uid.hex[:8]}@example.invalid"
    await db.execute(text(
        """insert into auth.users (id, aud, role, email, encrypted_password, raw_user_meta_data, created_at, updated_at)
           values (:id, 'authenticated', 'authenticated', :e, :pw, cast(:m as jsonb), now(), now())"""),
        {"id": uid, "e": email, "pw": "$2a$10$x" if password else "",
         "m": json.dumps({"full_name": "G User", "name": "G User", "email_verified": True})})
    await db.execute(text(
        """insert into auth.identities (provider_id, user_id, identity_data, provider, created_at, updated_at)
           values (:pid, :u, cast(:d as jsonb), 'google', now(), now())"""),
        {"pid": uid.hex, "u": uid, "d": json.dumps({"sub": uid.hex, "email": email})})
    if role:
        await db.execute(text("update public.profiles set role = cast(:r as public.app_role) where id = :u"),
                         {"r": role, "u": uid})
    return uid


def intent(t: str, m: str = "register") -> str:
    return oauth.issue_intent(S, t, m)[0]


async def role_of(db, uid) -> str:
    return await db.scalar(text("select role::text from public.profiles where id=:u"), {"u": uid})


async def test_new_google_user_and_admin_registration(db):
    u, a = await google_user(db), await google_user(db)
    assert await oauth.complete(db, S, u, intent("user")) == {"role": "bidder", "new_account": True}
    assert await oauth.complete(db, S, a, intent("admin")) == {"role": "admin", "new_account": True}
    assert await role_of(db, u) == "bidder" and await role_of(db, a) == "admin"
    # Returning sign-ins keep the settled role (no second upgrade).
    assert await oauth.complete(db, S, u, intent("user", "signin")) == {"role": "bidder", "new_account": False}
    assert await oauth.complete(db, S, a, intent("admin", "signin")) == {"role": "admin", "new_account": False}
    assert await db.scalar(text(
        "select count(*) from public.audit_logs where action='account.oauth_registered' and entity_id in (:u,:a)"),
        {"u": str(u), "a": str(a)}) == 2


async def test_existing_user_choosing_admin_is_refused_and_not_upgraded(db):
    u = await google_user(db)
    await oauth.complete(db, S, u, intent("user"))
    with pytest.raises(ConflictError) as e:
        await oauth.complete(db, S, u, intent("admin", "signin"))
    assert e.value.code == "role_mismatch_user"


async def test_existing_admin_choosing_user_is_refused(db):
    a = await google_user(db)
    await oauth.complete(db, S, a, intent("admin"))
    with pytest.raises(ConflictError) as e:
        await oauth.complete(db, S, a, intent("user", "signin"))
    assert e.value.code == "role_mismatch_admin"


async def test_password_account_linking_google_keeps_role_and_cannot_be_upgraded(db):
    # Existing email/password User whose Google identity was linked automatically (same verified email).
    u = await google_user(db, password=True)
    assert await oauth.complete(db, S, u, intent("user", "signin")) == {"role": "bidder", "new_account": False}
    with pytest.raises(ConflictError):
        await oauth.complete(db, S, u, intent("admin", "register"))


async def test_bidder_with_records_is_never_upgraded(db):
    admin, u = await google_user(db, role="admin"), await google_user(db)
    aid = await auction(db, admin, ends="1 day")
    await bid(db, aid, u, 20_000)
    with pytest.raises(ConflictError):
        await oauth.complete(db, S, u, intent("admin"))


async def test_owner_keeps_owner_with_either_choice_and_oauth_never_creates_owner(db):
    owner = await db.scalar(text("select id from public.profiles where role='owner'"))
    await db.execute(text(
        """insert into auth.identities (provider_id, user_id, identity_data, provider, created_at, updated_at)
           values (:pid, :u, '{}'::jsonb, 'google', now(), now())"""), {"pid": "owner-test-" + uuid.uuid4().hex, "u": owner})
    assert (await oauth.complete(db, S, owner, intent("user", "signin")))["role"] == "owner"
    assert (await oauth.complete(db, S, owner, intent("admin", "signin")))["role"] == "owner"
    assert await db.scalar(text("select count(*) from public.profiles where role='owner'")) == 1


async def test_intent_is_single_use(db):
    u = await google_user(db)
    token = intent("user")
    await oauth.complete(db, S, u, token)
    with pytest.raises(oauth.IntentError) as e:
        await oauth.complete(db, S, u, token)
    assert e.value.code == "oauth_intent_used"


async def test_non_google_session_is_refused(db):
    uid = uuid.uuid4()
    await db.execute(text("""insert into auth.users (id, aud, role, email, encrypted_password, created_at, updated_at)
                             values (:id, 'authenticated', 'authenticated', :e, '$2a$10$x', now(), now())"""),
                     {"id": uid, "e": f"pw-{uid.hex[:8]}@example.invalid"})
    with pytest.raises(oauth.IntentError):
        await oauth.complete(db, S, uid, intent("admin"))


async def test_suspended_account_is_refused(db):
    u = await google_user(db)
    await db.execute(text("update public.profiles set is_suspended=true where id=:u"), {"u": u})
    from app.core.errors import PermissionDeniedError
    with pytest.raises(PermissionDeniedError) as e:
        await oauth.complete(db, S, u, intent("user"))
    assert e.value.code == "account_suspended"


async def test_reauth_same_account_succeeds_without_changing_role(db):
    a = await google_user(db)
    await oauth.complete(db, S, a, intent("admin"))
    token = oauth.issue_intent(S, "user", "reauth", user_id=a)[0]   # account_type is ignored for reauth
    assert await oauth.complete(db, S, a, token) == {"role": "admin", "new_account": False}


async def test_reauth_with_a_different_new_google_account_removes_that_empty_account(db):
    me, other = await google_user(db), await google_user(db)
    await oauth.complete(db, S, me, intent("user"))
    token = oauth.issue_intent(S, "user", "reauth", user_id=me)[0]
    with pytest.raises(ConflictError) as e:
        await oauth.complete(db, S, other, token)
    assert e.value.code == "reauth_wrong_account"
    assert await db.scalar(text("select count(*) from auth.users where id=:u"), {"u": other}) == 0


def test_reauth_intent_must_be_bound_to_a_user():
    with pytest.raises(oauth.IntentError):
        oauth.issue_intent(S, "user", "reauth")
    with pytest.raises(oauth.IntentError):
        oauth.issue_intent(S, "user", "signin", user_id=uuid.uuid4())
