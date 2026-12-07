"""Signed one-click unsubscribe tokens.

A token names ONE user and ONE optional category, signed with HMAC-SHA256 under
EMAIL_TOKEN_SECRET. It can only switch that category off: essential emails have no
token and cannot be unsubscribed. Tokens carry no address and no expiry (a link in an
old email keeps working, as unsubscribe links must). Comparison is constant-time.
"""

import base64
import hashlib
import hmac
import logging
import secrets
from uuid import UUID

logger = logging.getLogger("app.mail")

OPTIONAL_CATEGORIES = ("bid_receipts", "closing_reminders", "admin_lifecycle", "owner_alerts")
_EPHEMERAL = secrets.token_bytes(32)
_warned = False


def _key(secret: str | None) -> bytes:
    global _warned
    if secret:
        return secret.encode()
    if not _warned:
        logger.warning("EMAIL_TOKEN_SECRET is not set: unsubscribe links are valid only until restart")
        _warned = True
    return _EPHEMERAL


def _sig(key: bytes, user_id: UUID, category: str) -> str:
    mac = hmac.new(key, f"aurelot-unsubscribe:{user_id}:{category}".encode(), hashlib.sha256).digest()
    return base64.urlsafe_b64encode(mac).rstrip(b"=").decode()


def make_token(secret: str | None, user_id: UUID, category: str) -> str:
    if category not in OPTIONAL_CATEGORIES:
        raise ValueError("essential emails have no unsubscribe token")
    return f"{user_id}.{category}.{_sig(_key(secret), user_id, category)}"


def read_token(secret: str | None, token: str) -> tuple[UUID, str] | None:
    """Returns (user_id, category) for a valid token, else None. Never raises on bad input."""
    try:
        raw_user, category, sig = token.strip().split(".", 2)
        user_id = UUID(raw_user)
    except (ValueError, AttributeError):
        return None
    if category not in OPTIONAL_CATEGORIES or len(sig) > 64:
        return None
    if not hmac.compare_digest(sig, _sig(_key(secret), user_id, category)):
        return None
    return user_id, category
