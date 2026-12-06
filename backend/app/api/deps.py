"""Authentication and authorization dependencies."""

from dataclasses import dataclass
from datetime import datetime
from typing import Annotated
from uuid import UUID

from fastapi import Depends, Request
from fastapi.security import HTTPAuthorizationCredentials, HTTPBearer
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.bid_crypto import BidCipher
from app.core.errors import AuthenticationError, PermissionDeniedError
from app.core.security import SupabaseTokenVerifier, TokenClaims
from app.db.session import get_session
from app.repositories import profiles as profile_repo
from app.services.storage import StorageClient

_bearer = HTTPBearer(auto_error=False, description="Supabase access token")

SessionDep = Annotated[AsyncSession, Depends(get_session)]


def get_storage(request: Request) -> StorageClient:
    return request.app.state.storage


StorageDep = Annotated[StorageClient, Depends(get_storage)]


def get_bid_cipher(request: Request) -> BidCipher | None:
    return request.app.state.bid_cipher


BidCipherDep = Annotated[BidCipher | None, Depends(get_bid_cipher)]


@dataclass(frozen=True, slots=True)
class CurrentUser:
    id: UUID
    email: str | None
    full_name: str
    role: str
    created_at: datetime
    claims: dict | None = None  # verified JWT claims (used for recent-authentication checks)

    @property
    def is_admin(self) -> bool:
        """Owners hold every administrator capability (but never see sealed bids before closure)."""
        return self.role in ("admin", "owner")

    @property
    def is_owner(self) -> bool:
        return self.role == "owner"


def get_token_claims(
    request: Request,
    credentials: Annotated[HTTPAuthorizationCredentials | None, Depends(_bearer)],
) -> TokenClaims:
    # Sync on purpose: FastAPI runs it in the threadpool, so a JWKS refresh
    # (network I/O inside PyJWT) never blocks the event loop.
    if credentials is None or credentials.scheme.lower() != "bearer":
        raise AuthenticationError("Missing bearer token")
    verifier: SupabaseTokenVerifier = request.app.state.token_verifier
    return verifier.verify(credentials.credentials)


async def get_current_user(
    claims: Annotated[TokenClaims, Depends(get_token_claims)],
    session: SessionDep,
) -> CurrentUser:
    try:
        user_id = UUID(claims.user_id)
    except ValueError as exc:
        raise AuthenticationError("Invalid token subject") from exc

    profile = await profile_repo.get_profile(session, user_id)
    if profile is None:
        raise PermissionDeniedError(
            "No profile exists for this account", code="profile_missing"
        )
    if profile.get("is_deleted"):
        raise AuthenticationError("This account has been deleted", code="account_deleted")
    if profile["is_suspended"]:
        raise PermissionDeniedError("This account is suspended", code="account_suspended")
    if profile.get("email_verified") is False:
        # Defence in depth: Supabase also refuses sign-in before confirmation once "Confirm email" is on.
        raise PermissionDeniedError("Please verify your email address first", code="email_not_confirmed")

    return CurrentUser(
        id=profile["id"],
        email=claims.email,
        full_name=profile["full_name"],
        role=profile["role"],
        created_at=profile["created_at"],
        claims=claims.raw,
    )


CurrentUserDep = Annotated[CurrentUser, Depends(get_current_user)]


def require_admin(user: CurrentUserDep) -> CurrentUser:
    if not user.is_admin:
        raise PermissionDeniedError("Administrator access required")
    return user


AdminDep = Annotated[CurrentUser, Depends(require_admin)]


def require_owner(user: CurrentUserDep) -> CurrentUser:
    if not user.is_owner:
        raise PermissionDeniedError("Owner access required")
    return user


OwnerDep = Annotated[CurrentUser, Depends(require_owner)]
