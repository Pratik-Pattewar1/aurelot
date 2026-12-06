from fastapi import APIRouter, Request

from app.api.deps import CurrentUserDep, SessionDep, StorageDep
from app.schemas.user import UserProfile
from app.services import accounts

router = APIRouter(tags=["account"])


@router.get("/me", response_model=UserProfile, summary="The signed-in user's profile and role")
async def read_me(user: CurrentUserDep, session: SessionDep, request: Request) -> UserProfile:
    # The first authenticated request after sign-up records the registration IP server-side, so the
    # capture never depends on a separate frontend call (idempotent; nothing for older accounts).
    await accounts.capture_registration(session, request.app.state.settings, request, user.id, user.created_at)
    return UserProfile(
        id=user.id,
        email=user.email,
        full_name=user.full_name,
        role=user.role,  # type: ignore[arg-type]
        created_at=user.created_at,
    )


@router.post("/me/registration-context", summary="Record the IP observed at sign-up (once; Owner-only data)")
async def registration_context(user: CurrentUserDep, session: SessionDep, request: Request) -> dict:
    return await accounts.capture_registration(session, request.app.state.settings, request, user.id, user.created_at)


@router.get("/me/home", summary="Role and home page only (no side effects; used by the auth callback)")
async def my_home(user: CurrentUserDep) -> dict:
    return {"role": user.role, "home": {"owner": "/owner", "admin": "/admin"}.get(user.role, "/marketplace")}


@router.get("/me/deletion-preview", summary="What deleting my account would remove, keep or block")
async def deletion_preview(user: CurrentUserDep, session: SessionDep) -> dict:
    if user.role == "owner":
        return {"allowed": False, "reason": "The Owner account cannot be deleted."}
    preview = await accounts.deletion_preview(session, user.id)
    age = accounts.recent_auth_age(user.claims)
    return {"allowed": True, **preview,
            "recently_authenticated": age is not None and age <= accounts.REAUTH_MAX_AGE_SECONDS,
            "reauth_window_seconds": accounts.REAUTH_MAX_AGE_SECONDS}


@router.delete("/me", summary="Delete my own account (Users and Admins; requires sign-in within 5 minutes)")
async def delete_me(user: CurrentUserDep, session: SessionDep, request: Request, storage: StorageDep) -> dict:
    return await accounts.delete_self(session, request.app.state.auth_admin, storage, user.id, user.role, user.claims)
