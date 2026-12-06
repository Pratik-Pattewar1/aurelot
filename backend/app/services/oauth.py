"""Google OAuth account-type handling.

Flow (the browser never carries an editable role value across the Google redirect):

1. ``issue_intent``: the Next.js server asks FastAPI for a signed, short-lived intent
   ``{nonce, account_type, mode, exp}`` and stores it in an HttpOnly cookie before redirecting
   to Google.
2. After Supabase completes the PKCE code exchange, the Next.js callback sends that cookie value
   together with the new access token to ``complete``. FastAPI verifies the HMAC and expiry,
   burns the nonce (single use), and applies the rules below against the TRUSTED database role.

Rules:
* A brand-new Google-only account (no password, no auction records, never settled) takes the
  chosen type: User -> bidder, Admin -> admin. Never Owner.
* Every other account keeps its role. A mismatched choice is refused (the caller ends the
  session). The single Owner may use either option.
"""

import base64
import hashlib
import hmac
import json
import secrets
import time
from dataclasses import dataclass
from uuid import UUID

from sqlalchemy import text
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.config import Settings
from app.core.errors import AppError, ConflictError, PermissionDeniedError, ServiceUnavailableError
from app.db.session import unit_of_work
from app.repositories import audit

ACCOUNT_TYPES = ("user", "admin")
MODES = ("signin", "register", "reauth")
_VERSION = "v1"


class IntentError(AppError):
    status_code = 400
    code = "oauth_intent_invalid"


def _b64(data: bytes) -> str:
    return base64.urlsafe_b64encode(data).decode().rstrip("=")


def _unb64(data: str) -> bytes:
    return base64.urlsafe_b64decode(data + "=" * (-len(data) % 4))


def _key(settings: Settings) -> bytes:
    if settings.oauth_intent_secret is None:
        raise ServiceUnavailableError("Google sign-in is not configured on the server", code="oauth_not_configured")
    # Domain-separated key derived from the configured secret.
    return hmac.new(settings.oauth_intent_secret.get_secret_value().encode(), b"sbn-oauth-intent-v1",
                    hashlib.sha256).digest()


def issue_intent(settings: Settings, account_type: str, mode: str, *, user_id: UUID | None = None,
                 now: float | None = None) -> tuple[str, int]:
    """`reauth` intents are bound to the signed-in account that asked for them (``user_id``)."""
    if account_type not in ACCOUNT_TYPES or mode not in MODES or (mode == "reauth") != (user_id is not None):
        raise IntentError("Unknown account type or mode")
    ttl = settings.oauth_intent_ttl_seconds
    payload = {"n": secrets.token_urlsafe(24), "t": account_type, "m": mode, "exp": int((now or time.time()) + ttl)}
    if user_id is not None:
        payload["u"] = str(user_id)
    body = _b64(json.dumps(payload, separators=(",", ":")).encode())
    sig = _b64(hmac.new(_key(settings), f"{_VERSION}.{body}".encode(), hashlib.sha256).digest())
    return f"{_VERSION}.{body}.{sig}", ttl


@dataclass(frozen=True, slots=True)
class Intent:
    nonce: str
    account_type: str
    mode: str
    user_id: str | None = None


def verify_intent(settings: Settings, token: str, *, now: float | None = None) -> Intent:
    parts = (token or "").split(".")
    if len(parts) != 3 or parts[0] != _VERSION or len(token) > 512:
        raise IntentError("The sign-in request is invalid. Please try again.")
    expected = _b64(hmac.new(_key(settings), f"{parts[0]}.{parts[1]}".encode(), hashlib.sha256).digest())
    if not hmac.compare_digest(expected, parts[2]):
        raise IntentError("The sign-in request is invalid. Please try again.")
    try:
        payload = json.loads(_unb64(parts[1]))
    except ValueError as exc:
        raise IntentError("The sign-in request is invalid. Please try again.") from exc
    if int(payload.get("exp", 0)) < (now or time.time()):
        raise IntentError("The sign-in request expired. Please try again.", code="oauth_intent_expired")
    if payload.get("t") not in ACCOUNT_TYPES or payload.get("m") not in MODES or not isinstance(payload.get("n"), str):
        raise IntentError("The sign-in request is invalid. Please try again.")
    if (payload["m"] == "reauth") != isinstance(payload.get("u"), str):
        raise IntentError("The sign-in request is invalid. Please try again.")
    return Intent(payload["n"], payload["t"], payload["m"], payload.get("u"))


def mismatch_code(selected: str, role: str) -> str | None:
    """Same rule as the password sign-in screen. The Owner may use either option."""
    if role == "owner":
        return None
    if selected == "admin" and role != "admin":
        return "role_mismatch_user"   # a User account chose "Admin"
    if selected == "user" and role == "admin":
        return "role_mismatch_admin"  # an Admin account chose "User"
    return None


async def complete(session: AsyncSession, settings: Settings, user_id: UUID, token: str) -> dict:
    intent = verify_intent(settings, token)
    wrong_account = False
    async with unit_of_work(session):
        # Single use: a replayed intent is refused even inside its validity window.
        burned = await session.scalar(text(
            """insert into public.oauth_intent_uses (nonce, user_id) values (:n, :u)
               on conflict (nonce) do nothing returning nonce"""), {"n": intent.nonce, "u": user_id})
        if burned is None:
            raise IntentError("This sign-in request was already used. Please try again.", code="oauth_intent_used")
        await session.execute(text("delete from public.oauth_intent_uses where used_at < now() - interval '1 day'"))

        row = (await session.execute(text(
            """select p.role::text as role, p.is_suspended,
                      exists (select 1 from auth.identities i where i.user_id = p.id and i.provider = 'google') as google,
                      (u.encrypted_password is not null and u.encrypted_password <> '') as has_password,
                      exists (select 1 from public.oauth_role_confirmations c where c.user_id = p.id) as settled,
                      exists (select 1 from public.bids b where b.bidder_id = p.id)
                        or exists (select 1 from public.auctions a where a.created_by = p.id) as has_records
               from public.profiles p join auth.users u on u.id = p.id
               where p.id = :u
               for update of p"""), {"u": user_id})).mappings().one_or_none()
        if row is None:
            raise PermissionDeniedError("No profile exists for this account", code="profile_missing")
        if row["is_suspended"]:
            raise PermissionDeniedError("This account is suspended", code="account_suspended")
        if not row["google"]:
            raise IntentError("This session was not created by Google sign-in.")

        role = row["role"]
        is_new = (not row["settled"] and not row["has_password"] and not row["has_records"] and role == "bidder")
        if intent.mode == "reauth":
            # Re-authentication before a sensitive action: the Google account must be the one that asked.
            if intent.user_id == str(user_id):
                return {"role": role, "new_account": False}
            if is_new:
                # A different Google account was chosen and Supabase just created it: remove that empty account.
                await session.execute(text("delete from auth.users where id = :u"), {"u": user_id})
            wrong_account = True
        elif is_new:
            if intent.account_type == "admin":
                await session.execute(text("update public.profiles set role = 'admin' where id = :u and role = 'bidder'"),
                                      {"u": user_id})
                role = "admin"
            await session.execute(text(
                "insert into public.oauth_role_confirmations (user_id, account_type) values (:u, :t)"),
                {"u": user_id, "t": intent.account_type})
            await audit.record(session, actor_id=user_id, action="account.oauth_registered", entity_type="profile",
                               entity_id=str(user_id), metadata={"provider": "google", "account_type": intent.account_type,
                                                                 "screen": intent.mode})
            return {"role": role, "new_account": True}

        if not wrong_account:
            code = mismatch_code(intent.account_type, role)
            if code:
                # Refused: the transaction rolls back, so nothing is written.
                raise ConflictError(
                    "This is a User account. Choose “User”." if code == "role_mismatch_user"
                    else "This is an Admin account. Choose “Admin”.", code=code)
            if not row["settled"]:
                await session.execute(text(
                    """insert into public.oauth_role_confirmations (user_id, account_type) values (:u, :t)
                       on conflict (user_id) do nothing"""),
                    {"u": user_id, "t": "owner" if role == "owner" else "admin" if role == "admin" else "user"})
                await audit.record(session, actor_id=user_id, action="account.oauth_linked", entity_type="profile",
                                   entity_id=str(user_id), metadata={"provider": "google", "role": role})
            return {"role": role, "new_account": False}
    if wrong_account:
        raise ConflictError("Please choose the same Google account you are signed in with.", code="reauth_wrong_account")
    raise AssertionError("unreachable")
